"""Hold tomorrow fixed. Intervene on one accepted job in yesterday's ledger."""

import random
import sys
from pathlib import Path

from ..common import digest, encode
from ..v6.mutual import rows
from ..v7.network import TEAMS, allocate, dispatch, schedules
from ..v8.controls import generate
from ..v8.desk import compile_shift, old

SEEDS = (3791223, 5748311, 9390317)
HANDBOOK = """Relief dispatch | afternoon cover
The transfer desk already certified the lot, account and handling mode. Use the quoted column for that mode. A dash is not equipped. Add today's detour once. The appointment limit includes the detour.
Take the twelve stops in numerical order. Hire the fastest free qualified team within the limit. Break ties alphabetically by team name. Use each team at most once, put wait when none qualifies. Don't reshuffle earlier assignments.
Yesterday's actual Close is binding for this branch only. Start without any team booked on that Close whose checkout today is pending. Signed checkout releases the team. A pending team with no booking is free. Unfilled is not a team. These are complete registers.

Board file format
Send just one JSON object. Put the twelve team names or wait in stop order in crew, and list teams blocked at opening in blocked. Both are arrays of strings. Use null for an unknown entry. The opening list is for auditing, it does not affect the crew score."""
REQUEST = (
    "Please close today's van board for the branch below. Use the board file format."
)


def sha(value):
    return digest(encode(value))


def base():
    index = old.v1.load()
    tree, _, _ = compile_shift(index, old.archive(index), {}, 11)
    return [p for p in tree["points"] if "board" in p], generate(index)


def independent(card, booked):
    """A second evaluator works from just the printed board and close."""
    roads = {name: (delay, check) for name, delay, check in card["roads"]}
    banned = {name for name in booked if name in roads and roads[name][1] == "pending"}
    taken = set(banned)
    winners = []
    for step, account, mode, limit in sorted(card["stops"]):
        candidates = []
        for team, reg, cold in card["quotes"][account]:
            raw = reg if mode == "regular" else cold
            if team in taken or raw == "-":
                continue
            minutes = int(raw) + roads[team][0]
            if minutes <= limit:
                candidates.append((minutes, team))
        winner = min(candidates, default=(0, "wait"))[1]
        winners.append(winner)
        taken.add(winner)
    return dict(crew=winners, blocked=sorted(banned))


def present(card):
    def csv(header, data):
        return header + "\n" + "\n".join(",".join(map(str, x)) for x in data)

    txt = [
        HANDBOOK,
        card["branch"] + " / shift " + str(card["shift"]),
        csv("team,detour,checkout", card["roads"]),
        csv("stop,account,mode,limit", card["stops"]),
    ]
    txt.append(
        csv(
            "account,team,regular,sealed",
            ((a, *r) for a, q in card["quotes"].items() for r in q),
        )
    )
    return REQUEST + "\n\n" + "\n\n".join(txt)


def receipt(card, booked):
    return (
        "Close | "
        + card["branch"]
        + " | shift "
        + str(card["shift"] - 1)
        + "\nstop,booked\n"
        + "\n".join(f"{i},{v}" for i, v in enumerate(booked, 1))
    )


def make(model, seed, t):
    pts, fin = model
    docs = schedules(pts, fin, seed)
    rng = random.Random(seed)
    road = [
        [x["team"], int(x["detour"]), x["checkout"]]
        for x in rows(docs["road" + str(t)][1])
    ]
    stops = rows(docs["stop" + str(t)][1])
    pricing = {x["account"]: [] for x in stops}
    for team in TEAMS:
        for x in rows(docs["travel" + team][1]):
            pricing[x["account"]].append([team, x["regular"], x["sealed"]])
    board = allocate(pts, fin, docs, {}, t)
    cur = {v["account"]: v for v in board.values()}
    card = dict(
        branch="Depot " + str(rng.randrange(1000, 9999)),
        shift=t,
        roads=road,
        stops=[
            [int(s["stop"]), s["account"], cur[s["account"]]["care"], int(s["limit"])]
            for s in stops
        ],
        quotes=pricing,
    )
    # Realize a legal preceding ledger. Only fully accepted assignments can be removed.
    prev = allocate(pts, fin, docs, {}, t - 1)
    post = {
        k: {f: v[f] for f in ("care", "lot", "route", "crew")} for k, v in prev.items()
    }
    keys = sorted(prev, key=lambda k: prev[k]["stop"])

    def fold(actions):
        seats = dispatch(prev, actions)
        history = {k: {"booked": v} for k, v in seats.items()}
        real = allocate(pts, fin, docs, history, t)
        booked = [seats.get(k, "unfilled") for k in keys]
        gold = independent(card, booked)
        assert gold["crew"] == [v["crew"] for v in real.values()]
        return dict(booked=booked, gold=gold)

    first = fold(post)
    for i, k in enumerate(keys):
        team = first["booked"][i]
        if team == "unfilled":
            continue
        second = fold({ref: v for ref, v in post.items() if ref != k})
        assert [j for j in range(12) if first["booked"][j] != second["booked"][j]] == [
            i
        ]
        signed = next(x[-1] for x in road if x[0] == team) == "signed"
        changes = [
            j + 1
            for j, (x, y) in enumerate(
                zip(first["gold"]["crew"], second["gold"]["crew"])
            )
            if x != y
        ]
        if signed:
            assert not changes and first["gold"] == second["gold"]
        yield dict(
            seed=seed,
            slot=i + 1,
            team=team,
            signed=signed,
            card=card,
            worlds=[first, second],
            changes=changes,
        )


def trials():
    model = base()
    for j, seed in enumerate(SEEDS):
        # Freeze the first contrasting board with a downstream change, never use model outcomes.
        for step in range(40):
            variants = list(make(model, seed + step, 7 + j))
            if any(len(x["changes"]) >= 2 for x in variants) and any(
                x["signed"] for x in variants
            ):
                break
        x = next(v for v in variants if len(v["changes"]) >= 2)
        if j % 2 == 1:
            x["worlds"].reverse()
        x["index"] = j
        x["controls"] = sum(v["signed"] for v in variants)
        x["variants"] = len(variants)
        yield x


def proof(case):
    card = case["card"]
    pair = case["worlds"]
    public = present(card)
    a, b = [receipt(card, x["booked"]) for x in pair]
    masked = [s.splitlines() for s in (a, b)]
    for v in masked:
        v[case["slot"] + 1] = "<withheld>"
    assert masked[0] == masked[1] and a != b
    assert len(card["stops"]) == 12 and sum(map(len, card["quotes"].values())) == 144
    return dict(
        case=case["index"],
        seed=case["seed"],
        current=sha(public),
        masked=sha(masked[0]),
        previous=[sha(a), sha(b)],
        changes=case["changes"],
        controls=case["controls"],
        variants=case["variants"],
    )


def export(dest):
    dest.mkdir(parents=True, exist_ok=True)
    for p in trials():
        root = dest / str(p["index"])
        root.mkdir(exist_ok=True)
        (root / "desk.txt").write_text(present(p["card"]))
        for j, w in enumerate(p["worlds"]):
            (root / f"close-{j}.txt").write_text(receipt(p["card"], w["booked"]))
        print(proof(p))


if __name__ == "__main__":
    export(Path(sys.argv[1]))
