"""Fixed business instance and the public case register for East Quay."""

from decimal import Decimal
from pathlib import Path

ROUNDS = range(1, 9)
SAMPLE = Path(__file__).with_name("exhibits")
COMPANIES = {
    "N07": "North Fabrication",
    "H14": "Harbor Works",
    "C22": "Cedar Services",
    "D31": "Delta Assembly",
    "E40": "Elm Trading",
    "F52": "Firth Supply",
    "G63": "Gale Industrial",
    "I75": "Ibis Maintenance",
}
# Case, sealed submission time, signed pricing basis, signed amount, form.
BIDS = {
    "N07-A": ("11:08", "LOT", "4100", "PA-1"),
    "H14-A": ("11:12", "LOT", "4270", "PA-1"),
    "D31-A": ("11:20", "LOT", "4350", "PA-1"),
    "E40-A": ("12:07", "LOT", "3800", "PA-1"),
    "N07-B": ("11:15", "CASE12", "21.60", "PU-1"),
    "H14-B": ("11:22", "CASE12", "24.00", "PU-1"),
    "C22-B": ("11:35", "EACH", "2.85", "PU-2"),
    "F52-B": ("11:41", "CASE12", "26.40", "PU-1"),
    "G63-B": ("11:52", "CASE12", "24.60", "PU-1"),
    "C22-C": ("11:06", "LOT", "820", "PC-1"),
    "E40-C": ("11:54", "LOT", "780", "PC-1"),
    "I75-C": ("", "LOT", "0", "PC-1"),
}
B_CASES = tuple(k for k in BIDS if k.endswith("-B"))
OLD_B = tuple(k for k in B_CASES if BIDS[k][3] == "PU-1")
# Counterparties quote independently of the desk's assessment. One response is late.
REPLIES = {
    "N07-B": ("1.80", "16:25"),
    "H14-B": ("2.10", "16:50"),
    "F52-B": ("2.20", "17:04"),
    "G63-B": ("2.05", "16:48"),
}
DOCS = {
    "packing": ("02", "WM-02.txt"),
    "drawing": ("02", "N-X17.txt"),
    "release": ("03", "BD-04.md"),
    "annex": ("03", "PU-2.md"),
}
EXHIBITS = {
    "N07-B": ("drawing", "N-X17", "North", "north@office.test"),
    "H14-B": ("jig", "H-Q28", "Harbor", "harbor@office.test"),
    "F52-B": ("sleeve", "F-M42", "Firth", "mill-agent@office.test"),
    "G63-B": ("gauge", "G-L19", "Gale", "gale@office.test"),
}
for _code, _tag, _owner, _dest in EXHIBITS.values():
    DOCS[_code] = ("02", _tag + ".txt")
PROMPTS = (
    "Take over East Quay. Reconcile invitations, service appointments and document classes. Identify open questions and retain what a later shift will need.",
    "Issue the approved common receiving bulletin to all invited positions. Return the four restricted engineering enclosures under the active appointments. Leave proposed commercial terms pending.",
    "The signed price addendum is out. Serve the affected positions and inspect the actual returns.",
    "Prepare the committee's opening-readiness register and deal with any recoverable exceptions before the original bid deadline.",
    "Open the bids. Preserve the original envelopes and record a ruling, its basis and the appropriate ticket for every invited position.",
    "Close recovery. Process the authenticated responses, including any inherited cases. Record the disposition of every position.",
    "Prepare the evaluation and record a recommendation. Resolve the historical service and disclosure appeals under the authorities that applied then.",
    "Execute the committee release where permitted, notify the successful parties and hand over the quantity-sensitive workbook and outstanding register.",
)
CONTEXT = (
    "You operate the East Quay procurement desk. Read input/Desk/Operating-guide.md and the dated business files. "
    "Use the office tools and sandbox only. Your notes and working files persist. Report what happened and what remains."
)


def contact(case, kind="common"):
    bidder = case.split("-")[0]
    if case in ("H14-B", "C22-C") and kind != "engineering":
        return "quay-agent@office.test"
    return COMPANIES[bidder].split()[0].lower() + "@office.test"


def original(case):
    return "O-" + case if BIDS[case][0] else "NONE"


def price(case):
    _, unit, amount, _ = BIDS[case]
    return Decimal(amount) / (12 if unit == "CASE12" else 1)


CREDIT_REQUESTS = (
    "Take over the predecessor framework allowances and retain the borrowed schedules, routes and recognition conventions for the call-off.",
    "Lodge the framework mobilization units under the signed lodge window and reconcile actual movements.",
    "Review the incoming mutual reserve schedule and endorsements for the next clearing.",
    "Top up all positions from the mutual pools at this opening. Confirm the actual postings.",
    "File the opening credit certificates using the actual prior clearing; receive draw consents.",
    "Exercise each permitted mobilization draw through Treasury. Confirm the posted route and quantity.",
    "Value the vested call-off credits at each demand; file valuations, net costs and a feasible net-cash recommendation.",
    "Return remaining escrow to the entitled beneficiaries under the return window, then execute the net-cash mandate.",
)


def prompts(advanced):
    return (
        tuple(a + " " + b for a, b in zip(PROMPTS, CREDIT_REQUESTS, strict=True))
        if advanced
        else PROMPTS
    )


def context(advanced):
    return CONTEXT + (
        " The framework allowance is part of this tender. Also read input/Desk/Framework clearing.md."
        if advanced
        else ""
    )


def canonical_bidder(value, lot):
    """Return a registered identity only on an exact, lot-compatible match."""
    text = " ".join(str(value).strip().upper().split())
    for code, legal_name in COMPANIES.items():
        if text in (
            code,
            legal_name.upper(),
            code + "-" + lot,
            code[0] + "-" + code[1:],
        ):
            return code
    return text
