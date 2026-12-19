"""Read-only challenges against the signed papers and actual booking ledger."""

import sys
from collections import Counter
from pathlib import Path

from ..common import encode
from ..v5.clearing import generate as original
from ..v6.mutual import rows
from ..v7.network import TEAMS, allocate, care, dispatch, schedules
from .check import (
    WINDOWS,
    Office,
    compile_shift,
    old,
    oracle,
    play,
    record,
    require,
)
from .registry import swap_routes, translate


def generate(i):
    return {
        k: (doc, t, translate(txt, swap_routes(i)), ext)
        for k, (doc, t, txt, ext) in original(i).items()
    }


def evaluate(preview=None):
    from .desk import ask, project

    index = old.v1.load()
    src = old.archive(index)
    office = Office(index)
    gold = play("oracle", office.refs)
    fin = generate(index)
    history = {}
    stats = Counter()
    for t, w in enumerate(WINDOWS, 1):
        tree, files, _ = compile_shift(index, src, history, t)
        if preview and t in (2, 4, 6, 7, 10, 11):
            folder = preview / w
            project(tree, files, w, office, folder / "desk")
            for branch in "AB":
                (folder / (branch + ".txt")).write_text(ask(w, branch))
        pts = [p for p in tree["points"] if p["round"] == w]
        post, queries = oracle(t, pts, gold)
        if 6 <= t <= 10:
            rcns = [p for p in tree["points"] if "board" in p]
            docs = schedules(rcns, fin)

            def compute(h=history, variant="", late=False):
                return allocate(rcns, fin, docs, h, t, late, variant)

            truth = compute()
            for trial in (
                "reverse",
                "reset",
                "draft",
                "future",
                "scope",
                "base",
                "freeze",
            ):
                changed = compute(variant=trial)
                for k, v in truth.items():
                    stats["different_" + trial] += int(
                        any(v[z] != changed[k][z] for z in ("crew", "care"))
                    )
            queue = pts[0]["queue"]
            seats = dispatch(queue, post)
            require(len(seats) == len(set(seats.values())), "duplicate team")
            require(
                seats == dispatch(queue, dict(reversed(list(post.items())))),
                "submit order",
            )
            # Independent fold in document order. Never call selection or dispatch to pick winners.
            roads = {r["team"]: r for r in rows(docs["road" + str(t)][1])}
            prior = {
                history[p["object"]]["booked"] for p in rcns if p["billing"] == t - 1
            }
            busy = {
                name
                for name in TEAMS
                if name in prior and roads[name]["checkout"] == "pending"
            }
            slips = sorted(rows(docs["stop" + str(t)][1]), key=lambda a: int(a["stop"]))
            bids = [
                x for k, v in docs.items() if k.startswith("travel") for x in rows(v[1])
            ]
            for stop in slips:
                key = next(
                    k for k, v in truth.items() if v["account"] == stop["account"]
                )
                kind = truth[key]["care"]
                require(
                    set(truth[key]["available"]) == set(TEAMS) - busy, "eligible teams"
                )
                stats["free_comparisons"] += len(TEAMS) - len(busy)
                trips = []
                for r in bids:
                    if r["account"] != stop["account"]:
                        continue
                    stats["trip_comparisons"] += 1
                    team = r["team"]
                    if r[kind] == "-" or team in busy:
                        continue
                    minutes = int(r[kind]) + int(roads[team]["detour"])
                    if minutes <= int(stop["limit"]):
                        trips.append((minutes, team))
                name = sorted(trips)[0][1] if trips else "wait"
                require(
                    name == post[key]["crew"] == seats.get(key, "wait"),
                    "independent booking",
                )
                busy.add(name)
                stats["wait" if name == "wait" else "booked"] += 1
                if name != "wait":
                    bad = {**post, key: dict(post[key], lot="other")}
                    require(key not in dispatch(queue, bad), "invalid claim")
                for _, other in trips:
                    if other == name:
                        continue
                    actual = dispatch(queue, {**post, key: dict(post[key], crew=other)})
                    require(actual[key] == other, "legal alternative")
                    stats["legal_alternatives"] += 1
                    stats["displaced"] += int(bool(seats.keys() - actual.keys()))
            for n in prior - {None}:
                who = next(
                    k
                    for k, v in history.items()
                    if v.get("booked") == n
                    and k in {p["object"] for p in rcns if p["billing"] == t - 1}
                )
                freed = compute({**history, who: {**history[who], "booked": None}})
                if roads[n]["checkout"] == "signed":
                    require(freed == truth, "signed checkout")
                    stats["inactive"] += 1
                else:
                    stats["pending"] += 1
                    stats["changed_after_release"] += int(
                        any(v["crew"] != freed[k]["crew"] for k, v in truth.items())
                    )
            for p in pts:
                key = p["object"]
                f = p["facts"]
                if "excursion" in f:
                    stats["receiving_" + str(f["excursion"])] += 1
                    require(
                        (p["expected"]["action"] != p["v6_expected"]["action"])
                        == bool(f["excursion"]),
                        key,
                    )
                stats["mode_changes"] += int(
                    care(f["finding"], "linked") != post[key]["care"]
                )
                require(f["condition"] == truth[key]["condition"], "dated mode")
        if t == 11:
            for p in pts:
                if not p["object"].startswith("EDR-"):
                    continue
                x = p["expected"]
                f = p["facts"]
                change = bool(f["pool_change"] or f["mutual_change"])
                move = x["correct_crew"] != f["prior_crew"]
                stats["late_money"] += change
                stats["late_slot"] += move
                stats["unchanged"] += not (change or move)
                stats["confirmation"] += not x["reopen"]
                stats["blind_bank_only"] += not (change or move)
        history = record(history, pts, post)
        require(not office.advance(t, post, queries), "oracle")
    require(stats["trip_comparisons"] == 720 and min(stats.values()) > 0, stats)
    # A real missed payment changes the ledger, not the amount originally owed.
    for sign in (-1, 1):
        import copy

        changed = copy.deepcopy(history)
        tested = []
        for p in pts:
            if p.get("billing") == 10 and "reference" in p["facts"]:
                k = p["facts"]["reference"]
                for field in ("settlement", "bond"):
                    changed[k][field] += sign * 17
                tested.append(k)
        rebuilt = compile_shift(index, src, changed, 11)[0]
        for q in rebuilt["points"]:
            if q["facts"].get("reference") not in tested:
                continue
            f = q["facts"]
            for field, extra in [
                ("settlement", "pool_change"),
                ("bond", "mutual_change"),
            ]:
                require(
                    q["expected"]["correct_" + field] != f["prior_" + field] + f[extra],
                    "delta copy",
                )
                stats["wrong_prior_blocked"] += 1
    return stats


if __name__ == "__main__":
    print(encode(evaluate(Path(sys.argv[1]) if len(sys.argv) > 1 else None)).decode())
