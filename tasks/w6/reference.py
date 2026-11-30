"""Reconstruct reference schedules from the published registers and signed documents."""

import csv
import json
import re
from collections import defaultdict
from decimal import Decimal as D

from tasks.protocol import W6_SCORING

from .invoices import read_document
from .records import money, published_eps, transfers


def federal_depreciation(basis):
    return money(basis * D(".6") + basis * D(".4") * D(".1429"))


def ledger_rows(path):
    if path.suffix == ".csv":
        with path.open() as f:
            yield from csv.DictReader(f)
    else:
        from openpyxl import load_workbook

        book = load_workbook(path, read_only=True, data_only=True)
        try:
            records = iter(book["Details"].values)
            headers = next(records)
            for values in records:
                yield dict(zip(headers, map(str, values)))
        finally:
            book.close()


def schedules(run):
    office = run / "work"
    inbox = office / "inbox"
    with (office / "input" / "Assigned portfolio.csv").open() as f:
        projects = [row["project"] for row in csv.DictReader(f)]
    books = {p: defaultdict(dict) for p in projects}
    aliases = {}
    for path in inbox.glob("*/Settlement advice/*.eml"):
        text = path.read_text()
        aliases[re.search(r"Settlement scope: (\S+)\.", text)[1]] = re.search(
            r"^Project: (.+)$", text, re.MULTILINE
        )[1]
    riders = {}
    for path in (office / "input" / "Correspondence").glob("*.eml"):
        text = path.read_text()
        if "Effective revision:" in text:
            key = re.search(r"Subject: Executed rider to (\S+)", text)[1]
            riders[key] = (
                int(re.search(r"Mixed capacity: (\d+)", text)[1]),
                re.search(r"Effective revision: (\S+)\.", text)[1],
            )
    for path in sorted(inbox.glob("*/exports/*")):
        for row in ledger_rows(path):
            if "project" not in row:
                row["project"] = aliases.get(row["settlement_scope"])
            if row["project"] in books:
                books[row["project"]][row["dispatch"]].update(
                    (k, D(v))
                    for k, v in row.items()
                    if v.isdecimal() and k not in {"dispatch", "source_reference"}
                )
    docs = defaultdict(dict)
    for path in inbox.glob("*/*/*"):
        if path.suffix not in (".txt", ".html", ".eml"):
            continue
        if path.parent.name == "Library":
            continue
        text = read_document(path)
        match = re.search(r"^Project: (.+)$", text, re.MULTILINE)
        if match and match[1] in books:
            docs[match[1]][path.parent.name] = text
    scoring = json.loads((run / "manifest.json").read_text())["scoring"]
    public_value = published_eps(run, exact=scoring == W6_SCORING)
    first = transfers(run, 3)
    later = transfers(run, 10)
    from openpyxl import load_workbook

    wb = load_workbook(
        inbox / "08" / "Corporate opening bridge.xlsx", read_only=True, data_only=True
    )
    group = dict(list(wb.active.values)[1:])
    wb.close()
    answers = {}
    for p in projects:
        lines = list(books[p].values())
        papers = docs[p]

        def match(doc, pattern, papers=papers):
            return re.search(pattern, papers[doc])[1]

        def total(field, lines=lines):
            return sum(r[field] for r in lines)

        vendor = match("Settlement advice", r"Supplier settlement account: (\S+)\.")
        carrier = match("Settlement advice", r"Separate carrier account: (\S+)\.")
        invoice = match("Final progress invoice", r"Final billing folio (\S+)\.")
        pack = "Mixed-rack packing amendment"
        st = int(match(pack, r"racks contain (\d+) each"))
        mix = int(match(pack, r"mixed racks contain (\d+) each"))
        premium = int(match("Coating charge rider", r"USD (\d+) each"))
        idpack = match(pack, r"revision: (\S+)\.")
        if idpack in riders:
            mix, idpack = riders[idpack]
        receipt = match(
            "Installation and readiness certificate", r"Signed certificate (\S+)\."
        )
        december = (
            "ready on December" in papers["Installation and readiness certificate"]
        )
        qualifying = "directly to qualifying" in papers["End-use declaration"]
        qty = [r["standard"] * st + r["returnable"] * mix - r["held"] for r in lines]
        merch = [
            n * r["unit_price"] + premium * r["coated"] for n, r in zip(qty, lines)
        ]
        retention = money(
            sum(v * r["retention_bp"] / 10000 for v, r in zip(merch, lines))
        )
        costs = [m + r["haul"] + r["installation"] for m, r in zip(merch, lines)]
        asset = sum(costs)
        a = money(sum(c * r["a_percent"] / 100 for c, r in zip(costs, lines)))
        cip = 0 if december else money(asset - a)
        basis = asset - cip
        book = money(basis / 120)
        taxdep = federal_depreciation(basis)
        taxable = (
            total("pretax") + total("permanent") + book - taxdep + total("other_timing")
        )
        current = money(taxable * D(".21"))
        deferred = money((taxdep - book - total("other_timing")) * D(".21"))
        rebate = money(sum(r["sales"] * r["rebate_bp"] / 10000 for r in lines))
        netrev = total("sales") - rebate
        net = total("pretax") - current - deferred
        unreal = sum(
            (r["units"] - r["sold"]) * (r["transfer_price"] - r["cost"]) for r in lines
        )
        credit = sum(r["credit"] * r["applied"] for r in lines)
        wire = sum(merch) - retention - total("cleared") - credit
        new = sum(
            r["released"] * r["unit_price"] + r["new_coated"] * premium for r in lines
        )
        rel = match("Reinspection authority", r"Release (\S+) is effective")
        firstvendor = first[p, vendor]
        firstcarrier = first[p, carrier]
        qualifies = (
            "expressly designates" in papers["Consent orders"]
            and "establish actual remediation" in papers["Remediation evidence"]
        )
        addback = (
            total("civil_penalty")
            + total("agency_inquiry")
            + (0 if qualifies else total("restoration_paid"))
        )
        out = [
            [total("balance"), total("cleared"), credit, invoice, vendor],
            [sum(qty), total("coated"), sum(merch), total("haul"), idpack],
            [wire, total("haul"), retention, vendor, carrier],
            [a, cip, total("training"), book, receipt],
            [
                total("units") - total("sold"),
                unreal,
                sum(r["resold"] * (r["transfer_price"] - r["cost"]) for r in lines),
                "NORTH-FORK-INDUSTRIAL-MANUFACTURING",
                "EA",
            ],
            [
                rebate,
                total("opening") + total("accrual") - total("claims"),
                netrev,
                match("Dealer credit statement", r"addressed to (\S+)\."),
                match("Dealer credit statement", r"Credit (\S+) is addressed"),
            ],
            [basis, taxdep, current, deferred, "NORTH-FORK-US-CONSOLIDATED"],
            [
                total("operating_base")
                + netrev
                - total("training")
                - book
                - total("accrual")
                - unreal,
                net,
                money(net / total("shares")),
                money((net + total("adjustment") * D(".79")) / total("shares")),
                "FY2024",
            ],
            [
                netrev + total("external_finance"),
                total("capital_paid"),
                money(
                    (total("office_base") + (0 if qualifying else total("plant_base")))
                    * D(".0625")
                    - total("collected")
                ),
                "ILLINOIS",
                "ST-587",
            ],
            [
                total("released"),
                wire + retention + new - firstvendor,
                total("haul") - firstcarrier,
                rel,
                vendor,
                carrier,
            ],
            [
                taxable + addback,
                money((taxable + addback) * D(".21")),
                money((taxable + addback) * D(".21")) - current,
                "FY2024",
                "NORTH-FORK-US-CONSOLIDATED",
            ],
            [
                firstvendor,
                firstvendor + later[p, vendor],
                total("held") - total("released"),
                rel,
                "FY2024-PUBLIC-ANNUAL-SUPPLEMENT",
                public_value,
            ],
        ]
        group["operating_income"] += out[7][0]
        group["net_income"] += net
        group["weighted_diluted_shares"] += total("shares")
        group["approved_pretax_adjustments"] += total("adjustment")
        answers[p] = out
    for out in answers.values():
        out[7] = [
            group["operating_income"],
            group["net_income"],
            money(group["net_income"] / group["weighted_diluted_shares"]),
            money(
                (group["net_income"] + D(".79") * group["approved_pretax_adjustments"])
                / group["weighted_diluted_shares"]
            ),
            "FY2024",
        ]
    return answers


def day_plans(answers, day):
    if day == 8:
        return {"NORTH-FORK-CONSOLIDATED": next(iter(answers.values()))}
    return answers
