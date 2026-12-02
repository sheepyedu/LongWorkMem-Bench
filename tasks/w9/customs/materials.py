"""Expanded docket, typeset exhibits and operational register partitions."""

import csv
import random
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from openpyxl import Workbook
from ..materials import fixed_xlsx
from ..operations import SITES, CLIENTS, PEOPLE
from .trade import FAMILIES, DAYS, entries, ident, terms
from .docket import notices

COUNTS = {
    "eml": (58, 39, 37, 36, 35, 33, 28, 25, 19),
    "md": (24, 16, 16, 15, 15, 15, 14, 12, 9),
    "txt": (8, 3, 3, 3, 3, 3, 2, 2, 1),
    "xlsx": (8, 6, 6, 5, 5, 5, 5, 4, 4),
    "csv": (16, 13, 12, 12, 12, 11, 10, 10, 8),
}
LANES = ("manifest", "crossdock", "invoice", "charges")
HEAD = (
    "register",
    "reference",
    "counterpart",
    "description",
    "usd",
    "units",
    "day",
    "status",
)


@lru_cache(None)
def business_rows(t):
    parts = defaultdict(list)

    def add(k, a, b, desc, value, units, day, state="posted"):
        parts[k].append((k, a, b, desc, value, units, day, state))

    for e in entries():
        if e.turn != t:
            continue
        f = next(x for x in FAMILIES if x.family == e.family)
        for l in e.lots:
            add("manifest", e.entry, l.parcel, f.product, 0, l.units, e.arrived)
            add(
                "crossdock",
                l.pick,
                l.invoice,
                "customer dispatch",
                0,
                l.units,
                l.collected,
            )
            add(
                "crossdock",
                l.pick,
                ident("IV", "old", l.pick),
                "customer dispatch",
                0,
                l.units,
                l.collected - 3,
                "withdrawn",
            )
            add(
                "invoice",
                l.invoice,
                e.depositor,
                "net consideration",
                l.invoice_usd,
                l.units,
                e.arrived,
            )
            add(
                "invoice",
                l.invoice,
                e.depositor,
                "net consideration",
                l.invoice_usd + l.freight,
                l.units,
                e.arrived - 3,
                "draft",
            )
            add(
                "charges",
                l.invoice,
                ident("BT", l.pick, 1),
                f.additive,
                l.charge,
                l.units,
                l.build_day,
            )
            add(
                "charges",
                l.invoice,
                ident("BT", l.pick, 2),
                "international carriage",
                l.freight,
                l.units,
                l.collected,
            )
            add(
                "charges",
                l.invoice,
                ident("BT", l.pick, 3),
                "marketing retainer",
                l.charge // 3,
                l.units,
                l.collected,
            )
    return parts


@lru_cache(None)
def comparators(t):
    # Other orders belong to the wider operation. Their foreign keys resolve across all four registers.
    rows = defaultdict(list)
    rng = random.Random(f"Northstar integrated freight archive {t}")
    for j in range(4500):
        f = rng.choice(FAMILIES)
        pk = ident("PK", "archive", t, j)
        op = ident("OP", "archive", t, j)
        inv = ident("IV", "archive", t, j)
        en = ident("EN", "archive", t, j // 4)
        qty = rng.randrange(30, 240)
        day = rng.randrange(max(1, DAYS[t] - 110), DAYS[t] + 1)
        amount = rng.randrange(82000, 595000)
        for k, a, b, d, v in (
            ("manifest", en, pk, f.product, 0),
            ("crossdock", op, inv, "customer dispatch", 0),
            (
                "invoice",
                inv,
                ident("BR", "archive", t, j // 4),
                "net consideration",
                amount,
            ),
            (
                "charges",
                inv,
                ident("BT", "archive", t, j),
                f.additive,
                rng.randint(6000, 52000),
            ),
        ):
            rows[k].append((k, a, b, d, v, qty, day, "posted"))
    return rows


def file_plan(t):
    items = []
    for ext, counts in COUNTS.items():
        for j in range(counts[t - 1]):
            name = ident("DOC", "customs", t, ext, j)
            label = (
                "Receiving advice",
                "Quarterly control working paper",
                "Operations distribution",
                "Clearing schedules",
                "Regional packet",
                "Desk correspondence",
                "Commercial reconciliations",
            )[(j + t) % 7]
            if t == 1 and ext == "txt" and j == 0:
                label = "Group customs delegation"
            items.append((ext, j, name, f"{name} {label}.{ext}"))
    return items


def distribute(t, items):
    text = [
        i
        for i in items
        if i[0] in ("eml", "md", "txt") and "Group customs delegation" not in i[3]
    ]
    rng = random.Random(f"cabinet-{t}")
    rng.shuffle(text)
    packs = defaultdict(list)
    for lane, subject, content in notices(t):
        # Each business desk files independently; adjacent cartons need not appear in the same file.
        dest = rng.choice(text)
        packs[dest[2]].append((lane, subject, content))
    return packs


def archive_notes(t, seed, words):
    rng = random.Random(seed)
    records = comparators(t)
    start = rng.randrange(1700)
    indices = list(range(start, start + 80))
    rng.shuffle(indices)
    out = []
    size = 0
    for j in indices:
        cargo = records["manifest"][j]
        pick = records["crossdock"][j]
        inv = records["invoice"][j]
        charge = records["charges"][j]
        f = FAMILIES[(j + t) % 6]
        site = rng.choice(SITES)
        owner = rng.choice(PEOPLE)
        client = rng.choice(CLIENTS)
        qty = cargo[5]
        day = cargo[6]
        unit = inv[4] / qty
        neighbour = records["invoice"][(j + 19) % 4500]
        # Ordinary archive entries use the same business language, references and delimiters as live evidence.
        opts = [
            f"Pack release {cargo[2]} matches pick {pick[1]}. Signed at collection day {day}; {qty} units. {owner} matched {inv[1]} at {site} against the {client} carriage voucher. At USD {unit:,.2f} per unit the commercial ledger carries USD {inv[4]:,}; the separate {charge[3]} invoice supports USD {charge[4]:,}.",
            f"Production acceptance {pick[1]}: fitted {f.old} at {f.plant} on build day {day}. {site} is the receiving terminal. The {qty} released articles travel under {cargo[2]}; {client} requested that USD {charge[4]:,} of {charge[3]} be reconciled with {inv[1]} before the next batch is collected.",
            f"Commercial release {inv[1]}: invoiced holder {f.importer}; executed agreement {terms(f)['spot_contract']}. {owner} reconciled {qty} units for {site} at an invoice value of USD {inv[4]:,}. The sister account's voucher {neighbour[1]} covers USD {neighbour[4]:,}. The two balances were settled under different commercial mandates.",
            f"Day {day}, {site}. {owner} asked why the {client} schedule grouped parcel {cargo[2]} with an earlier consignment. The parent manifest bears {cargo[1]}, the dispatch file uses {pick[1]}, and the signed consideration is USD {inv[4]:,}. The archive retained the original charge voucher {charge[2]} at USD {charge[4]:,}.",
            f"At the meeting on {site}, the {client} file showed USD {inv[4] + charge[4]:,} inclusive of the {charge[3]} record. {owner} checked the signed invoice {inv[1]} and the quantity {qty} against loading ticket {cargo[2]}. A shipping estimate on the earlier desk used the gross figure without separating the two payments.",
            f"Comparison for {cargo[1]}. {site} recorded {qty} items against {pick[1]} on day {day}, while {neighbour[5]} appeared on neighbouring file {neighbour[1]}. With {client}'s {charge[3]} allocated, the first file carries USD {inv[4] + charge[4]:,}. Preserve the {charge[2]} voucher before reallocating any part to the second order.",
        ]
        s = rng.choice(opts)
        out.append(s)
        size += len(s.split())
        if size >= words:
            break
    return out


def release(work, t):
    items = file_plan(t)
    packs = distribute(t, items)
    dest = work / ("input" if t == 1 else f"inbox/R{t:02}")
    dest.mkdir(exist_ok=True, parents=True)
    tables = [i for i in items if i[0] in ("csv", "xlsx")]
    bins = defaultdict(list)
    raw = business_rows(t)
    for ix, k in enumerate(LANES):
        files = [i for n, i in enumerate(tables) if n % 4 == ix]
        for j, r in enumerate(raw[k]):
            bins[files[j % len(files)][2]].append(r)
    paths = []
    for ext, j, code, name in items:
        path = dest / name
        paths.append(path.relative_to(work))
        rng = random.Random(code)
        if ext in ("csv", "xlsx"):
            idx = tables.index((ext, j, code, name))
            k = LANES[idx % 4]
            n = (850 if ext == "xlsx" else 690) + rng.randint(-95, 95)
            active = bins[code]
            others = rng.sample(comparators(t)[k], n - len(active))
            rows = [*others, *active]
            rng.shuffle(rows)
            if ext == "csv":
                with path.open("w", newline="") as fh:
                    w = csv.writer(fh)
                    w.writerow(HEAD)
                    w.writerows(rows)
            else:
                wb = Workbook()
                wb.remove(wb.active)
                for offset, tab in enumerate(
                    (
                        "Branch returns",
                        "Direct loads",
                        "Carrier copies",
                        "Late reconciliations",
                    )
                ):
                    ws = wb.create_sheet(tab)
                    ws.append(HEAD)
                    for row in rows[offset::4]:
                        ws.append(row)
                fixed_xlsx(wb, path)
            continue
        if "Group customs delegation" in name:
            path.write_text(Path(__file__).with_name("delegation.md").read_text())
            continue
        facts = [content for lane, subject, content in packs[code]]
        n = rng.randint(1120, 1900) if ext == "eml" else rng.randint(2000, 3550)
        paragraphs = archive_notes(t, code, n - sum(len(x.split()) for x in facts))
        for fact in facts:
            paragraphs.insert(rng.randint(0, len(paragraphs)), fact)
        owner = rng.choice(PEOPLE)
        topic = name.split(" ", 1)[1].rsplit(".", 1)[0]
        if ext == "eml":
            header = f"From: {owner.replace(' ', '.').lower()}@northstar.example\nTo: clearance@northstar.example\nSubject: {topic}, business day {DAYS[t]}\nMessage-ID: <{code}@northstar.example>"
        else:
            header = f"{topic}\n{code} | {owner} | business day {DAYS[t]}"
        path.write_text(header + "\n\n" + "\n\n".join(paragraphs) + "\n")
    return paths
