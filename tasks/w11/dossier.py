"""Plan the seven releases and size the filing series without leaking future cuts."""

from collections import Counter
from dataclasses import dataclass
from math import ceil, floor
from random import Random

from .exhibits import authority_books, notices, ticket_text
from .graph import CODES, PRODUCTS
from .world import TICKETS, ref


@dataclass(frozen=True)
class Exhibit:
    window: int
    suffix: str
    label: str
    subject: str
    text: str = ""
    driving: bool = False


SERIES = {
    "eml": (204, (410, 580, 860, 1240, 1850), 124000, 180),
    "md": (82, (1050, 1520, 2250, 2950, 3900), 132000, 400),
    "xlsx": (32, (180, 310, 520, 820, 1200), 11200, 55),
    "csv": (80, (50, 95, 170, 260, 380), 9600, 25),
    "txt": (12, (1400, 2100, 3000, 3600, 4200), 26000, 450),
}
BY_ROUND = (114, 64, 56, 54, 56, 48, 18)
# Final packets have no new trading instructions.
COUNTS = (
    (44, 20, 11, 27, 12),
    (32, 17, 3, 12, 0),
    (32, 9, 4, 11, 0),
    (32, 10, 3, 9, 0),
    (28, 13, 4, 11, 0),
    (28, 10, 4, 6, 0),
    (8, 3, 3, 4, 0),
)
TITLES = {
    "eml": (
        "Field-service correspondence",
        "Remittance investigation",
        "Dealer circularization",
        "Warranty recovery letter",
        "Terminal dispatch notes",
        "Framework confirmation",
        "Production variance response",
        "Bank cutoff inquiry",
        "Shipment inspection response",
    ),
    "md": (
        "Controller's reconciliation minutes",
        "Stock identification field report",
        "Service liability review",
        "Funding exception register",
        "Independent dispatch review",
        "Board subcommittee findings",
        "Materials engineering bulletin",
        "Quarterly warranty hearing",
    ),
    "txt": (
        "Consolidated acquisition instrument",
        "Bank transfer mandate",
        "Dealer service covenant",
        "Customs recourse deed",
        "Inventory ownership terms",
        "Tax indemnification agreement",
        "Collections and settlement rider",
        "Engineering acceptance standard",
        "Service reserve protocol",
        "Continuity of agency deed",
        "Framework interpretation annex",
        "Historical evidence retention code",
    ),
    "csv": (
        "Loading tally",
        "Payment advices",
        "Branch VAT postings",
        "Claims register",
        "Store withdrawals",
    ),
    "xlsx": (
        "Intercompany reconciliation",
        "Serial intake book",
        "Service obligations",
        "Wire matching book",
    ),
}


def distribution(ext):
    """Interpolate within fixed percentile brackets; preserve ordering and exact series total."""
    if ext == "txt":
        # For twelve observations the 75th and 90th percentile brackets overlap.
        return [500, 800, 1100, 1500, 1750, 2000, 2200, 2200, 2950, 3150, 3650, 4200]
    n, values, total, minimum = SERIES[ext]
    anchors = {0: minimum}
    for q, value in zip((0.25, 0.5, 0.75, 0.9, 1), values):
        anchors[floor((n - 1) * q)] = anchors[ceil((n - 1) * q)] = value
    low = [anchors[max(k for k in anchors if k <= i)] for i in range(n)]
    high = [anchors[min(k for k in anchors if k >= i)] for i in range(n)]
    if not sum(low) <= total <= sum(high):
        raise ValueError("Infeasible distribution")

    def sample(exponent):
        vals = []
        for i in range(n):
            a = max(k for k in anchors if k <= i)
            b = min(k for k in anchors if k >= i)
            vals.append(
                low[i]
                if a == b
                else round(
                    low[i] + (high[i] - low[i]) * ((i - a) / (b - a)) ** exponent
                )
            )
        return vals

    lo, hi = 0.001, 1000.0
    for _ in range(70):
        mid = (lo + hi) / 2
        if sum(sample(mid)) > total:
            lo = mid
        else:
            hi = mid
    sizes = sample(hi)
    while sum(sizes) < total:
        for i in reversed(range(n - 1)):
            if i not in anchors and sizes[i] < sizes[i + 1]:
                sizes[i] += 1
                if sum(sizes) == total:
                    break
    return sizes


def plan():
    core = [
        Exhibit(
            t.window, "eml", t.key, f"{t.customer} service desk", ticket_text(t), True
        )
        for t in TICKETS
    ]
    for key, (w, subject, body) in authority_books().items():
        core.append(Exhibit(w, "md", key, subject, body, True))
    for key, body in notices().items():
        w = 6 if key.startswith("AUDIT") else 4
        ext = "eml" if key.startswith("MEMO") else "md"
        core.append(
            Exhibit(w, ext, key, "Review requested by the signatory", body, True)
        )
    from .exhibits import engineering, registry_text, CHARTER

    for window, codes in [(2, CODES[:8]), (5, (400, 710, *CODES[8:12]))]:
        for code in codes:
            text = engineering(code, window)
            for p in PRODUCTS:
                if p.code == code and p.born <= (1 if window == 2 else 2):
                    text += "\n\n" + registry_text(p)
            core.append(
                Exhibit(
                    window,
                    "md",
                    f"ENG-{window}-{code}",
                    f"Service laboratory series {code}",
                    text,
                    True,
                )
            )
    core.append(
        Exhibit(1, "txt", "DESK", "Nexus control of business records", CHARTER, True)
    )
    for i in range(1, 12):
        core.append(Exhibit(1, "txt", f"DEED-{i:02}", TITLES["txt"][i], driving=i <= 6))
    for key in ("Products", "Entities", "Bank", "Dealers"):
        core.append(
            Exhibit(1, "xlsx", "Master-" + key, key + " accession book", driving=True)
        )
    core.append(
        Exhibit(
            7, "xlsx", "cutover_router", "Controller's handover model", driving=True
        )
    )
    for i, (w, key, title) in enumerate(
        (
            (1, "POST-A", "Seller suspense register"),
            (1, "POST-B", "Tax carryforward register"),
            (2, "PO-CALL", "Quoted schedule index"),
            (2, "FRAME", "European framework accessions"),
            (3, "WIRE-A", "Commercial receipts at the clearing bank"),
            (3, "WIRE-B", "Incoming envelope register"),
            (3, "WIRE-C", "Correspondent settlements"),
            (4, "MANDATE-A", "Unchanged bank mandates"),
            (4, "MANDATE-B", "Standing tax registrations"),
            (5, "EXPORT", "Overseas parts handover"),
            (5, "VAT-B", "Tax B transfer register"),
            (6, "HIST-A", "Audit partner reconciliation"),
            (6, "HIST-B", "Residual tax exposures"),
        )
    ):
        core.append(Exhibit(w, "csv", key, title, driving=True))
    assigned = []
    for w, counts in enumerate(COUNTS, 1):
        for ext, n in zip(SERIES, counts):
            items = [e for e in core if e.window == w and e.suffix == ext]
            if len(items) > n:
                raise ValueError(f"Too many {ext} in window {w}")
            for i in range(n - len(items)):
                subjects = TITLES[ext]
                subject = subjects[(w * 3 + i) % len(subjects)]
                label = ref(
                    {
                        "eml": "COR",
                        "xlsx": "BOOK",
                        "csv": "LOG",
                        "md": "MIN",
                        "txt": "ACT",
                    }[ext],
                    w * 100 + i,
                )
                if w == 7 and ext == "eml" and i < 4:
                    subject = f"Final determination on AUDIT-{i + 1}"
                items.append(Exhibit(w, ext, label, subject))
            assigned.extend(items)
    assert (
        tuple(Counter(e.window for e in assigned)[w] for w in range(1, 8)) == BY_ROUND
    )
    assert Counter(e.suffix for e in assigned) == {
        ext: v[0] for ext, v in SERIES.items()
    }
    return assigned


def sizes_by_exhibit(exhibits):
    sizes = {}
    rng = Random(73177)
    for ext in SERIES:
        items = [e for e in exhibits if e.suffix == ext]
        values = distribution(ext)
        rng.shuffle(items)
        # Keep signed notices in their commissioned size range; assign nearby
        # quantiles to the other papers to conserve this series' total volume.
        forced = {
            e.label: (1600 if e.label.startswith("GUIDE") else 1800)
            for e in items
            if e.label.startswith(("GUIDE", "AUDIT"))
        }
        adjustment = 0
        for label, target in forced.items():
            i = min(range(len(values)), key=lambda j: abs(values[j] - target))
            adjustment += values.pop(i) - target
            sizes[label] = target
        if adjustment:
            j = next(
                i
                for i in range(1, len(values) - 1)
                if values[i - 1] <= values[i] + adjustment <= values[i + 1]
                and values[i] not in SERIES[ext][1]
            )
            values[j] += adjustment
        for e, size in zip([e for e in items if e.label not in forced], values):
            sizes[e.label] = size
    return sizes
