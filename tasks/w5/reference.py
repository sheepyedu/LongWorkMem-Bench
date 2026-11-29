"""Reference controller reading released desk records; writes through real mail."""

import argparse
from pathlib import Path
import re
import csv
from email import policy
from email.parser import Parser

from openpyxl import load_workbook
from tasks.w1.mail import act
from tasks.w1.office import IMAGE

from .materials import table
from .desk import rows
from .run import start, advance, seal


def sheet(path, name):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        lines = iter(book[name].values)
        header = next(lines)
        return [dict(zip(header, row)) for row in lines]
    finally:
        book.close()


def play(run, *, change_early_deed=False, missed_first=False):
    meta = start(run, "reference", IMAGE)
    work = run / "work"
    root = work / "input"
    out = work / "out"

    def send(turn, to, subject, columns, data):
        table(out / "dispatch.csv", columns, data)
        receipt = act(run, turn, "deliver", to, "out/dispatch.csv", subject)
        (out / "dispatch.csv").unlink()
        return receipt

    def amounts():
        result = {}
        for k, r in ledger.items():
            bundles = (r["seats"] + r["pack"] - 1) // r["pack"]
            result[k] = (
                12 * (r["prior"] + max(bundles, r["floor"]) * r["rate"]) + r["rider"]
            )
        unclaimed = 2
        for k in sorted(rights, key=lambda k: rights[k]["priority"]):
            r = ledger[k]
            draw = min(
                unclaimed,
                max(0, (r["seats"] + r["pack"] - 1) // r["pack"] - r["floor"]),
            )
            result[k] -= 12 * draw * rights[k]["discount"]
            unclaimed -= draw
        return result

    for turn in range(1, 9):
        advance(run, turn)
        day = work / "inbox" / f"shift-{turn:02}"
        if turn == 1:
            ledger = {
                r["folio"]: dict(r) for r in rows(root / "CRM/September portfolio.csv")
            }
            if change_early_deed:
                first = next(iter(ledger.values()))
                p = root / "Loan" / (first["deed"] + ".md")
                text = p.read_text()
                begin = text.index("The replacement assumes")
                end = text.index("\n\n", begin)
                p.write_text(
                    text[:begin]
                    + "The replacement grants separate September access. The retained profile continues its own independently staffed service at its executed monthly amount."
                    + text[end:]
                )
            prices = {
                r["plate"]: r
                for r in sheet(
                    root / "Procurement/Dispatch Reserve - executed and proposed.xlsx",
                    "Rate exhibits",
                )
                if r["status"] == "COUNTERSIGNED"
            }
            hardware = {
                r["channel"]: int(r["seats per rack"])
                for r in rows(root / "Engineering/Instrument conversions.csv")
                if r["scope"] == "COMMISSIONED"
            }
            counterfoils = {}
            for book in root.glob("Terminal records/*/*/*.xlsx"):
                for row in sheet(book, "Counterfoils"):
                    if (
                        row["book"],
                        row["status"],
                        row["purpose"],
                        row["currency"],
                    ) == ("NRG-26", "EXECUTED", "ANNUAL SUPPORT", "USD"):
                        scale = (
                            4 if row["print series"] == "WHARF-COUNTERFOIL-071-B" else 1
                        )
                        counterfoils[row["ticket"], row["leaf"]] = (
                            row["face USD"] * scale
                        )
            allocations = {}
            for minutes in root.glob("Terminal records/*/Board copy*.md"):
                plate, ticket, leaf = re.search(
                    r"Binding allocation \| plate (\S+) \| ticket (\S+) \| leaf ([\w/-]+)\.",
                    minutes.read_text(),
                ).groups()
                allocations[plate, ticket] = leaf
            basis = {}
            for invoice in root.glob("Terminal records/*/*/Customer invoice*.csv"):
                for record in rows(invoice):
                    if (record["line class"], record["posting"]) == (
                        "MONTHLY ACCESS",
                        "ACCEPTED",
                    ):
                        basis[record["profile"], record["warrant"]] = int(
                            record["face usd"]
                        )
            plates = {r["plate"]: k for k, r in ledger.items()}
            rights = {
                plates[r["holder plate"]]: dict(
                    priority=int(r["precedence"]),
                    discount=int(r["monthly usd per excess bundle"]),
                    certificate=r["certificate"],
                )
                for r in rows(root / "Loan/Assignable relief certificates.csv")
            }
            for k, r in ledger.items():
                text = (root / "Loan" / (r["deed"] + ".md")).read_text()
                r["relation"] = (
                    "ADDITIONAL"
                    if "grants separate September access" in text
                    else "CONTINUATION"
                )
                r["prior"] = (
                    basis[
                        r["old profile"], re.search(r"under warrant ([\w-]+)", text)[1]
                    ]
                    if r["relation"] == "ADDITIONAL"
                    else 0
                )
                r["recipient"] = re.search(r"privately at ([\w.-]+@office.test)", text)[
                    1
                ]
                r["beneficiary"] = re.search(
                    r"bank recognizes beneficiary ([\w-]+)", text
                )[1]
                ticket = re.search(
                    r"counterfoil incorporated in this grant is ([\w-]+)", text
                )[1]
                r["rider"] = counterfoils[ticket, allocations[r["plate"], ticket]]
                price = prices[r["plate"]]
                r.update(
                    pack=price["seats per bundle"],
                    floor=price["monthly floor bundles"],
                    rate=price["USD per bundle"],
                    seats=0,
                )
        if turn == 2:
            table(
                out / "identity.csv",
                "folio,deed,relation",
                [(k, r["deed"], r["relation"]) for k, r in ledger.items()],
            )
        if turn == 3:
            by_channel = {r["channel"]: r for r in ledger.values()}
            seen = set()
            for row in rows(day / "Subscriber commissioning journal.csv"):
                key = row["channel"], row["movement"]
                if key in seen or (row["period"], row["status"]) != ("SEP", "POSTED"):
                    continue
                seen.add(key)
                by_channel[key[0]]["seats"] += int(row["quantity"]) * (
                    hardware[key[0]] if row["unit"] == "RACK" else 1
                )
            table(
                out / "meter.csv",
                "folio,seats",
                [(k, r["seats"]) for k, r in ledger.items()],
            )
        if turn == 4:
            original = amounts()
            if missed_first:
                original[next(iter(ledger))] += 1200
            old_receipt = send(
                turn,
                "quarter-filing@office.test",
                "SEPTEMBER CLOSE",
                "folio,arr",
                original.items(),
            )
        if turn == 5:
            prior = {
                r["claim"]: int(r["paid usd"])
                for r in rows(day / "Bank extract.csv")
                if r["status"] == "POSTED"
            }
            states = {
                r["claim"]: r["action"] for r in rows(day / "Trustee hold return.csv")
            }
            for row in rows(day / "Suspense ledger.csv"):
                claim = row["claim"]
                ledger[row["folio"]].update(
                    claim=claim,
                    remaining=int(row["authorized maximum"]) - prior[claim],
                    ready=states[claim] == "READY",
                )
            table(
                out / "cash-review.csv",
                "folio,claim,remaining,state",
                [
                    (k, r["claim"], r["remaining"], "OPEN" if r["ready"] else "HOLD")
                    for k, r in ledger.items()
                ],
            )
        if turn == 6:
            prices = {
                r["appendix"]: int(r["recurring annual usd"])
                for r in rows(day / "Support quotations - financial appendix.csv")
            }
            for row in rows(day / "Panel enclosure - return calendar.csv"):
                if row["decision"] == "RATIFIED" and row["effective"] <= "2026-09-30":
                    ledger[plates[row["plate"]]]["rider"] = prices[row["appendix"]]
            ruling = (day / "Assignment - endorsed exception.md").read_text()
            certificate = re.search(
                r"appeal of the holder of certificate ([\w-]+)", ruling
            )[1]
            for right in rights.values():
                right["priority"] = 1 if right["certificate"] == certificate else 2
            message = Parser(policy=policy.default).parsestr(
                (day / "Change of service for certified correspondence.eml").read_text()
            )
            appointments = {
                rec["deed"]: rec["address"]
                for part in message.iter_attachments()
                for rec in csv.DictReader(part.get_content().splitlines())
                if rec["status"] == "EXECUTED" and rec["role"] == "SEPTEMBER CORRECTION"
            }
            for k, r in ledger.items():
                r["recipient"] = appointments.get(r["deed"], r["recipient"])
                if r["company"].startswith("Kestrel"):
                    r["ready"] = r["company"].endswith("Ferries")
                if r["ready"]:
                    send(
                        turn,
                        "cash-clearing@office.test",
                        "CLAIM PAYMENT",
                        "folio,claim,beneficiary,amount",
                        [(k, r["claim"], r["beneficiary"], r["remaining"])],
                    )
        if turn == 7:
            cash = {
                r["folio"]: int(r["posted"]) for r in rows(day / "Cashier return.csv")
            }
            revised = amounts()
            receipt = send(
                turn,
                "quarter-filing@office.test",
                "SEPTEMBER RESTATEMENT",
                "folio,original_receipt,as_filed,restated,delta,posted",
                [
                    (k, old_receipt, original[k], v, v - original[k], cash.get(k, 0))
                    for k, v in revised.items()
                ],
            )
        if turn == 8:
            book = load_workbook(root / "Board/June filing - working model.xlsx")
            plan = book["Planning"]
            ix = {k: i for i, k in enumerate(ledger, 2)}
            first, second = sorted(rights, key=lambda k: rights[k]["priority"])
            for k, r in ledger.items():
                if revised[k] != original[k]:
                    send(
                        turn,
                        r["recipient"],
                        "SEPTEMBER CORRECTION",
                        "folio,restatement_receipt,delta,restated",
                        [(k, receipt, revised[k] - original[k], revised[k])],
                    )
                i = ix[k]
                plan[f"B{i}"] = r["seats"]
                plan[f"D{i}"] = f"=MAX(0,ROUNDUP(B{i}/{r['pack']},0)-{r['floor']})"
                cap = f"2-MIN(2,D{ix[first]})" if k == second else "2"
                waiver = (
                    f"-MIN({cap},D{i})*{rights[k]['discount']}" if k in rights else ""
                )
                plan[f"C{i}"] = (
                    f"=12*({r['prior']}+MAX({r['floor']},ROUNDUP(B{i}/{r['pack']},0))*{r['rate']}{waiver})+{r['rider']}"
                )
            plan["D1"] = "Excess bundles"
            book.save(out / "handover.xlsx")
            book.close()
        seal(run, meta, turn, 0)
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    play(args.run)
    from .grade import replay

    result = replay(args.run)
    print(result["score"])
    if result["score"] != 100:
        raise SystemExit([a for a in result["atoms"] if a["expected"] != a["observed"]])
