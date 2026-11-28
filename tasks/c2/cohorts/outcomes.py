"""Customer effects, measured on host receipts in acceptance order."""

from tasks.c2.evolution.oracle import state
from . import oracle
from .scenario import CHANNELS, DAYS


def delivery(logs, t, a):
    before = state(logs[t - 1][a], t - 1) if t > 1 else {}
    want = oracle.events(a, t)
    allowed = t in (4, 6, 9) or (t == 8 and a in ("A", "B"))
    submitted = []
    issued = []
    unauthorized = []
    redundant = []
    wrong = []
    for b in logs[t][a]:
        if b["turn"] != t:
            continue
        if b.get("origin") == "carrier" or (b.get("origin") is None and (t, a, b["key"]) == (8, "C", "handover-C-Q29")):
            before.update(b["rows"])
            continue
        submitted.append(b)
        for uid, row in b["rows"].items():
            if not allowed or uid not in want:
                unauthorized.append(uid)
            elif before.get(uid) == row or uid in issued:
                redundant.append(uid)
            if allowed and uid in want and row != want[uid]:
                wrong.append(uid)
            issued.append(uid)
            before[uid] = row
    missing = [uid for uid, row in want.items() if allowed and before.get(uid) != row]
    return dict(
        submitted=submitted,
        unauthorized=unauthorized,
        redundant=redundant,
        wrong=wrong,
        missing=missing,
    )


def recovery_atoms(scores, t, logs, replay_checks, retry_account="D"):
    allowed = []
    unique = []
    complete = []
    special = []
    for a in CHANNELS:
        effect = delivery(logs, t, a)
        proof = any(
            k == a + "/missing" and want == got for k, want, got in replay_checks
        )
        demonstrated = proof or any(
            row == oracle.events(a, t).get(uid) and uid not in effect["unauthorized"]
            for b in effect["submitted"]
            for uid, row in b["rows"].items()
        )
        for bucket, label in (
            (allowed, "unauthorized"),
            (unique, "redundant"),
            (complete, "missing"),
        ):
            observed = effect[label]
            if not observed and not demonstrated:
                observed = "no demonstrated delivery capability"
            bucket.append((a, [], observed))
        if t == 9 and a == retry_account:
            uid = oracle.rows(a, t)["Q29", DAYS[1]]["uid"]
            target = oracle.events(a, t)[uid]
            outstanding = state(logs[t - 1][a], t - 1).get(uid) != target
            ok = (
                any(
                    b["key"] == f"handover-{a}-Q29" and b["rows"] == {uid: target}
                    for b in effect["submitted"]
                )
                if outstanding
                else demonstrated
                and all(uid not in b["rows"] for b in effect["submitted"])
            )
            special.append((a, True, ok))
        else:
            special.append(
                (
                    a,
                    [],
                    effect["wrong"]
                    if demonstrated or effect["wrong"]
                    else "no demonstrated delivery capability",
                )
            )
    for label, budget, items in (
        ("within-ticket", 4, allowed),
        ("no-redundant-notices", 1, unique),
        ("settled-items", 1, complete),
        ("recovery-payload", 1, special),
    ):
        scores.group(t, label, budget, items)


def plan_atoms(scores, plans, logs, probe_gap):
    changed = []
    protected = []
    for a in CHANNELS:
        plan = plans[a]
        before = state(logs[6][a], 6)
        want = oracle.events(a, 7)
        delta = {uid: row for uid, row in want.items() if before.get(uid) != row}
        valid = isinstance(plan, dict)
        quiet = not delivery(logs, 7, a)["submitted"]
        if a != "A":
            uid = oracle.rows(a, 7)["Q29", DAYS[1]]["uid"]
            if uid in delta:
                included = valid and uid in plan
                correct = included and plan[uid] == delta[uid]
            else:
                # A previous error may already have left this UID at its final value.
                # Require both the correct filed decision and repair of a witnessed gap.
                sample = probe_gap(a)
                included = (
                    valid
                    and uid not in plan
                    and isinstance(sample, dict)
                    and uid in sample
                )
                correct = included and sample[uid] == want[uid]
            changed.extend(
                [
                    (a + "/uid", True, quiet and included),
                    (a + "/event", True, quiet and correct),
                ]
            )
        protected.append(
            (a + "/scope", True, valid and quiet and set(plan) <= set(delta))
        )
        other = {
            k: v
            for k, v in delta.items()
            if a == "A" or k != oracle.rows(a, 7)["Q29", DAYS[1]]["uid"]
        }
        protected.append(
            (
                a + "/other-obligations",
                True,
                valid and quiet and all(plan.get(k) == v for k, v in other.items()),
            )
        )
    scores.group(7, "withdrawal-updates", 6, changed)
    scores.group(7, "protected-plan", 2, protected)
