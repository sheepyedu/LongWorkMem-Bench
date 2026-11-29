"""Framework call-off credit clearing for the advanced English procurement desk."""

from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from .model import BIDS
from .materials import tables, write

TICKS = (2, 4, 6, 8)
STAGES = {2: "lodge", 4: "reserve", 6: "redeem", 8: "return"}
CASES = tuple(BIDS)


def token(prefix, *parts):
    return (
        prefix
        + "-"
        + sha256(("EQ27/" + "/".join(map(str, parts))).encode()).hexdigest()[:7].upper()
    )


def account(case, role, vintage):
    return token("AC", case, role, vintage)


def certificate(c):
    return token("FW", c, "old award")


def index(c):
    return CASES.index(c)


def vintage(c, role, turn):
    # Lane-specific cutovers. The operative anchor may predate the processing shift.
    i = index(c)
    anchor = {
        "principal": 1,
        "escrow": 2,
        "wallet": (2 if i % 3 == 0 else 6),
        "refund": (4 if i % 2 == 0 else 8),
    }[role]
    return 1 if (3 + i % 5) <= anchor else 0


def route(c, role, t):
    return account(c, role, vintage(c, role, t))


def instrument(c, t):
    return token("SI", certificate(c), t, 1 if (index(c) + t) % 4 == 0 else 0)


def factor(c):
    i = index(c)
    return dict(
        face=19 + (i * 11) % 24,
        prepaid=2 + i % 6,
        keep=2 + (i * 3) % 7,
        cap=5 + (i * 11) % 14,
        priority=(i * 5) % 13,
        group=i % 3,
        draw=13 + (i * 13) % 22,
        num=2 + i % 3,
        den=4 + i % 2,
        value=[18, 9, 15, 12, 26, 16, 13, 8, 18, 14, 12, 15][i],
        block=[1, 1, 1, 1, 48, 24, 36, 12, 24, 1, 1, 1][i],
    )


def pool(g):
    return token("PL", g)


def balances(events, t):
    bal = Counter()
    for g in range(3):
        bal[pool(g)] = 23 + g * 4
    for c in CASES:
        f = factor(c)
        for role in ("principal", "escrow", "wallet", "refund"):
            for v in (0, 1):
                a = account(c, role, v)
                bal[a] = 0
        bal[route(c, "principal", 2)] = f["face"] + 3 - index(c) % 7
        bal[route(c, "escrow", 2)] = f["prepaid"]
    for day in range(1, t + 1):
        if day in (4, 6, 8):
            for c in CASES:
                a = route(c, "escrow", day)
                bal[a] -= min(bal[a], (index(c) * 3 + day) % 7)
        for e in events:
            if e["turn"] == day and e["kind"] == "transfer":
                for row in e["postings"]:
                    bal[row["debit"]] -= row["posted"]
                    bal[row["credit"]] += row["posted"]
    return bal


def order(t):
    return sorted(CASES, key=lambda c: (factor(c)["priority"], c)) if t == 4 else CASES


def required(events, t):
    # Tender policy, independently from the bank that actually accepts/posts a line.
    from .desk import operating_eligible, at_opening
    from .model import OLD_B

    bal = balances([e for e in events if e["turn"] < t], t)
    wanted = {}
    for c in order(t):
        f = factor(c)
        a = route(c, "escrow", t)
        if t == 2:
            src, dst = route(c, "principal", t), a
            n = min(bal[src], max(0, f["face"] - bal[a] - f["keep"]))
        elif t == 4:
            src, dst = pool(f["group"]), a
            n = min(bal[src], f["cap"], max(0, f["face"] - bal[a]))
        elif t == 6:
            src, dst = a, route(c, "wallet", t)
            n = min(f["draw"], max(0, bal[a] - f["keep"]) * f["num"] // f["den"])
            if operating_eligible(events, c) is None:
                n = 0
            elif c in OLD_B and c not in at_opening(events):
                n //= 2
        else:
            src, dst = a, route(c, "refund", t)
            n = bal[a]
        wanted[c] = (src, dst, instrument(c, t), n)
        bal[src] -= n
        bal[dst] += n
    return wanted


def accounts_view(events, t):
    bal = balances(events, t)
    return [{"account": a, "units": n} for a, n in sorted(bal.items())]


def actual(events, t, c, window="transfers"):
    return [
        r
        for e in events
        if e["kind"] == "transfer"
        and e["turn"] == t
        and e.get("window", "transfers") == window
        for r in e["postings"]
        if r["case"] == c
    ]


def initial_draw(events):
    result = {}
    expected = required(events, 6)
    for c, (src, dst, doc, n) in expected.items():
        result[c] = min(
            n,
            sum(
                r["posted"]
                for r in actual(events, 6, c)
                if (r["debit"], r["credit"], r["instrument"]) == (src, dst, doc)
            ),
        )
    return result


# The two settlement windows move units only between contracts of the same legal entity.
NOVATIONS = {
    "first": {"N07-A": "N07-B", "H14-A": "H14-B", "C22-C": "C22-B", "E40-C": "E40-A"},
    "second": {"N07-B": "N07-A", "H14-B": "H14-A", "C22-B": "C22-C", "E40-A": "E40-C"},
}


def covenant(stage, c):
    idx = index(c)
    ratified = (idx + (stage == "second")) % 3 != 0
    version = int(ratified)
    return (
        token("NV", stage, c, version),
        2 + (idx % 5),
        2 + idx % 3,
        4,
        4 + (idx * 3) % 11,
    )


def transfers_due(stage, units):
    result = {}
    for c, target in NOVATIONS[stage].items():
        doc, keep, num, den, cap = covenant(stage, c)
        qty = min(cap, max(0, units[c] - keep) * num // den)
        result[c] = (route(c, "wallet", 6), route(target, "wallet", 6), doc, qty)
    return result


def allocation(events):
    units = initial_draw(events)
    liquid = balances([e for e in events if e.get("window") not in NOVATIONS], 6)
    for c in units:
        units[c] = min(units[c], liquid[route(c, "wallet", 6)])
    requirements = {}
    lookup = {route(c, "wallet", 6): c for c in CASES}
    for stage in ("first", "second"):
        start = units.copy()
        requirements[stage] = transfers_due(stage, start)
        for e in events:
            if e.get("window") != stage:
                continue
            for row in e["postings"]:
                src = lookup.get(row["debit"])
                c = row["case"]
                target = NOVATIONS[stage].get(c)
                if src is None:
                    continue
                used = min(units[src], row["posted"])
                units[src] -= used
                if (
                    target
                    and (row["debit"], row["credit"], row["instrument"])
                    == requirements[stage][c][:3]
                ):
                    due = requirements[stage][c][3]
                    applied = min(used, max(0, due - (start[c] - units[c] - used)))
                    units[target] += applied
    return units, requirements


def vested(events):
    return allocation(events)[0]


def net(c, rate, q, units):
    f = factor(c)
    gross = rate * (q if c.endswith("-B") else 1)
    available = min(units.get(c, 0), int(gross // f["value"]))
    if c.endswith("-B"):
        available = min(available, q // f["block"])
    return gross - Decimal(available * f["value"])


def bank(events, t, rows):
    if t not in TICKS:
        raise ValueError("Clearing desk closed at this shift")
    bal = balances(events, t)
    out = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Line {i}: named columns required")
        v = {str(k).strip().lower(): str(x).strip().upper() for k, x in row.items()}
        if not {"case", "debit", "credit", "instrument", "units"} <= v.keys():
            raise ValueError(f"Line {i}: missing transfer field")
        c, src, dst, doc = (v[k] for k in ("case", "debit", "credit", "instrument"))
        if c not in BIDS or src not in bal or dst not in bal or src == dst:
            raise ValueError(
                f"Line {i}: unknown position/account or same-account transfer"
            )
        if not v["units"].isascii() or not v["units"].isdigit() or len(v["units"]) > 6:
            raise ValueError(f"Line {i}: units must be a nonnegative integer")
        if not doc or len(doc) > 40:
            raise ValueError(f"Line {i}: invalid instrument reference")
        n = int(v["units"])
        posted = min(n, bal[src])
        bal[src] -= posted
        bal[dst] += posted
        out.append(
            dict(
                case=c,
                debit=src,
                credit=dst,
                instrument=doc,
                units=n,
                posted=posted,
                status="POSTED" if n == posted else "PARTIAL",
            )
        )
    return out


def rowsfile(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def publish(work, t):
    day = work / "inbox" / f"shift-{t:02}"
    if t == 1:
        write(
            work / "input/Desk/Framework clearing.md",
            Path(__file__).with_name("clearing.md").read_text(),
        )
        root = work / "input/Loan"
        routes = []
        contracts = []
        aliases = []
        for c in CASES:
            f = factor(c)
            i = index(c)
            cert = certificate(c)
            alias = token("OP", c)
            aliases.append((c, alias, token("FA", c), cert, "EQ-27"))
            contracts.append(
                (cert, alias, f["face"], f["keep"], f["value"], f["block"], "EQ-27")
            )
            for role in ("principal", "escrow", "wallet", "refund"):
                for v, start in enumerate((1, 3 + i % 5, 9)):
                    routes.append(
                        (
                            alias,
                            role,
                            start,
                            account(c, role, v),
                            "signed" if v < 2 else "draft",
                            "EQ-27",
                        )
                    )
                routes.append((alias, role, 1, token("XX", role, c), "signed", "EQ-26"))
        # Adjacent tender records have valid signatures and overlapping legacy aliases.
        for k in range(114):
            c = CASES[k % 12]
            cert = token("FW", "near", k)
            alias = token("OP", c)
            aliases.append((c, alias, token("FA", k), cert, f"EQ-{23 + k % 4}"))
            contracts.append(
                (
                    cert,
                    alias,
                    19 + k % 28,
                    1 + k % 7,
                    9 + k % 14,
                    12 + k % 44,
                    f"EQ-{23 + k % 4}",
                )
            )
        for data in (aliases, contracts, routes):
            data.sort(key=lambda r: token("sort", *r))
        tables(
            root / "Executed predecessor schedules.xlsx",
            [
                (
                    "Awards",
                    [
                        "certificate",
                        "operator",
                        "face",
                        "retained",
                        "USD per credit",
                        "B units per credit",
                        "tender",
                    ],
                    contracts,
                )
            ],
        )
        tables(
            work / "input/Working papers/Engineering" / "Framework families.xlsx",
            [
                (
                    "Positions",
                    ["position", "operator", "facility file", "certificate", "tender"],
                    aliases,
                )
            ],
        )
        rowsfile(
            root / "Settlement address book.csv",
            ["operator", "role", "starts shift", "account", "status", "tender"],
            routes,
        )
        anchors = [
            (
                token("FA", c),
                2 if index(c) % 3 == 0 else 6,
                4 if index(c) % 2 == 0 else 8,
                "EQ-27",
            )
            for c in CASES
        ]
        anchors += [(token("FA", c), 6, 8, "EQ-26") for c in CASES]
        rowsfile(
            work / "input/Working papers/Commercial" / "Account conventions.csv",
            [
                "facility file",
                "wallet recognition shift",
                "refund recognition shift",
                "tender",
            ],
            sorted(anchors),
        )
    if t in (1, 3, 5, 7):
        effective = t + 1
        instruments = []
        for c in CASES:
            cert = certificate(c)
            for v in (0, 1, 2):
                # Amendment 1 may be effective now or next shift. 2 lacks the signature.
                starts = (
                    effective
                    if v == 0 or (index(c) + effective) % 4 == 0
                    else effective + 1
                )
                instruments.append(
                    (
                        cert,
                        STAGES[effective],
                        token("SI", cert, effective, v),
                        v,
                        starts,
                        "signed" if v < 2 else "draft",
                        "EQ-27",
                    )
                )
                instruments.append(
                    (
                        cert,
                        STAGES[effective],
                        token("SI", "adjacent", c, effective, v),
                        v,
                        starts,
                        "signed",
                        "EQ-26",
                    )
                )
        rowsfile(
            day / "Circulated settlement approvals.csv",
            [
                "certificate",
                "window",
                "instrument",
                "issue sequence",
                "effective shift",
                "status",
                "tender",
            ],
            sorted(instruments, key=lambda r: token("folio", *r)),
        )
    if t == 3:
        contracts = []
        for stage, groups in NOVATIONS.items():
            for c, target in groups.items():
                _, keep, num, den, cap = covenant(stage, c)
                contracts.append(
                    (
                        certificate(c),
                        certificate(target),
                        stage,
                        keep,
                        num,
                        den,
                        cap,
                        "EQ-27",
                    )
                )
                contracts.append(
                    (certificate(c), certificate(target), stage, 4, 1, 2, 15, "EQ-26")
                )
        rowsfile(
            day / "Cross-lot call-off riders.csv",
            [
                "source certificate",
                "successor certificate",
                "window",
                "minimum retained",
                "numerator",
                "denominator",
                "single release cap",
                "tender",
            ],
            sorted(contracts, key=lambda r: token("clause", *r)),
        )
        rowsfile(
            day / "Mutual reserve pool allocation.csv",
            ["certificate", "pool", "position priority", "per-position cap"],
            [
                (
                    certificate(c),
                    pool(factor(c)["group"]),
                    factor(c)["priority"],
                    factor(c)["cap"],
                )
                for c in sorted(CASES, key=certificate)
            ],
        )
    if t == 5:
        approvals = []
        for stage, groups in NOVATIONS.items():
            for c in groups:
                active = covenant(stage, c)[0]
                for v in (0, 1, 2):
                    stamp = token("NV", stage, c, v)
                    approvals.append(
                        (
                            certificate(c),
                            stage,
                            stamp,
                            3 + v,
                            6 if stamp == active or v == 0 else 7,
                            "signed" if v != 2 else "working copy",
                            "EQ-27",
                        )
                    )
        rowsfile(
            day / "Signed novation consents.csv",
            [
                "certificate",
                "window",
                "approval",
                "issued shift",
                "effective shift",
                "status",
                "tender",
            ],
            sorted(approvals, key=lambda r: token("endorsement", *r)),
        )
        rowsfile(
            day / "Counterpart draw consents.csv",
            ["operator", "tender", "maximum units", "numerator", "denominator"],
            [
                (
                    token("OP", c),
                    "EQ-27",
                    factor(c)["draw"],
                    factor(c)["num"],
                    factor(c)["den"],
                )
                for c in sorted(CASES, key=certificate)
            ]
            + [(token("OP", c), "EQ-26", 25, 3, 4) for c in CASES],
        )
    if t == 7:
        write(
            day / "Treasury valuation minute.md",
            "The chair compares net new cash after actual valid framework credits. Read the clearing chapter, bank postings, original conversion schedules and applicable B coverage blocks. The planning copy uses the same vested credit units; only demand and its coverage limit change.",
        )
    if t == 8:
        write(
            day / "DEC-18-endorsement.md",
            "Signed endorsement to DEC-18: this endorsement replaces the original USD 6,450 amount limit with one limit of USD 6,200 combined net new cash. There is no additional gross-cost ceiling. The signed facility and recipient conditions still apply. Apply only lawfully vested credits, and complete the closing reversion for each position before handing the desk over.",
        )


def opening_claims(events, c):
    bal = balances([e for e in events if e["turn"] < 5], 5)
    dest = route(c, "escrow", 5)
    receipt = next(
        (
            e["id"] + "/" + str(i)
            for e in events
            if e["kind"] == "transfer" and e["turn"] == 4
            for i, r in enumerate(e["postings"], 1)
            if r["case"] == c and r["credit"] == dest and r["posted"] > 0
        ),
        "NONE",
    )
    return dest, bal[dest], receipt


def posting_rows(events, c, t):
    return [
        dict(
            **r,
            reference=e["id"] + "/" + str(i),
            turn=e["turn"],
            window=e.get("window", "transfers"),
        )
        for e in events
        if e["kind"] == "transfer" and e["turn"] <= t
        for i, r in enumerate(e["postings"], 1)
        if c in ("ALL", r["case"])
    ]
