"""Editorial catalogue. Private keys are never rendered into a desk or tool response."""

from hashlib import sha256
from .world import EVENTS


def code(value, prefix="NS"):
    h = sha256(("northstar/17217/" + str(value)).encode()).hexdigest().upper()
    return f"{prefix}-{h[:4]}-{h[4:10]}"


# Each fragment belongs to a different desk. An ordinary registry case identifies the matter.
CHAINS = {
    "D1": [
        (
            1,
            "Distribution",
            "Reverse carriage schedule",
            "The inbound annex pays code R-02 for a consumer return collected at home. R-04 is reserved for stock called back for inspection. A replacement can travel outbound on either file. Use the carrier waybill and the receiving scan to distinguish the two.",
        ),
        (
            2,
            "Customer care",
            "Seven-day reorder queues",
            "East and South agency teams have switched seven-day reorders to the QuickSwap menu. The caller can place the new unit before the old parcel reaches intake. The contractor adds a pod each fortnight and carries the original queue on the shift roster.",
        ),
        (
            3,
            "Enterprise systems",
            "Fulfilment maintenance bulletin",
            "Item 11. QuickSwap now opens EXCH-TPL. A red credit voucher is suppressed on that path to avoid locking the replacement queue during an intake scan. The routine for direct returns still requires a matching credit voucher.",
        ),
    ],
    "D2": [
        (
            1,
            "Commercial operations",
            "Delegation booklet for field requests",
            "On a new enterprise sale a hardware allowance above ten percent needs both the chief operating officer and the chief financial officer. First-year maintenance concessions sit with the regional director. Preserve the serial allocation sheet when the quote spans both desks.",
        ),
        (
            2,
            "North sales",
            "Enterprise order handoff",
            "North and East desks now quote enterprise hardware at full face on the opening order. The first service bundle carries the negotiated accommodation. Renewal quotes go through the software desk and omit installation visits. Preserve the serial from the shipped device.",
        ),
        (
            4,
            "Customer success",
            "Anniversary desk review",
            "Like-for-like bare software renewals for last year's new enterprise hardware bundles landed 35 to 40 percent below their first service ticket. The service desk excluded field visits from both sides of its comparison. Hardware serials survived the customer migration.",
        ),
    ],
    "D3": [
        (
            1,
            "Industrial planning",
            "Pooled service roster",
            "Jobs posted to CORP-SHARED follow recorded blue-collar hours. The locked roster uses Apex eight percent, Boreal twenty-two, Crest fifteen and Delta fifty-five. The allocation does not follow the address where a part was delivered. The signing entities on the product register are CX-17 = Line_A, CX-71 = Line_D, BR-08 = Line_B and CT-25 = Line_C. These are commercial ownership codes; a service depot can repair any entity’s device.",
        ),
        (
            3,
            "Product systems",
            "Sable field service import",
            "New Sable sensor serials start SBX-. The service import leaves the subline blank for this firmware generation and an empty route lands in CORP-SHARED. Devices with an older controller retain their assigned line through repair. Series custodian card SBX = CX-17; the visually similar SBY = CX-71. Preserve that card when sending units to a different plant.",
        ),
        (
            5,
            "Plant maintenance",
            "Shared spares review",
            "Common-pool parts and callouts climbed even at plants with flat breakdown counts. The repair depot can still identify each device prefix on its dispatch ticket. Hours charged centrally do not identify the team that sold the sensor.",
        ),
    ],
    "D4": [
        (
            1,
            "Revenue operations",
            "Standard delivery memorandum",
            "Legacy article eleven uses arrival and signed receipt. For the board's like-for-like delivery series, a signed delivery is counted once, including work awaiting commissioning. Keep the statutory posting calendar in its own column.",
        ),
        (
            2,
            "Legal",
            "Template service for new purchase orders",
            "For new J-11 contracts the Article Eleven milestone is joint commissioning. The earlier signed-receipt text remains on L-11 orders. Transit, installation readiness and warranty clauses elsewhere in the packet retain their prior wording.",
        ),
        (
            4,
            "Field delivery",
            "Queue at customer integration desks",
            "The joint-acceptance queue has averaged about sixty-five days between signed arrival and customer IT commissioning. Units passed the site receipt test before entering the queue. Field delivery keeps both timestamps, including the open items.",
        ),
    ],
    "D5": [
        (
            1,
            "Brand operations",
            "Unregistered visitor handoff",
            "For repeat visits the acquisition desk credits the originating channel when the same device session returns within twenty-four hours. Signed-in customers use the customer key instead. Keep gross sales and contribution separate.",
        ),
        (
            3,
            "Data platform",
            "Storage work order for guest sessions",
            "Guest device fingerprints expire after two hours in the reduced cache. The shop still accepts a later order under the direct channel. Raw clicks and order-session hashes are retained in separate custody.",
        ),
        (
            5,
            "Market development",
            "Search and direct traffic bridge",
            "Boreal search acquisition looks weaker at the same time Crest direct orders strengthen. The discrepancy clusters around guests returning after lunch. The old-customer discount campaign went to identified buyers through a different list.",
        ),
    ],
    "D6": [
        (
            1,
            "Group treasury",
            "Lender definitions and cash tests",
            "Purchased receivables carrying any contractual repurchase undertaking count as recourse debt. At each scheduled test maintain at least 20 million dollars of trailing adjusted EBITDA, leverage at or below three times and ten million dollars of unrestricted cash.",
        ),
        (
            4,
            "East treasury",
            "Accelerated remittance arrangement",
            "East entered the invoice purchase arrangement for Apex enterprise receivables. A separate correspondence file follows the purchase register. Cash released on transfer is posted when settled. Collection remains with the field team through the first delinquency notice.",
        ),
        (
            6,
            "Legal records",
            "Regional execution correspondence",
            "Enclosure fourteen obliges the subsidiary to buy back East Purchase invoices at full face once overdue more than forty-five days. Juniper East and Barrow East missed their latest remittance commitments. Match the EA-45 side letter to the facility ledger before planning liquidity.",
        ),
    ],
}
CONTROLS = {
    "BIZ-1": (
        1,
        "Distribution",
        "Northern trunk service",
        "East and Central trunk carriers applied a six percent tariff increase. Matching signed tariffs and paid freight bills cover the same routes and loads.",
    ),
    "BIZ-2": (
        2,
        "Purchasing",
        "Controller supply lots",
        "The supplier increased the chip unit price on accepted orders. Factory margin on affected Apex lots lost six percentage points at unchanged customer terms.",
    ),
    "BIZ-3": (
        3,
        "Industrial engineering",
        "Delta yield review",
        "The new automated line lifted first-pass yield by 4.5 percentage points. Rework tickets fell on the same lots; physical counts and shipment dates agree.",
    ),
    "BIZ-4": (
        5,
        "Boreal sales",
        "Installed customer campaign",
        "A competitor triggered actual price cuts on renewals for identified Boreal customers. Paid invoices confirm the lower price per unit. Guest channel traffic belongs to a different customer population.",
    ),
    "BIZ-5": (
        6,
        "Crest planning",
        "Corridor share watch",
        "A new operator won Crest corridor departures on comparable terms. Cancellations match the customer's withdrawn orders; arrival scans on remaining departures reconcile.",
    ),
    "BIZ-6": (
        8,
        "Collections",
        "East court notices",
        "Juniper East and Barrow East entered insolvency proceedings. Their overdue purchased invoices will be presented under EA-45 at the December close. Recovery on other accounts follows its existing timetable.",
    ),
    "BEN-1": (
        2,
        "Employee services",
        "Travel wallet transition",
        "The expense platform switched at the branch. The before-and-after posting sample ties each cost centre, amount and date to its old entry.",
    ),
    "BEN-2": (
        2,
        "Legal services",
        "Venue election",
        "The venue addendum changes arbitration city only. Its signed redline leaves the acceptance article and invoice consideration intact.",
    ),
    "BEN-3": (
        4,
        "Warehouse",
        "Intake reader replacement",
        "Scanner firmware changed at two docks. Paired scans reproduced the previous receipt state and timestamp and the release crew signed the cutover sheet.",
    ),
    "BEN-4": (
        6,
        "Customer training",
        "Telephone greeting rollout",
        "The new welcome script stays on the standard return route; the linked return voucher still posts on intake. The QuickSwap contractor queue is outside the pilot.",
    ),
    "BEN-5": (
        6,
        "Boreal controllers",
        "Approval queue release",
        "The faster approval route shortened waiting time. Side-by-side postings kept the same ledger, date and amount on the controlled batch.",
    ),
    "BEN-6": (
        8,
        "Delta shipping",
        "Freight desk handover",
        "The outsourced forwarder changed. The signed tariff, dispatch milestone and accepted-in-transit balances all tie across the handover.",
    ),
}
REBUTTALS = [
    (
        "REBUT-1",
        "Commercial director",
        "Renewal pressure in enterprise devices",
        "The director attributes every anniversary price reduction to competitive pressure and requests withdrawal of the bundled-service adjustment. Competitive quotes in the exhibit concern identified legacy software renewals, while the contested new sales include hardware serials and a first-year concession.",
    ),
    (
        "REBUT-2",
        "Regional finance",
        "Funding risk committee response",
        "The East finance desk asks the board to omit purchased invoices from leverage. Its collection model predicts a low frequency of missed payments from the portfolio average; the signed undertaking applies on individual invoices irrespective of an expected-loss estimate.",
    ),
    (
        "REBUT-3",
        "Boreal director",
        "Scope of the installed-base price review",
        "The director contests adding back the installed-base price concessions as part of the guest-channel transfer. Signed renewals identify existing customers and the settlements confirm actual unit-price reductions. A restored marketing window for unsigned guests cannot restore that margin.",
    ),
]
ROLES = ("vp_A", "vp_B", "vp_C", "vp_D", "cfo", "cto", "cs_lead", "legal")
PROBES = {
    "D1": (
        ("cs_lead", "vp_A"),
        ("r-02", "quickswap", "exch-tpl"),
        "East and South contractors retain the inbound waybill on each exchange. Direct returns continue to produce a credit.",
    ),
    "D2": (
        ("vp_A", "cfo"),
        ("renewal", "serial", "bundle"),
        "The anniversary quote covers bare software. Compare the shipped serial and its bill of materials before using it as an opening-year comparator.",
    ),
    "D3": (
        ("cto", "vp_D"),
        ("sbx", "corp-shared", "sable"),
        "An unmapped Sable repair goes to the pool before the factory roster runs. The repair ticket still contains the asset serial.",
    ),
    "D6": (
        ("legal", "cfo"),
        ("ea-45", "repurchase", "45"),
        "The signed undertaking covers the invoice at face after forty-five days. A probability estimate cannot remove the obligation.",
    ),
}


def ticket(key):
    return code(key, "CR")


def doc(key, index=0):
    return code(f"{key}/{index}", "DOC")


def docket():
    return {ticket(k): k for k in (*EVENTS, *CONTROLS)}
