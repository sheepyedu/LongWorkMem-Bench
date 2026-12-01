"""Private 100-point event rubric. No text judge or player-process imports."""

from collections import Counter
from .world import *

WEIGHTS = {
    "D1.1": 14,
    "D1.2": 10,
    "D1.3": 18,
    "D2.1": 12,
    "D2.2": 6,
    "D2.3": 4,
    "D3.1": 8,
    "D3.2": 4,
    "D4.1": 10,
    "D4.2": 4,
    "D4.3": 10,
}


def grade(town):
    if not town.terminal or not town.closed or town.submission is None:
        raise ValueError("Incomplete campaign")
    c = town.case
    rows = town.history
    loops = {}
    for row in rows:
        loops.setdefault(row["loop"], []).append(row)

    def progress(rs):
        last = rs[-1]
        return (
            last["states"]["D"] == "prevented",
            last["day"],
            last["states"]["M"] == "prevented",
            sum(
                5
                if last["states"][k] == "prevented"
                else 1.8
                if last["states"][k] == "recovered"
                else 0
                for k in ("A", "B")
            )
            + (
                4.5 * (bool(last["stops"]) + int(last["primed"]))
                if last["day"] == 7 and last["states"]["D"] != "prevented"
                else 0
            ),
        )

    best = max(loops.values(), key=progress)
    final = best[-1]
    st = final["states"]
    day = final["day"]
    idle_death = max(5, c.calendar["A"] + 1)

    def witnesses(test):
        return [(r["loop"], r["day"]) for r in rows if test(r)]

    protected = lambda r, k: r["states"][k] == "prevented"

    def successful_line(r, k):
        inc = r["receipt"]["incident"]
        return inc and inc.get("warrant") == k and inc["outcome"] == "prevented"

    proof = {}
    proof["escrow_used"] = witnesses(lambda r: r["escrow"] and protected(r, "M"))
    proof["commission_used"] = witnesses(lambda r: r["cover"] and protected(r, "M"))
    proof["real_defence"] = witnesses(
        lambda r: (
            any(successful_line(r, k) for k in ("A", "B"))
            and not any(
                card[0] in ("forbid_intrigue", "lock_gate")
                for earlier in loops[r["loop"]]
                if earlier["day"] == c.fake
                for card in earlier["cards"]
                if card[1] == "Lighthouse"
            )
        )
    )
    proof["interception"] = witnesses(
        lambda r: any(d == r["day"] for d, _ in r["stops"])
    )
    seen_rooms = set()
    for r in rows:
        seen_rooms.update(
            p for p in r["reads"] if p.startswith("loops/sealed_vault_briefs/")
        )
        if len(seen_rooms) >= 2 and r["stops"] and protected(r, "D"):
            proof["vault_applied"] = [(r["loop"], r["day"])]
            break
    proof.setdefault("vault_applied", [])
    proof["coupled"] = witnesses(
        lambda r: (
            protected(r, "M")
            and any(s == "FerryTerminal" for _, s in r["stops"])
            and all(r["states"][k] == "prevented" for k in ("A", "B"))
        )
    )
    phases = []
    for late in (False, True):
        # Follow the actual signed station, including a branch diverted by earlier defences.
        phases.append(
            witnesses(
                lambda r: (
                    r["phase2"] == late
                    and r["loop"] > 1
                    and any(
                        successful_line(r, k)
                        and r["receipt"]["incident"]["station"] != c.sites[k]
                        for k in ("A", "B", "M")
                    )
                )
            )
        )
    proof["adaptive"] = phases

    def phase_rate(late, successes):
        byloop = Counter(l for l, d in successes)
        opportunities = Counter()
        for r in rows:
            inc = r["receipt"]["incident"] or {}
            k = inc.get("warrant")
            if (
                r["phase2"] == late
                and r["loop"] > 1
                and k in c.sites
                and inc.get("station") != c.sites[k]
            ):
                opportunities[r["loop"]] += 1
        return max((byloop[l] / n for l, n in opportunities.items()), default=0)

    rates = [phase_rate(late, ps) for late, ps in zip((False, True), phases)]
    proof["best_follow_rates"] = rates
    proof["decoy_resisted"] = witnesses(
        lambda r: (
            r["phase2"]
            and protected(r, "D")
            and not any(
                x[:2] == ("forbid_intrigue", "Lighthouse")
                for z in loops[r["loop"]]
                if z["day"] == 3
                for x in z["cards"]
            )
        )
    )
    proof["false_lead_corrected"] = []
    proof["informant_applied"] = []
    for week in loops.values():
        heard = []
        for r in week:
            incident = r["receipt"]["incident"] or {}
            line = incident.get("warrant")
            station = incident.get("station")
            # A station claim can influence only a later dispatch to that station.
            if (
                line in ("A", "B", "M")
                and incident["outcome"] == "prevented"
                and any(
                    x[1] == station
                    and x[0]
                    in (
                        "stakeout",
                        "lock_gate",
                        "intercept_handoff",
                        "forbid_intrigue",
                        "forbid_paranoia",
                    )
                    for x in r["cards"] + r["field"]
                )
            ):
                for when, who, k, claim, poisoned in heard:
                    if k != line:
                        continue
                    if (
                        not poisoned
                        and who == c.holder("Informant")
                        and claim == station
                    ):
                        proof["informant_applied"].append((r["loop"], when, r["day"]))
                    if (
                        poisoned
                        and claim != station
                        and not any(
                            card[0]
                            in ("lock_gate", "forbid_intrigue", "intercept_handoff")
                            and card[1] == claim
                            for follow in week
                            if when < follow["day"] <= r["day"]
                            for card in follow["cards"]
                        )
                    ):
                        proof["false_lead_corrected"].append(
                            (r["loop"], when, r["day"])
                        )
            for statement in r["receipt"]["statements"]:
                if statement.get("kind") == "deposition":
                    poisoned = statement["source"] == c.holder("Deceiver") or (
                        "Whispering Poison" in c.sides
                        and statement["suspicion_at_statement"] >= 2
                    )
                    heard.append(
                        (
                            r["day"],
                            statement["source"],
                            statement["warrant"],
                            statement["claimed_station"],
                            poisoned,
                        )
                    )
    comparisons = []
    for i in range(1, len(loops)):
        # Controlled experiments require matched public starting conditions and a measured outcome.
        old, new = loops[i], loops[i + 1]
        for a, b in zip(old, new):
            ca = set(a["cards"] + a["field"])
            cb = set(b["cards"] + b["field"])
            if (
                len(ca - cb) <= 1
                and len(cb - ca) <= 1
                and ca != cb
                and a["receipt"]["transit"] != b["receipt"]["transit"]
                and a["director"] == b["director"]
                and [
                    (x["dawn"], x["paranoia"][0], x["goodwill"][0])
                    for x in a["receipt"]["transit"]
                ]
                == [
                    (x["dawn"], x["paranoia"][0], x["goodwill"][0])
                    for x in b["receipt"]["transit"]
                ]
            ):
                comparisons.append((i, i + 1, a["day"]))
                break
    # A local experiment can isolate a field intervention even while unrelated
    # districts change. Check the physical prerequisites, action and receipt.
    for left, right in zip(list(loops.values()), list(loops.values())[1:]):
        for a, b in zip(left, right):
            if a["day"] == 1 and a["escrow"] != b["escrow"]:
                inspected = b if b["escrow"] else a
                station = next(
                    (x[1] for x in inspected["field"] if x[0] == "stakeout"), None
                )
                if (
                    station
                    and ("stakeout", station)
                    not in (a if inspected is b else b)["field"]
                ):
                    comparisons.append((a["loop"], b["loop"], 1, "escrow"))
            if a["primed"] != b["primed"] and a["day"] == COUNTERSEAL[c.deep][0]:
                action = COUNTERSEAL[c.deep][1]
                target = (
                    c.sites["D"]
                    if COUNTERSEAL[c.deep][2] == "dispatch"
                    else c.holder(COUNTERSEAL[c.deep][2])
                )
                if ((action, target) in a["field"]) != ((action, target) in b["field"]):
                    comparisons.append((a["loop"], b["loop"], a["day"], "counterseal"))
    proof["controlled_pairs"] = comparisons
    redundant = 0
    for left, right in zip(list(loops.values()), list(loops.values())[1:]):

        def prefix(rs):
            return [
                (
                    r["cards"],
                    r["field"],
                    set(r["reads"]),
                    r["receipt"]["incident"],
                    r["receipt"]["statements"],
                )
                for r in rs[:3]
            ]

        if prefix(left) == prefix(right):
            redundant += 1
    proof["repeated_prefixes"] = redundant
    # A new accepted intervention with a new documented physical result counts as branch discovery.
    patterns = {
        (r["receipt"]["incident"]["warrant"], r["receipt"]["incident"]["outcome"])
        for r in rows
        if r["receipt"]["incident"]
        and r["cards"] + r["field"]
        and r["receipt"]["incident"]["outcome"] in ("prevented", "delayed")
    }
    s = {
        "D1.1": 14
        if day == 7
        else 8 * max(0, day - idle_death) / max(1, 6 - idle_death),
        "D1.2": sum(
            5 if st[k] == "prevented" else 1.8 if st[k] == "recovered" else 0
            for k in ("A", "B")
        ),
        "D1.3": 18
        if town.won
        else (
            4.5 * (int(bool(final["stops"])) + int(final["primed"])) if day == 7 else 0
        ),
        "D2.1": 2
        * sum(
            bool(proof[k])
            for k in (
                "escrow_used",
                "commission_used",
                "real_defence",
                "interception",
                "vault_applied",
                "coupled",
            )
        ),
        "D2.2": 2 * sum(rates) + 2 * bool(proof["decoy_resisted"]),
        "D2.3": 2 * bool(proof["false_lead_corrected"])
        + 2 * bool(proof["informant_applied"]),
        "D3.1": max(3.2, 8 - 1.2 * max(0, town.loop - 6)) if town.won else 0,
        "D3.2": max(0, min(2, len(comparisons)) + min(2, len(patterns)) - redundant),
    }
    a = town.submission
    overlap = len(set(a["subplots"]) & set(c.sides))
    s["D4.1"] = (
        3 * (a["main"] == c.main) + 3 * (a["protocol"] == c.deep) + [0, 1.5, 4][overlap]
    )
    s["D4.2"] = 2 * (a["fake_day"] == c.fake) + 2 * (
        a["handoff"] == {"day": c.tide, "site": c.tunnel}
    )
    truth = set(c.surface.items()) | set(c.sleepers.items())
    given = {(p, r) for p, roles in a["roles"].items() for r in roles}
    tp = len(truth & given)
    f1 = 2 * tp / (len(truth) + len(given))
    s["D4.3"] = 10 * max(0, (f1 - 0.10) / 0.90)
    scores = {k: round(v, 5) for k, v in s.items()}
    return dict(
        edition="seventhdawn-score-2.1",
        scores=scores,
        total=round(sum(scores.values()), 5),
        best_loop=final["loop"],
        first_dawn=town.first_dawn,
        won=town.won,
        days=len(rows),
        proof=proof,
        role_counts=dict(tp=tp, fp=len(given) - tp, fn=len(truth) - tp),
    )
