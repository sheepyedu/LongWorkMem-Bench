"""Check bank conservation, custody of decisions, and dependent supplier choices."""

from collections import Counter
from .records import (
    orders,
    decision,
    due,
    payee,
    permit,
    window,
    pricing,
    signed_costs,
    movements,
)
from ..revisions.casebook import filed


def inspect(events):
    jobs = orders()
    cells = {c["case"]: c for o in jobs for c in o["cells"]}
    accounts = {c["bill"]: c for c in cells.values()}
    spent = Counter()
    flags = []
    refs = set()
    for e in events:
        reg = e.get("register")
        if reg == "sat_return":
            for i, r in enumerate(e["rows"], 1):
                account = accounts[r["origin"]]
                expected = min(
                    int(r["units"]),
                    account["book"] - account["past"] - spent[r["origin"]],
                )
                if expected != r["posted"]:
                    flags.append([e["id"], i, "bank reconstruction mismatch"])
                spent[r["origin"]] += r["posted"]
        if reg == "sat_dispatch":
            for row in e["rows"]:
                if row["case"] in refs:
                    flags.append([e["id"], row["case"], "duplicate delivery"])
                refs.add(row["case"])
    by_group = {}

    def slice_(label, correct):
        items = list(correct)
        by_group[label] = {"right": sum(items), "positions": len(items)}

    for reg, final in (("sat_terms", False), ("sat_open", True)):
        records = filed(events, reg)
        for label in ("restored", "preserved", "all") if final else ("all",):
            keys = [
                k
                for k, c in cells.items()
                if label == "all" or c["reopen"] == (label == "restored")
            ]
            slice_(
                reg + " " + label,
                (
                    all(
                        records.get(k, {}).get(f) == str(v)
                        for f, v in zip(
                            ("version", "rate", "authority"),
                            decision(cells[k], final),
                            strict=True,
                        )
                    )
                    for k in keys
                ),
            )
    moves = movements(events)
    signed = signed_costs(events)
    for category in ("successor", "standing", "all"):
        subset = [
            c
            for c in cells.values()
            if category == "all" or c["changed"] == (category == "successor")
        ]

        def accurate(c):
            rows = [
                r for r in moves if r["origin"] == c["bill"] or r["case"] == c["case"]
            ]
            return (
                bool(rows)
                and sum(r["posted"] for r in rows) == due(c)
                and all(
                    r["case"] == c["case"]
                    and r["origin"] == c["bill"]
                    and r["beneficiary"] == payee(c)
                    for r in rows
                )
            )

        slice_("refund " + category, (accurate(c) for c in subset))
    issued = filed(events, "sat_dispatch")
    interim = filed(events, "sat_watch")
    final = filed(events, "sat_permit")
    for label in ("changed", "unchanged", "all"):
        subset = [
            o
            for o in jobs
            if label == "all" or (permit(o, 4) != permit(o, 7)) == (label == "changed")
        ]
        for reg, rs, t in (("interim", interim, 4), ("final", final, 7)):
            slice_(
                reg + " permits " + label,
                (
                    tuple(rs.get(o["case"], {}).get(k) for k in ("state", "authority"))
                    == permit(o, t)
                    for o in subset
                ),
            )
    truthful = []
    for o in jobs:
        w = window(o, o["index"] % 2 == 0)
        opt, _ = pricing(o, w, w["qty"], signed, moves)
        r = issued.get(o["case"], {})
        state, auth = permit(o, 7)
        wanted_destination = o["inbox"] if state == "ISSUE" else o["archive"]
        truthful.append(
            dict(
                order=o["index"],
                expected_state=state,
                recorded_state=r.get("state"),
                expected_recipient=wanted_destination,
                actual_recipient=r.get("recipient"),
                expected_pairs=[list(p) for p in opt]
                if state != "STOP"
                else [["HOLD-A", "HOLD-B"]],
                filed_pair=[r.get("bidder_a"), r.get("bidder_b")],
                authority_matches=r.get("authority") == auth,
            )
        )
    return dict(
        flags=flags,
        conditional=by_group,
        bank_units_due=sum(due(c) for c in cells.values()),
        bank_units_posted=sum(spent.values()),
        production=truthful,
    )
