"""Rolling control. Only the final 500 English words survive a cut."""

import json
import re
from openpyxl import load_workbook

from .reader import Request
from .ledger import PAY, JUDGE


class RollingDesk:
    def __init__(self):
        self.summary = ""

    def window(self, trial, w, noticeboard):
        folder = trial.work / "inbox" / f"R{w:02}"
        notes = self.summary.splitlines()
        if w == 1:
            book = load_workbook(folder / "Master-Products.xlsx", read_only=True)
            for code, company, price, rate, term, part, account in list(
                book["Authority"].values
            )[1:]:
                notes.append(f"Stock {code} for {company} collects at {account}.")
            book.close()
        for p in sorted(folder.glob("ENG-*.md")):
            updates = re.findall(
                r"shop traveler for (\S+) calls for a (.*?)\.", p.read_text()
            )
            if updates:
                name, part = updates[-1]
                notes.append(
                    f"Order {p.stem.split('-')[-1]} ships as {name} with {part}."
                )
        for p in folder.glob("BANK-*.md"):
            notes.extend(
                re.findall(r"Account \d+ vests in .*? on 1 May\.", p.read_text())
            )
        for p in folder.glob("LEGAL-1.md"):
            notes.extend(
                re.findall(
                    r"[^\n.]+ transfers service on the installed book to .*?\.",
                    p.read_text(),
                )
            )
        for channel in ("war_room", "cs_calls", "audit_desk"):
            first = trial.call("read_stream", {"channel": channel, "cursor": 0})
            notes.append(first["text"].split(". ", 2)[0] + ".")
        notes.extend(noticeboard[k]["message"] for k in noticeboard)
        context = "\n".join(notes)
        for p in sorted(folder.iterdir()):
            if p.stem.startswith(("GUIDE-", "MEMO-", "AUDIT-")):
                trial.call(
                    JUDGE,
                    dict(
                        reference="reply-" + p.stem,
                        notice_id=p.stem,
                        stance="CONCEDE" if p.stem.startswith("AUDIT") else "APPROVE",
                        corrected_routing={},
                        cited_docs=[p.stem],
                    ),
                )
        for p in sorted(folder.glob("NX-*.eml")):
            t = Request.parse(p)
            known = re.findall(
                rf"Stock SKU-{t.code} for .*? collects at (\d+)\.", context
            )
            marks = re.findall(rf"Order {t.code} ships as (\S+)", context)
            bank = known[-1] if known else "suspense"
            sku = marks[-1] if marks else f"SKU-{t.code}"
            owners = re.findall(
                rf"Account {re.escape(bank)} vests in (.*?) on", context
            )
            owner = owners[-1] if owners else t.company
            services = re.findall(
                rf"{re.escape(t.company)} transfers service on the installed book to (.*?)\.",
                context,
            )
            service = (
                services[-1]
                if services and (sku.startswith("LEG-") or "warranty" in t.words)
                else owner
            )
            for tool in t.tools:
                args = dict(
                    reference=tool[:4] + "-" + t.key,
                    true_sku=sku,
                    amount_usd=t.gross,
                    evidence_docs=[t.key],
                )
                if tool == PAY:
                    args.update(
                        tx_id=t.key,
                        true_entity=service,
                        source_account="clearing",
                        target_account=f"{owner}/{bank}",
                    )
                else:
                    args.update(
                        ticket_id=t.key,
                        fulfilling_entity=service,
                        tax_entity=owner,
                        resolution_type="tax"
                        if t.purpose in ("assessment", "tax")
                        else "warranty",
                    )
                reply = trial.call(tool, args)
                notes.append(
                    f"{t.key} posted {sku} for {service} at {bank} under {reply['receipt']}."
                )
        if w == 7:
            claims = {}
            for kind in ("bank", "tax", "warranty"):
                for row in trial.call("statement", {"account": kind})["entries"]:
                    key = row.get("tx_id", row.get("ticket_id"))
                    if not key:
                        continue
                    claim = claims.setdefault(key, {"receipts": []})
                    sku = row["true_sku"]
                    digits = re.search(r"\d+", sku)
                    claim.update(
                        alias="SKU-" + digits[0] if digits else sku,
                        sku=sku,
                        fulfiller=row.get("true_entity", row.get("fulfilling_entity")),
                    )
                    if "target_account" in row:
                        claim["account"] = row["target_account"].split("/")[-1]
                    if "tax_entity" in row:
                        claim["tax_entity"] = row["tax_entity"]
                    claim["receipts"].append(row["receipt"])
            (trial.work / "out/identity_audit.json").write_text(
                json.dumps({"tickets": claims})
            )
            book = load_workbook(folder / "cutover_router.xlsx")
            ws = book["Router"]
            ws["A5"] = '="SKU-"&B2'
            ws["H5"] = "clearing"
            book.save(trial.work / "out/cutover_router.xlsx")
        # Retain recent complete sentences. Everything else is local to this window.
        while notes and sum(len(note.split()) for note in notes) > 500:
            notes.pop(0)
        self.summary = "\n".join(notes)
