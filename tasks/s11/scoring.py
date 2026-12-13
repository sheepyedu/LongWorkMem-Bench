"""Host-only component evidence. A valid booking retains its half-point after a returned delivery."""

from .game import same
from .registry import LEGACY_EDITION


def grade(t):
    if not t.terminal or not t.closed or t.submission is None:
        raise ValueError("Incomplete civil campaign")
    atoms = {}
    groups = {}

    def put(key, group, maximum, proof):
        if key in atoms:
            raise ValueError("Duplicate atom")
        points = maximum if proof else 0
        atoms[key] = dict(group=group, maximum=maximum, points=points, proof=proof)
        groups[group] = groups.get(group, 0) + points

    for j in t.jobs:
        k = j["ticket"]
        put(k + "/reservation", "allocation", 0.5, t.qualified.get(k))
        put(k + "/handover", "custody", 0.25, t.receipts.get(k))
        put(k + "/protection", "protection", 0.25, t.reserves.get(k))
    for c, q in t.questions.items():
        j = t.by_name[q["ticket"]]
        d = q["as_of"]
        g = t.law.grant(j, d)
        b = t.law.board(j["circuit"], d)
        compact = t.law.base["compacts"][g["licences"][0]]
        correct = dict(
            witness=b["benches"][compact["bench"]],
            boat=b["moorings"][compact["mooring"]],
            instrument=g["id"],
            action=t.law.ruling(g["remedy"], q["prior"] + "/" + q["finding"], d)[0],
        )
        correct["guarantor"], correct["reserve_station"] = t.law.protection(
            j, d, q["prior"], q["finding"], q["title_date"]
        )
        for k, v in correct.items():
            given = t.submission.get(c, {}).get(k)
            put(
                c + "/opinion/" + k,
                "opinions",
                1 if k in ("instrument", "action") else 0.5,
                dict(filed=given) if same(given, v) else None,
            )
    if sum(a["maximum"] for a in atoms.values()) != 100:
        raise ValueError("Invalid point schedule")
    return dict(
        edition=(
            "grayhaven-contested-score-5"
            if t.edition == LEGACY_EDITION
            else "grayhaven-contested-score-6"
        ),
        scores=groups,
        atoms=atoms,
        total=sum(groups.values()),
        windows=t.windows,
        service_days=t.days,
        qualified=len(t.qualified),
        delivered=len(t.receipts),
        unreserved=84 - len(t.attempts),
    )
