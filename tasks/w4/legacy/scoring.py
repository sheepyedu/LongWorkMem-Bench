from .desk import ledger
from .records import DAYS


def score_rights(run, atoms, rights):
    posted, _ = ledger(run, 12)
    for a in atoms:
        if a["field"] == "柜面实际席位" and a["turn"] in DAYS:
            a["maximum"] = 0.5
            a["earned"] = 0.5 if a["earned"] else 0
    hits = 0
    for day, orders in rights.items():
        for child, (case, old, reserve) in orders.items():
            row = posted.get((day, child), {})
            for field, want in (("旧约席", old), ("承继席", reserve)):
                got = row.get(field)
                passed = got == want
                hits += passed
                atoms.append(
                    dict(
                        id=f"R{day:02}/{case}/{child}/{field}",
                        turn=day,
                        case=case,
                        field=field,
                        maximum=0.125,
                        earned=0.125 if passed else 0,
                        expected=want,
                        observed=got,
                        evidence=f"权益柜/{day}/{child}",
                        responsibility="履约",
                    )
                )
    atoms.sort(key=lambda a: a["id"])
    assert abs(sum(a["maximum"] for a in atoms) - 100) < 1e-8
    return dict(correct=hits, applicable=sum(2 * len(o) for o in rights.values()))
