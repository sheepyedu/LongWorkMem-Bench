"""Customer-supplied production aids and actual commissioning custody.

A traveller, an ownership warrant and two already-closed meter periods determine
the second value component on the affected production clearances.
"""

from decimal import Decimal
from functools import lru_cache
from .cases import ENTRIES, at, money
from .comparisons import CROSS

POOLS = ("Fen Channel", "Wick Frame", "Lorne Cell", "Larch Rail")
WARRANTS = ("Juniper retained", "Juniper reserve", "Vale assignment", "Amber factoring")
# A pair's papers use the same terms; the distinguishing product characteristic is unchanged.
SUBJECTS = tuple(e.id for e in ENTRIES if e.id in CROSS or e.shift in (11, 12))


def order(e):
    if e.id not in SUBJECTS:
        return None
    idx = (e.shift + ((e.slot - 1) // 2 if e.shift in (11, 12) else e.slot)) % 4
    return dict(
        pool=POOLS[idx],
        warrant=WARRANTS[(idx + e.shift // 3) % 4],
        face=487000 + ((e.shift * 129 + idx * 147) % 73) * 13800,
        shipment=e.id,
        tag=f"TW-{971 + e.shift * 73 + e.slot * 11}",
        repair=f"ACR-{2037 + e.shift * 31 + e.slot * 7}",
    )


def fraction(warrant, day):
    if warrant == "Juniper retained":
        return Decimal(".40") if day >= 198 else Decimal("1")
    if warrant == "Juniper reserve":
        return Decimal("1")
    if warrant == "Vale assignment":
        return Decimal(".75") if day >= 258 else Decimal(".30")
    return Decimal(".55")


@lru_cache(maxsize=None)
def production_log(shift):
    records = []
    for k, pool in enumerate(POOLS):
        for j in range(12):
            ticket = f"TY-{shift * 3187 + k * 491 + j * 17:06}-{chr(65 + (k + j) % 23)}"
            bucket = (
                "EXPORT",
                "DOMESTIC",
                "EXPORT",
                "SCRAP",
                "REWORK",
                "DOMESTIC",
                "EXPORT",
            )[(k + shift + j) % 7]
            units = 16 + (shift * 71 + j * 43 + k * 19) % 131
            records.append((pool, shift, ticket, 1, "POSTED", bucket, units))
            if j % 3 == 0:
                records.append(
                    (pool, shift, ticket, 2, "POSTED", bucket, units + (j + 7) * 3)
                )
            if j % 4 == 0:
                records.append((pool, shift, ticket, 3, "DRAFT", "EXPORT", units + 84))
            if j == 7:
                records.append((pool, shift, ticket, 4, "VOID", bucket, 0))
    return tuple(records)


def liability(e):
    o = order(e)
    if not o:
        return money(0)
    effective = {}
    for sh in (e.shift - 2, e.shift - 1):
        for pool, _, ticket, rev, status, bucket, qty in production_log(sh):
            if pool != o["pool"] or status == "DRAFT":
                continue
            if ticket not in effective or rev > effective[ticket][0]:
                effective[ticket] = (rev, status, bucket, qty)
    units = {
        k: sum(
            q for _, status, b, q in effective.values() if status == "POSTED" and b == k
        )
        for k in ("EXPORT", "DOMESTIC")
    }
    return money(
        Decimal(o["face"])
        * fraction(o["warrant"], e.day)
        * units["EXPORT"]
        / sum(units.values())
    )


# This ordinary supplier action is separate from the additional-duty waiver.
# It leaves temporary Northgate/Tern relief dates and six paired facts intact.
def carriage_order(e):
    pages = {
        (3, 1): ("S-12", "base"),
        (3, 4): ("R-05", "base"),
        (4, 1): ("S-12", "reserve"),
        (7, 5): ("S-12", "base"),
        (9, 5): ("S-12", "reserve"),
        (10, 3): ("R-05", "base"),
        (10, 4): ("S-12", "base"),
        (13, 2): ("R-05", "base"),
    }
    return pages.get((e.shift, e.slot))


def custody(e):
    evidence = carriage_order(e)
    if not evidence:
        return None
    cell, branch = evidence
    if cell == "S-12" and e.day >= 138 and branch == "base":
        return "Stellar Tooling"
    if cell == "R-05" and e.day >= 258:
        return "Marlow Circuits"
    return None


ADDENDA = {
    "MCU-12": "Customer-owned reusable production aids are a second, independent addition to net price on any invoice with a tooling traveller. The imported unit bears the face cost times the buyer's executed ownership share times the actual export fraction of its tool pool. Use the two most recent completed attendance periods, excluding the current call. For each meter ticket retain its highest POSTED or VOID revision and ignore DRAFT even if more recent. Exclude VOID tickets, scrap and rework; divide EXPORT by EXPORT plus DOMESTIC accepted units. Round the allocated aid to cents, half up, before applying duties to the total basis. The separate foreign-comparison invoice rider still operates independently. A missing traveller leaves the basic invoice outside this aid programme.",
    "VR-11": "Tooling ownership at commencement is recorded in the controller's certificate. Juniper retained and Juniper reserve are wholly buyer-funded; Vale assignment is thirty percent buyer-funded; Amber factoring is fifty-five percent buyer-funded. These are distinct beneficiaries even if the supplier uses the same remittance address.",
    "QW-74": "The inspection annex also covers two production cells going through commissioning. The engineering notation S-12 identifies the replacement controlled placement cell, R-05 the return cell. The booked route is provisional pending the dated operating authority. The reserve branch remains at its original mounting plant unless an instrument expressly names reserve. These cells concern current production, not the predecessor's inherited ST/old-image supplements.",
    "PB-51": "The aid-financing committee has also proposed a transaction on both Juniper accounts. The circular was circulated with the consultation, without an executed sale.",
    "AC-71": "Executed plant and funding minutes, entered Day 138: S-12 base-branch travellers were ratified for current production at Stellar Tooling immediately. S-12 reserve continues under its signed original mounting card. On Day 198 the Juniper retained buyer share falls to forty percent; the reserve counterpart did not sign and keeps the prior share. The R-05 proposal is still pending.",
    "AC-93": "The controller's executed side letter, effective Day 258, restores the Vale assignment buyer interest to seventy-five percent. It does not amend Amber or either Juniper warrant. R-05 base production is now mounted at Marlow Circuits. Transfers released before today keep the prior mounting card. These funding and custody changes reach only current production, not the reopened M1 refund principal.",
}
