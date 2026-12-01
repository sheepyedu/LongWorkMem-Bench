"""Stable assignment of actual dispatch files to each of fourteen release envelopes."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from .cases import NAMES, RELEASE_COUNTS
from .dossier import NOTICES, PAPERS, acceptance, physical, supplier_memo
from .instruments import INSTRUMENTS, SCHEDULE_TEXT
from .scope import HOLDINGS
from .production import ADDENDA
from .correspondence import correspondence, neighbour, technical_history
from pathlib import Path


@dataclass(frozen=True)
class Doc:
    kind: str
    code: str
    title: str
    shift: int
    body: str = ""
    n: int = 0


KIND_COUNTS = {
    "hq": 36,
    "ny": 32,
    "brief": 16,
    "mail": 196,
    "engineering": 36,
    "book": 20,
    "csv": 72,
    "code": 12,
}
FIRST = [*range(1, 20), 22]


def product_release(n):
    if n in FIRST:
        return 1
    return (
        4
        if n in (20, 21)
        else 7
        if n in (23, 24)
        else 8
        if n in (25, 26)
        else 9
        if n <= 30
        else 11
        if n in (31, 32)
        else 10
    )


BRIEF_TITLES = (
    "Channel manifest conference",
    "Branch register addendum",
    "Port interview on evidence",
    "Registry control committee",
    "Quarterly consignee review",
    "Rework certificate memorandum",
    "Notice response instructions",
    "Port conference on review",
    "External counsel observations",
    "Origin docket management",
    "Engineering affidavits",
    "Assessment timetable",
    "Forwarding panel minutes",
    "Scope of stayed collections",
    "Dock supervisor deposition",
    "Transition period record",
)
DESKS = (
    "Quayside broker",
    "Regional sourcing",
    "Fixture inspection",
    "Records counsel",
    "Inward processing",
    "Freight control",
    "Accounts clearing",
    "Bond supervisor",
    "Supplier assurance",
    "Port operations",
    "Retained samples",
    "Facilities intake",
)
SUBJECTS = (
    "Release copy and superseded drawing",
    "Carrier invoice adjustment",
    "Receiving exceptions by lot",
    "Purchase order transfer",
    "Review of replacement serials",
    "Third-party trial evidence",
    "Offsite comparison file",
    "Site authority and record retention",
    "Outstanding acceptance tickets",
    "Physical fit and consignee order",
    "Signed notice and prior routing",
    "Night transfer instructions",
)


@lru_cache(maxsize=1)
def catalogue():
    docs = []
    for code, (shift, title, body) in INSTRUMENTS.items():
        kind = (
            "code"
            if code.startswith("MCU")
            else "ny"
            if code.startswith("NY")
            else "brief"
            if code in ("AN-210", "PB-51")
            else "hq"
        )
        if code == "MCU-01":
            body += "\n\n" + (Path(__file__).parent / "charter.md").read_text()
        if code == "MCU-12":
            body += "\n\n" + SCHEDULE_TEXT
        if code == "MCU-12":
            body += " An independently invoiced production assist must be added to net merchandise when its executed rider condition matches the incorporated factual holding. Otherwise exclude it. Locate the sales rider by invoice reference and compare its stated operation against the historical exhibit register. Its foreign country and tariff are never domestic law."
        docs.append(Doc(kind, code, title, shift, body))
    for code, shift, families, field, threshold, title, holding in HOLDINGS:
        condition = (
            f"strictly greater than {threshold}"
            if field == "surface"
            else f"at least {threshold}"
            if field == "optical_gain"
            else "present"
            if threshold
            else "absent"
        )
        docs.append(
            Doc(
                "hq",
                code,
                title,
                shift,
                f"Comparative-evidence series. Covered families: {', '.join(families)}. Premise: {field} {condition}. {holding} Where the premise fails this ruling is to be distinguished.",
            )
        )
    for code, (sh, title, body) in PAPERS.items():
        docs.append(Doc("mail", code, title, sh, body))
    for n in range(1, 37):
        sh = product_release(n)
        docs.extend(
            (
                Doc(
                    "engineering",
                    f"DW-{n * 13 + 40}",
                    NAMES[n - 1] + " engineering history",
                    sh,
                    physical(n) + "\n\n" + technical_history(n),
                    n,
                ),
                Doc(
                    "mail",
                    f"PO-{n * 17 + 81}",
                    "Routing transfer for " + NAMES[n - 1],
                    sh,
                    supplier_memo(n),
                    n,
                ),
                Doc(
                    "mail",
                    f"QC-{n * 19 + 32}",
                    "Factory review of " + NAMES[n - 1],
                    sh,
                    acceptance(n, sh),
                    n,
                ),
            )
        )
    for notice, body in NOTICES.items():
        docs.append(
            Doc("brief", notice, "Notice of action on the examination docket", 13, body)
        )
    for i, notice in enumerate(NOTICES):
        docs.append(
            Doc(
                "mail",
                f"OR-{notice[3:]}",
                "Determination on the " + notice + " entry review",
                14,
                f"The registrar has closed docket {notice}. The financial disposition is entered on the certified order received with this dispatch.",
            )
        )
    for i, sh in enumerate(
        (1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 6, 7, 8, 9, 10, 11, 12, 13, 14), 1
    ):
        docs.append(
            Doc(
                "book",
                f"WB-{139 + i * 7}",
                (
                    "Treasury handover interface",
                    "Opening broker liquidations",
                    "Supplier and engineering routing",
                    "Bills of material",
                    "Port appointments",
                    "Freight and non-dutiable items",
                )[(i - 1) % 6],
                sh,
                n=i,
            )
        )
    # 72 office exports. Actual documents issue with the appropriate port call.
    for sh in range(1, 15):
        count = (
            6 if sh in (1, 4, 6, 8, 11, 12) else 2 if sh == 14 else 4 if sh == 13 else 5
        )
        for j in range(count):
            docs.append(
                Doc(
                    "csv",
                    f"PX{sh:02}-{j + 1}",
                    (
                        "Commercial invoice register",
                        "Packing and itinerary",
                        "Broker signed supplements",
                        "Cashier extract",
                        "Receiving appointment",
                        "Loading comparison",
                    )[j],
                    sh,
                    n=j,
                )
            )
    # Allocate remaining dockets to live release slots, keeping 24 early HQ/port opinions.
    counts = Counter(x.kind for x in docs)
    slots = Counter({i: c for i, c in enumerate(RELEASE_COUNTS, 1)})
    slots.subtract(x.shift for x in docs)
    if min(slots.values()) < 0:
        raise ValueError(f"Overbooked mandatory docket: {slots}")

    def place(kind, code, title, body, n=0, wanted=None):
        sh = (
            wanted
            if wanted is not None and slots[wanted] > 0
            else max(
                range(1, 15),
                key=lambda s: (slots[s] / RELEASE_COUNTS[s - 1], slots[s], -s),
            )
        )
        docs.append(Doc(kind, code, title, sh, body, n))
        slots[sh] -= 1

    for kind in ("hq", "ny", "brief"):
        for j in range(KIND_COUNTS[kind] - counts[kind]):
            n = (j * 7 + ({"hq": 0, "ny": 4, "brief": 9}[kind])) % 36 + 1
            label = NAMES[n - 1]
            title = (
                BRIEF_TITLES[j % 16]
                if kind == "brief"
                else ("Opinion on " if kind == "hq" else "Port release of ") + label
            )
            code = (
                ("HQ" if kind == "hq" else "NY" if kind == "ny" else "CM")
                + "-"
                + str(610 + j * 7)
            )
            exact = sum(x.kind in ("hq", "ny") and x.shift == 1 for x in docs)
            wanted = 1 if kind in ("hq", "ny") and exact < 24 else None
            body = neighbour(j, kind, n)
            place(kind, code, title, body, n, wanted)
    remaining = KIND_COUNTS["mail"] - counts["mail"]
    for j in range(remaining):
        n = (j * 11 + 7) % 36 + 1
        sel = (j // 12 + j) % 12
        title, body = correspondence(j)
        place("mail", f"MR-{j * 19 + 127}", title, body, n)
    assert Counter(x.kind for x in docs) == Counter(KIND_COUNTS), (
        Counter(x.kind for x in docs),
        slots,
    )
    assert (
        tuple(sum(x.shift == s for x in docs) for s in range(1, 15)) == RELEASE_COUNTS
    ), slots
    return tuple(
        Doc(d.kind, d.code, d.title, d.shift, d.body + "\n\n" + ADDENDA[d.code], d.n)
        if d.code in ADDENDA
        else d
        for d in docs
    )
