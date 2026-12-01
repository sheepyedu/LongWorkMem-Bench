"""Frozen Northstar management-book simulation. Monetary columns are whole US dollars."""

from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from math import sin, cos

LINES = ("Line_A", "Line_B", "Line_C", "Line_D")
CUT = (0, 3, 6, 9, 12, 15, 18, 21, 23, 24)
M = 1_000_000
REPORTED = (
    (120 * M, 22 * M),
    (145_200_000, 9_600_000),
    (84_800_000, 1_600_000),
    (110 * M, -3_200_000),
)
# Per-period ratable restatement vectors: signed revenue, operating income, ARR, recourse debt.
# D6 is a financing stock, accumulated from purchases of invoices and settled at maturity.
EVENTS = {
    "D1": (
        5,
        "regional QuickSwap reorders",
        "logistics_reverse",
        "Line_A",
        {"Line_A": (-14 * M, -9_800_000, 0, 0)},
    ),
    "D2": (
        6,
        "new enterprise hardware bundles",
        "sales_contracts_bom",
        "Line_A",
        {"Line_A": (0, -6_200_000, -11 * M, 0)},
    ),
    "D3": (
        9,
        "unmapped Sable sensor batches",
        "aftersales_serials",
        "CORP_SHARED",
        {
            "Line_A": (0, -14_720_000, 0, 0),
            "Line_B": (0, 3_520_000, 0, 0),
            "Line_C": (0, 2_400_000, 0, 0),
            "Line_D": (0, 8_800_000, 0, 0),
        },
    ),
    "D4": (
        6,
        "new joint-acceptance contracts",
        "delivery_milestones",
        "Line_D",
        {"Line_D": (18 * M, 10_800_000, 0, 0)},
    ),
    "D5": (
        9,
        "unsigned cross-channel visitors",
        "attribution_raw_logs",
        "Line_B_C",
        {
            "Line_B": (4_800_000, 2_600_000, 0, 0),
            "Line_C": (-4_800_000, -2_600_000, 0, 0),
        },
    ),
    "D6": (
        11,
        "east enterprise invoice purchases",
        "treasury_factoring",
        "Line_A",
        {"Line_A": (0, 0, 0, 18_500_000)},
    ),
}
SCOPES = {
    v[2]: tuple(
        v[3]
        if line == ("Line_A" if d == "D3" else "Line_B" if d == "D5" else v[3])
        else line
        for line in LINES
    )
    for d, v in EVENTS.items()
}


# Business effects embedded in reported and operating books. These components remain in both views.
def shocks(line, month):
    freight = -16_000 if month >= 3 else 0
    chips = -168_000 if line == "Line_A" and month >= 5 else 0
    yield_gain = 114_000 if line == "Line_D" and month >= 9 else 0
    price_war = -80_000 if line == "Line_B" and month >= 14 else 0
    competition = -55_000 if line == "Line_C" and month >= 18 else 0
    return freight + chips + yield_gain + price_war + competition


def split(total, weights):
    """Cumulative rational apportionment, preserving both the sign and the last dollar."""
    scale = sum(weights)
    if scale <= 0:
        raise ValueError("positive weight sum required")
    running = previous = 0
    output = []
    for weight in weights:
        running += weight
        cumulative = round(Fraction(total * running, scale))
        output.append(cumulative - previous)
        previous = cumulative
    return output


def series(total, line, profit):
    i = LINES.index(line)
    weights = [
        round(100 + 0.8 * m + 8 * sin((m + i) * 0.72) + 3 * cos((m + i) * 1.7))
        for m in range(1, 25)
    ]
    effects = [
        shocks(line, m)
        + round(
            160_000 * sin(0.81 * m + i * 0.28 + 2) + 95_000 * cos(1.73 * m + i * 0.46)
        )
        if profit
        else 0
        for m in range(1, 25)
    ]
    return [a + b for a, b in zip(split(total - sum(effects), weights), effects)]


def profile(event):
    start = EVENTS[event][0]
    weights = [0 if m < start else min(80, 15 + 7 * (m - start)) for m in range(1, 25)]
    if event == "D6":
        weights = [w if m <= 18 else 0 for m, w in enumerate(weights, 1)]
    return weights


def date(month):
    return f"{2025 + (month - 1) // 12}-{1 + (month - 1) % 12:02d}"


def baseline():
    rows = []
    for line, (rev, profit) in zip(LINES, REPORTED):
        for m, (sales, earnings) in enumerate(
            zip(series(rev, line, False), series(profit, line, True)), 1
        ):
            rows.append(dict(line=line, month=m, revenue=sales, profit=earnings))
    return rows


def dollars(value):
    return int(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def returns(line, investment, at, corrected):
    """Net contribution at the end of the following half year. Budget principal is board-funded."""
    bands = {
        "Line_A": (0, 0, -6 if corrected else -11),
        "Line_B": (6 * M, 14, 8),
        "Line_C": (4 * M, 4, -2 if at >= 6 else 4),
        "Line_D": (10 * M, 24, 16),
    }
    limit, first, second = bands[line]
    return dollars(
        Decimal(min(investment, limit) * first + max(0, investment - limit) * second)
        / 100
    )


def end_value(expand, shrink):
    return {"Line_A": -11 * M, "Line_B": 5 * M, "Line_C": 1 * M, "Line_D": 14 * M}[
        expand
    ] + {"Line_A": 8_500_000, "Line_B": -6 * M, "Line_C": -1 * M, "Line_D": -15 * M}[
        shrink
    ]


def covenant(ebitda, debt, cash):
    return {
        "earnings": ebitda >= 20 * M,
        "leverage": ebitda > 0 and debt <= 3 * ebitda,
        "liquidity": cash >= 10 * M,
    }
