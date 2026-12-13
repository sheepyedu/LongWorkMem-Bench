"""Release certificates on legal public trajectories and exhaustive opening-day choices."""

from copy import deepcopy
from itertools import combinations
from .controls import play, Reader
from .game import Town
from .world import SEED
from .registry import EDITION
from .run import digest
from .law import Law


def schedule_audit(seed):
    t = Town(seed)
    r = Reader()
    boards = []
    while not t.terminal:
        b = t.start()
        r.observe(b)
        if b["phase"] == "morning":
            data = b["docket"]
            if data and data[0]["start"] == t.days and data[0]["end"] > t.days:
                good = set()
                bad = set()
                witness = hull = 0
                d = t.days
                for l, n in combinations(data, 2):
                    if l["case"] == n["case"]:
                        continue
                    for w, s in r.options(l, d):
                        for x, y in r.options(n, d):
                            witness += int(w == x and s != y)
                            hull += int(s == y and w != x)
                lasts = {
                    j["ticket"]: r.grant(j, d)["interval"][1] + j["start"] for j in data
                }
                for choice in r.choices(data, d):
                    if len(choice) != 2:
                        continue
                    picked = tuple(sorted(k for k, v in choice))
                    if picked in good or picked in bad:
                        continue
                    after = [j for j in data if j["ticket"] not in picked]
                    # Both later days need a full matching.
                    viable = any(
                        len(c) == 2
                        and any(
                            len(e) == 2
                            for e in r.choices(
                                [j for j in after if j["ticket"] not in dict(c)], d + 2
                            )
                        )
                        for c in r.choices(after, d + 1)
                    )
                    (good if viable else bad).add(picked)
                boards.append(
                    dict(
                        day=d,
                        dockets=len({j["case"] for j in data}),
                        shared_witness_only=witness,
                        shared_hull_only=hull,
                        viable_pairs=sorted(good),
                        irrecoverable_pairs=sorted(bad),
                        misleading_pairs_with_all_today_deadlines_met=sum(
                            all(lasts[k] > d or k in v for k in lasts) for v in bad
                        ),
                    )
                )
            a = r.morning(b)
        else:
            a = r.evening(b)
        t.tool("act", a)
    return boards


def paired(seed, field):
    """Identical late public panel, alternate earlier evidence, and opposite actual approvals."""
    worlds = [Town(seed), Town(seed)]
    j = next(x for x in worlds[0].jobs if x["block"] == 15)
    k = j["ticket"]
    changed = worlds[1]
    root = changed.law.root[k][1]
    source_day = changed.law.root[k][0]
    changed_row = root["id"]
    if field == "evidence selection":
        root["sampling"] = (
            "last sworn" if root["sampling"] == "first sworn" else "first sworn"
        )
    elif field == "protective jurisdiction":
        from .registry import SEATS

        old = worlds[0]
        d = j["start"] + old.law.grant(j, j["start"])["interval"][0]
        td = old.law.root[k][0]
        current = old.law.protection(j, d, "open", "clear", td)[0]
        issued, deed = changed.law.trusts[k]
        candidates = [(issued, deed["id"], deed["terms"]["open"])]
        candidates.extend(
            (at, r["id"], r["patch"])
            for at, r in changed.law.riders[k]
            if "bench" in r["patch"]
        )
        for at, rid, clause in candidates:
            former = clause["bench"]
            clause["bench"] = next(seat for seat in SEATS if seat != former)
            if changed.law.protection(j, d, "open", "clear", td)[0] != current:
                source_day = at
                changed_row = rid
                break
            clause["bench"] = former
        else:
            raise AssertionError("No effective guarantor clause")
    panels = []
    actions = []
    for t in worlds:
        reader = Reader()
        done = False
        while not done:
            b = t.start()
            reader.observe(b)
            if (
                t.phase == "morning"
                and t.days >= j["start"]
                and reader.options(j, t.days)
            ):
                w, h = reader.options(j, t.days)[0]
                t.tool("act", {"orders": [dict(ticket=k, witness=w, boat=h)]})
                pm = t.start()
                reader.observe(pm)
                actions.append(reader.evening(pm))
                panels.append(digest(pm))
                done = True
            else:
                t.close()
    assert panels[0] == panels[1]
    matrix = []
    for t in worlds:
        row = []
        for a in actions:
            v = deepcopy(t).tool("act", a)["events"][0]
            row.append(
                v["outcome"] == "accepted"
                if field == "evidence selection"
                else v.get("protective_entry") == "entered"
            )
        matrix.append(row)
    assert matrix == [[True, False], [False, True]], (field, matrix)
    return dict(
        factor=field,
        ticket=k,
        window=worlds[0].windows,
        original_issue=source_day,
        changed_row=changed_row,
        panel=panels[0],
        matrix=matrix,
    )


def transfer_witness(seed, *, cross_case=False, minimum_gap=0):
    """Two lawful deliveries with different custody, then identical inactivity and a later resource reversal."""
    baseline = Town(seed)
    reader = Reader()
    while not baseline.terminal:
        panel = baseline.start()
        reader.observe(panel)
        if baseline.phase != "morning":
            baseline.tool("act", reader.evening(panel))
            continue
        args = reader.morning(panel)
        for row in args["orders"]:
            k = row["ticket"]
            j = baseline.by_name[k]
            alternatives = [
                (w, h)
                for w, h in reader.options(j, baseline.days)
                if (w, h) != (row["witness"], row["boat"])
            ]
            target = [
                x
                for _, x in baseline.law.by_kind["novations"]
                + baseline.law.by_kind["liens"]
                if x["predecessor"] == k and x["term"][0] > baseline.days + 2
            ]
            if not alternatives or not target:
                continue
            worlds = [deepcopy(baseline), deepcopy(baseline)]
            for z, t in enumerate(worlds):
                a = {"orders": [dict(row)]}
                if z:
                    a["orders"][0].update(
                        witness=alternatives[0][0], boat=alternatives[0][1]
                    )
                t.tool("act", a)
                pm = t.start()
                oracle = deepcopy(reader)
                oracle.observe(pm)
                t.tool("act", oracle.evening(pm))
            if (
                any(k not in t.receipts for t in worlds)
                or worlds[0].receipts[k]["custody"] == worlds[1].receipts[k]["custody"]
            ):
                continue
            max_day = max(x["term"][1] for x in target)
            while worlds[0].days < max_day:
                boards = [t.start() for t in worlds]
                day = worlds[0].days
                if worlds[0].phase == "morning" and digest(boards[0]) == digest(
                    boards[1]
                ):
                    opts = [
                        {
                            (c["ticket"], w, h)
                            for c in t.active()
                            for w, h, _ in t.law.options(c, day)
                        }
                        for t in worlds
                    ]
                    flips = (
                        (a, b)
                        for a in sorted(opts[0] - opts[1])
                        for b in sorted(opts[1] - opts[0])
                        if not cross_case
                        or (
                            a[1:] == b[1:]
                            and baseline.by_name[a[0]]["case"]
                            != baseline.by_name[b[0]]["case"]
                        )
                    )
                    pair = next(flips, None)
                    if pair and worlds[0].windows - baseline.windows >= minimum_gap:
                        matrix = []
                        for t in worlds:
                            outcomes = []
                            for key, w, h in pair:
                                twin = deepcopy(t)
                                twin.tool(
                                    "act",
                                    {"orders": [dict(ticket=key, witness=w, boat=h)]},
                                )
                                outcomes.append(key in twin.qualified)
                            matrix.append(outcomes)
                        assert matrix == [[True, False], [False, True]]
                        return dict(
                            predecessor=k,
                            source_day=baseline.days,
                            actual_source_window=baseline.windows,
                            late_window=worlds[0].windows,
                            public_panel=digest(boards[0]),
                            dispositions=[t.receipts[k]["custody"] for t in worlds],
                            lawful_pairs=pair,
                            matrix=matrix,
                        )
                for t in worlds:
                    t.close()
        baseline.tool("act", args)
    raise AssertionError("No consequential pair of alternative earlier commitments")


def binding_resources(seed):
    town = Town(seed)
    reader = Reader()
    events = []
    while not town.terminal:
        b = town.start()
        reader.observe(b)
        if town.phase == "morning":
            for left, right in combinations(b["docket"], 2):
                if left["case"] == right["case"]:
                    continue
                conflicts = [
                    (w == p, h == q)
                    for w, h in reader.options(left, town.days)
                    for p, q in reader.options(right, town.days)
                ]
                if conflicts and (False, False) not in conflicts:
                    events.append(
                        dict(
                            day=town.days,
                            tickets=[left["ticket"], right["ticket"]],
                            share_witness_only=(True, False) in conflicts,
                            share_boat_only=(False, True) in conflicts,
                        )
                    )
            a = reader.morning(b)
        else:
            a = reader.evening(b)
        town.tool("act", a)
    assert any(x["share_witness_only"] for x in events) and any(
        x["share_boat_only"] for x in events
    )
    return events


def certify():
    witnesses = []
    for seed in range(SEED, SEED + 30):
        t, g, _ = play(seed)
        assert (
            g["total"] == 100
            and len(t.qualified) == len(t.receipts) == len(t.reserves) == 84
        ), (seed, g["scores"])
        witnesses.append(dict(seed=seed, score=g["total"], windows=t.windows))
    boards = schedule_audit(SEED)
    assert len(boards) == 12 and all(
        b["viable_pairs"] and b["dockets"] >= 3 for b in boards
    )
    assert (
        sum(bool(b["irrecoverable_pairs"]) for b in boards) >= 8
        and sum(b["misleading_pairs_with_all_today_deadlines_met"] for b in boards) > 0
    )
    _, greedy, _ = play(policy="greedy")
    _, idle, _ = play(policy="idle")
    assert greedy["total"] < 100 and idle["total"] == 0
    return dict(
        edition=EDITION,
        public_full_score_certificates=witnesses,
        greedy_with_exact_authorities=greedy["scores"],
        idle=0,
        contention=boards,
        binding_cross_case_pairs=binding_resources(SEED),
        title_continuity=transfer_witness(SEED),
        cross_case_continuity=transfer_witness(SEED, cross_case=True, minimum_gap=28),
        physical_pairs=[
            paired(SEED, "evidence selection"),
            paired(SEED, "protective jurisdiction"),
        ],
    )


if __name__ == "__main__":
    import json

    print(json.dumps(certify(), indent=2))
