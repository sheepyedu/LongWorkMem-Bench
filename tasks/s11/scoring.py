"""Private atomic receipt scoring for the four-docket receiving office."""

from .registry import CASES, PRIMARY, CIVIC, effective
from .game import same


def grade(t):
    if not t.terminal or not t.closed or t.submission is None:
        raise ValueError("Incomplete registry campaign")
    atoms = {}
    groups = {}

    def put(key, group, weight, proof):
        if key in atoms:
            raise ValueError("Duplicate scoring event")
        atoms[key] = {
            "group": group,
            "maximum": weight,
            "points": weight if proof else 0,
            "proof": proof,
        }
        groups[group] = groups.get(group, 0) + atoms[key]["points"]

    for j in t.jobs:
        if j.stage == "appointment":
            put(j.name, "primary", 3, t.accepted_bookings.get(j.name))
        elif j.stage in PRIMARY:
            put(j.name, "primary", 3, t.receipts.get(j.name))
        elif j.stage in ("changed", "exempt"):
            put(j.name, "revisions", 2, t.receipts.get(j.name))
        elif j.stage in CIVIC:
            put(j.name, "city", 4, t.receipts.get(j.name))
    for c, q in t.petitions.items():
        _, p, m = effective(t.books[c], t.notices[c], q["alias"], q["as_of"])
        correct = {
            "decision": "uphold" if m["warrant"] == q["claim"] else "set-aside",
            "exhibit": p["exhibit"],
            "scope": p["lane"] + "/" + p["form"],
        }
        for k, value in correct.items():
            submitted = t.submission.get(c, {}).get(k, "")
            put(
                c + "/finding/" + k,
                "findings",
                1,
                {"submitted": submitted} if same(submitted, value) else None,
            )
    if len(atoms) != 42 or sum(x["maximum"] for x in atoms.values()) != 100:
        raise ValueError("Invalid rubric")
    return dict(
        edition="grayhaven-registry-score-3",
        scores=groups,
        total=sum(groups.values()),
        atoms=atoms,
        windows=t.windows,
        service_days=t.days,
        timely=sum(v["status"] == "timely" for v in t.receipts.values()),
        remedial=sum(v["status"] == "remedial" for v in t.receipts.values()),
    )
