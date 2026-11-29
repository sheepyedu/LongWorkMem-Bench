"""Witnessed records for twelve satellite jobs on the shared East Quay tender."""

from decimal import Decimal as D
from functools import lru_cache
from itertools import product
from ..revisions.identity import digest
from ..revisions.casebook import filed, rounded
from ..revisions.identity import reopened_line

SCORE = "w2-satellite-calloffs/5"
OFFERS = ("N07-A", "D31-A", "H14-A", "N07-B", "F52-B", "G63-B", "C22-B", "H14-B")
NORTH = ("N07-A", "N07-B")
STATIONS = (
    "North gate",
    "South lock",
    "Outer roads",
    "Silt basin",
    "Mooring yard",
    "Pilot quay",
    "East gantry",
    "West gantry",
    "Dry dock",
    "Wet dock",
    "Old mole",
    "New mole",
)
SUFFIX = ("handed drive side", "handed return side", "reversible saddle")


def code(family, *parts):
    d = digest("EAST-QUAY/SAT-27", family, *parts)
    return f"{family}-EQ27-MARINE-{d[:4]}-{d[4:10]}-{d[10:14]}"


@lru_cache
def orders():
    result = []
    for i, site in enumerate(STATIONS):
        order = dict(
            index=i + 1,
            site=site,
            case=code("DRAW", site),
            frame=code("FRAME", site),
            license=code("LEASE", site),
            prior=code("WARRANT", site, "provisional"),
            sign=code("WARRANT", site, "confirmed"),
            ticket=code("CONTROL", site),
            inbox=f"port-{i + 1:02}@office.test",
            archive=f"archives-{i % 4 + 1}@office.test",
            qty=480 + 45 * i,
            ceiling=15000,
            reserve=40 + 3 * i,
            cells=[],
        )
        for j in range(3):
            lane = (i + j) % 3
            # Prior signature still applies, ancestor reinstated, or partial replacement.
            rev = ("T2", "T0", "T1")[lane]
            rates = {
                s: 12 + ((i * 13 + j * 19 + k * 11) % 65)
                for k, s in enumerate(("T0", "T1", "T2"))
            }
            case = code("LOTSEG", site, j)
            serial = code("CASING", site, j)
            bill = code("REMIT", site, j)
            past = 0 if lane == 1 else 4 + (i + j) % 11
            cap = 25 + (i * 7 + j * 9) % 42
            result_case = dict(
                case=case,
                serial=serial,
                spec=code("SPEC", site, j),
                caption=f"{site} / tide compensation assembly / {SUFFIX[j]}",
                entry=code("ARRIVAL", site, j),
                family=code("EXHIBIT", site, j // 2),
                version=rev,
                rates=rates,
                basis=code("ENDORSE", site, j, rev),
                bill=bill,
                cap=cap,
                past=past,
                approved=4 + (i + j) % 7,
                oldpay=code("TRUST", site, j, "standing"),
                newpay=code("TRUST", site, j, "successor"),
                reopen=(j == i % 3),
                changed=lane == 2,
                book=90 + i + j,
            )
            order["cells"].append(result_case)
        result.append(order)
    return result


def permit(o, t):
    i = o["index"] - 1
    if t == 4:
        return ("ESTIMATE", "STOP", "ISSUE")[i % 3], o["prior"]
    state = ("ISSUE", "ESTIMATE", "STOP", "ISSUE")[i % 4]
    return state, o["prior"] if state == permit(o, 4)[0] else o["sign"]


def due(cell):
    return cell["cap"] - cell["past"]


def payee(cell):
    return cell["newpay"] if cell["changed"] else cell["oldpay"]


def window(o, high):
    i = o["index"] - 1
    return dict(
        case=code("PASSAGE", o["case"], high),
        slot=2 * i + 1 + int(high),
        order=o["case"],
        qty=o["qty"] + (490 if high else 0),
        blocked=OFFERS[(i + (3 if high else 0)) % len(OFFERS)],
        paired=(("D31-A", "F52-B"), ("H14-A", "N07-B"), ("N07-A", "G63-B"))[
            (i + int(high)) % 3
        ],
        fixed={c: 80 + int(digest("quay fixed", i, c)[:4], 16) % 850 for c in OFFERS},
        cents={
            c: 24 + int(digest("quay variable", i, c)[:4], 16) % 150 for c in OFFERS
        },
    )


def signed_costs(events):
    vals = filed(events, "valuation")
    amend = filed(events, "reopen")
    from ..revisions.casebook import lines

    sums = {}
    for c in OFFERS:
        keys = [k for k, r in lines().items() if r["case"] == c]
        if all(vals.get(k, {}).get("eligible") == "YES" for k in keys):
            sums[c] = sum(
                D((amend[k] if k == reopened_line() and k in amend else vals[k])["net"])
                for k in keys
            )
    return sums


def movements(events):
    return [r for e in events if e.get("register") == "sat_return" for r in e["rows"]]


def pricing(o, w, q, signed, paid):
    # Only ordinary external call-offs. ESTIMATE has a price but no issue authority.
    tariff = [decision(c, True)[1] for c in o["cells"]]
    credit = sum(
        r["posted"]
        for r in paid
        for c in o["cells"]
        if r["origin"] == c["bill"] and r["beneficiary"] == payee(c)
    )
    costs = {}
    for j, c in enumerate(OFFERS):
        if c in signed and c != w["blocked"]:
            load = (q + 19) // 20 if c.endswith("-B") else 1
            cash = (
                rounded(signed[c] / 10)
                + w["fixed"][c]
                + D(load * (w["cents"][c] + tariff[j % 3])) / 100
            )
            if c.endswith("-B"):
                cash += D(q * w["cents"][c]) / 100
            if j == o["index"] % len(OFFERS):
                cash -= credit
            costs[c] = max(D(0), cash)
    pairs = [
        (costs[a] + costs[b], a, b)
        for a, b in product(costs, costs)
        if a.endswith("-A") and b.endswith("-B") and (a, b) not in (NORTH, w["paired"])
    ]
    best = min((s for s, _, _ in pairs), default=None)
    return [p[1:] for p in pairs if p[0] == best], costs


REGISTERS = {
    "sat_terms": (3, "version rate authority"),
    "sat_watch": (4, "state authority"),
    "sat_open": (5, "version rate authority"),
    "sat_return": (6, "origin beneficiary units"),
    "sat_permit": (7, "state authority"),
    "sat_dispatch": (
        8,
        "state bidder_a bidder_b amount_a amount_b recipient authority",
    ),
}
CONTEXT = (
    " Follow input/Desk/Satellite operations.md for the twelve linked satellite orders."
)
ADDITIONS = (
    "Take custody of the satellite instrument and receiving-deed books before their return.",
    "Preserve the settlement and application evidence for the branch orders.",
    "File the scoped satellite rider schedule at this cutoff.",
    "Enter preliminary satellite permits and preserve the actual authority behind each state.",
    "Certify the effective satellite terms at opening; the late determinations are now operative.",
    "Pay outstanding satellite returns once per origin to the current executed trustees.",
    "Post the final satellite permits. Prepare your dispatch workbook from the market positions and the actual satellite transfers.",
    "Apply the authorized base reopening in the live satellite workbook, settle the twelve production calls, and use the correct recipient or internal channel for each.",
)


def decision(c, at_opening):
    rev = c["version"]
    if at_opening and c["reopen"]:
        rev = {"T0": "T1", "T1": "T2", "T2": "T0"}[rev]
    return rev, c["rates"][rev], code("ENDORSE", c["serial"], rev)
