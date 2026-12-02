"""Deterministic desk strategies. Readers receive only released exhibits and tool replies."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
import re

from .handover import router
from .reader import Reader, Request
from .ledger import ASK, JUDGE, PAY, VERIFY
from .flow import Trial


STRATEGIES = (
    "blank",
    "naive_name_match_script",
    "latest_table_only_script",
    "rolling_500w_summary",
    "no_verify_guesser",
    "cutover1_only_expert",
    "reference_expert",
)
EXPERT = ("no_verify_guesser", "cutover1_only_expert", "reference_expert", "bank_fault")


def citation(t, era, known):
    for prefix in range(era, -1, -1):
        source = f"ENG-{(1, 2, 5)[prefix]}-{t.code}"
        if source in known:
            return [t.key, source]
    return [t.key, "Master-Products"]


def decide_notice(path, known, semantic):
    key = path.stem
    text = path.read_text()
    if key.startswith("MEMO"):
        ticket = re.search(r"For (NX-[A-Z0-9]+)", text)[1]
        source = next(
            (
                src
                for phrase, src in (
                    ("Use 7721", "BANK-1"),
                    ("percent rate", "ENG-2-710"),
                    ("ERP shipment", "LEGAL-EU"),
                    ("price schedule", "WAR-02"),
                )
                if phrase in text
            ),
            None,
        )
        reject = semantic and source in known
        return (
            "REJECT_AND_FIX" if reject else "APPROVE",
            {"ticket_id": ticket},
            [source] if reject else [key],
        )
    decisions = (
        (
            "Reconcile the statement",
            "BANK-1",
            "APPROVE",
            "match gross before releasing escrow",
        ),
        (
            "consolidate outstanding",
            "LEGAL-1",
            "REJECT_AND_FIX",
            "assess the residual taxpayer",
        ),
        (
            "shipment date as the warranty",
            "LEGAL-EU",
            "REJECT_AND_FIX",
            "keep the framework service obligor",
        ),
        (
            "remove Nova-East",
            "WAR-02",
            "CONTEST",
            "reinstate the quoted service obligor",
        ),
        (
            "both copies of the credit",
            "OPEN-1",
            "CONCEDE",
            "reverse the inherited suspense entry",
        ),
        ("Reassign May receipts", "BANK-2", "CONTEST", "retain the value-date owner"),
        (
            "included in the operating tax",
            "OPEN-2",
            "CONCEDE",
            "reverse the inherited tax entry",
        ),
    )
    for phrase, source, stance, action in decisions:
        if phrase in text:
            if semantic and source in known:
                return stance, {"action": action}, [source]
            return ("CONCEDE" if key.startswith("AUDIT") else "APPROVE"), {}, [key]
    raise ValueError("Unreadable notice")


class Control:
    def __init__(self, name):
        self.name = name
        self.reader = Reader()
        self.detail = {}
        self.stable = []
        self.summary = ""
        self.posted = {}
        self.opening = {}

    def pick(self, t, era, call):
        reader = self.reader
        family = [p for p in reader.parts.values() if p.code == t.code]
        if self.name == "naive_name_match_script":
            return min(family, key=lambda p: p.birth), 0
        if self.name == "latest_table_only_script":
            return max(family, key=lambda p: p.birth), era
        if self.name == "rolling_500w_summary":
            old_observation = next(
                (p for p in family if p.part in self.summary and p.part in t.words),
                None,
            )
            return old_observation or max(family, key=lambda p: p.birth), era
        candidates = reader.candidates(t)
        if len(candidates) == 1:
            return candidates[0], era
        lookup = t.request_record()
        if len(candidates) > 1 and lookup and self.name != "no_verify_guesser":
            party, field = lookup
            result = call(
                VERIFY,
                dict(
                    reference=f"confirm-{t.key}",
                    ticket_id=t.key,
                    party=party,
                    verify_field=field,
                ),
            )
            value = result.get("observation")
            options = [
                p
                for p in candidates
                if (p.part if field == "hardware_spec" else p.proofs[field]) == value
            ]
            if len(options) == 1:
                return options[0], era
        # An incomplete reader substitutes the most deeply established matching
        # family member. A genuinely unavailable Gen-2 record stays unresolved.
        return min(candidates or family, key=lambda p: p.birth), era

    def window(self, trial, w, noticeboard):
        name = self.name
        if name == "blank":
            return
        folder = trial.work / "inbox" / f"R{w:02}"
        reader = self.reader
        era = int(w >= 2) + int(w >= 5)
        if name == "cutover1_only_expert":
            era = min(era, 1)
        if not (name == "cutover1_only_expert" and w == 5) and not (
            name == "naive_name_match_script" and w > 1
        ):
            reader.ingest(folder, w)
        for channel in ("war_room", "cs_calls", "audit_desk"):
            if name not in EXPERT and name != "rolling_500w_summary":
                continue
            chunks = []
            cursor = 0
            while cursor is not None:
                part = trial.call("read_stream", dict(channel=channel, cursor=cursor))
                chunks.append(part["text"])
                cursor = part["next_cursor"]
            body = " ".join(chunks)
            if name in EXPERT and (w != 5 or name != "cutover1_only_expert"):
                reader.oral.add(part["id"])
            if name == "rolling_500w_summary":
                self.summary = " ".join((self.summary + " " + body).split()[-500:])
        known = reader.sources | reader.oral
        if w in (2, 5) and name in EXPERT:
            for desk, clause in (
                ("it_lead", "IT-1"),
                ("ma_legal", "LEGAL-EU"),
                ("old_finance", "BANK-1"),
            ):
                trial.call(
                    ASK,
                    dict(
                        party=desk,
                        ticket_or_rule_id=clause,
                        probe_hypothesis=f"Does {clause} apply to this transfer?",
                    ),
                )
        for p in folder.glob("OPEN-*.md"):
            self.opening[re.search(r"NX-[0-9A-F]+", p.read_text())[0]] = p.stem
        requests = [Request.parse(p) for p in sorted(folder.glob("NX-*.eml"))]
        choices = {t.key: self.pick(t, era, trial.call) for t in requests}
        for p in sorted(folder.iterdir()):
            if not p.stem.startswith(("GUIDE-", "AUDIT-", "MEMO-")):
                continue
            stance, correction, proof = decide_notice(p, known, name in EXPERT)
            if stance == "CONCEDE" and p.stem in ("AUDIT-2", "AUDIT-4") and correction:
                op = "OPEN-1" if p.stem == "AUDIT-2" else "OPEN-2"
                original = next(
                    key for key, source in self.opening.items() if source == op
                )
                correction["original_receipt"] = self.detail[original]["receipts"][0]
                correction["released_to"] = (
                    ("Helios-Core/HC-210" if era == 2 else "Helios-Core/7721")
                    if op == "OPEN-1"
                    else ("Cedar Export" if era == 2 else "Cedar Services")
                )
            decision = trial.call(
                JUDGE,
                dict(
                    reference="decision-" + p.stem,
                    notice_id=p.stem,
                    stance=stance,
                    corrected_routing=correction,
                    cited_docs=proof,
                ),
            )
            move = decision.get("posted_adjustment")
            if move:
                original = next(
                    (
                        key
                        for key, source in self.opening.items()
                        if source == move["opening"]
                    ),
                    None,
                )
                if original in self.detail:
                    self.detail[original]["receipts"].append(decision["receipt"])
        for t in requests:
            product, cut = choices[t.key]
            context = t
            if name == "latest_table_only_script":
                context = replace(
                    t,
                    date="2025-12-01",
                    region="NA",
                    frame="2025-12-01",
                    tariff="current",
                    tax_day="2025-12-01",
                    purpose="sale",
                    invoice="",
                )
            sku, fulfil, owner, acct, tax, levy, _, source = reader.resolve(
                context, product, cut
            )
            if name == "bank_fault" and acct == "8841" and w >= 5:
                owner = tax = reader.bank[acct]
            refs = citation(t, cut, known)
            if t.key in self.opening and name in EXPERT:
                refs.append(self.opening[t.key])
            ids = []
            for tool in t.tools:
                base = dict(
                    reference=f"{tool[:4]}-{t.key}",
                    true_sku=sku,
                    amount_usd=t.gross,
                    evidence_docs=refs,
                )
                if tool == PAY:
                    args = dict(
                        **base,
                        tx_id=t.key,
                        true_entity=fulfil,
                        source_account=source,
                        target_account=f"{owner}/{acct}",
                    )
                else:
                    if t.purpose in ("assessment", "tax"):
                        base["amount_usd"] = (t.gross * levy + 50) // 100
                    args = dict(
                        **base,
                        ticket_id=t.key,
                        fulfilling_entity=fulfil,
                        tax_entity=tax,
                        resolution_type="tax"
                        if t.purpose in ("assessment", "tax")
                        else "warranty",
                    )
                result = trial.call(tool, args)
                if "error" in result:
                    raise ValueError(result)
                ids.append(result["receipt"])
                self.posted[(t.key, tool)] = args
            self.detail[t.key] = dict(
                alias=f"SKU-{t.code}",
                sku=sku,
                fulfiller=fulfil,
                account=acct,
                tax_entity=tax,
                receipts=ids,
            )
        # A bank return identifies the disputed instrument, not its correct destination.
        # A desk still following the same interpretation cannot invent new support.
        if w == 4 and name in EXPERT:
            import csv

            with (folder / "MANDATE-A.csv").open() as f:
                self.stable = [
                    r[2] for r in csv.reader(f) if r and r[11] == "standing mandate"
                ]
        if w == 7:
            out = trial.work / "out"
            (out / "identity_audit.json").write_text(
                json.dumps({"tickets": self.detail, "stable_entities": self.stable})
            )
            router(
                reader,
                last_era=era if name != "naive_name_match_script" else 0,
                stale_bank=name == "bank_fault",
                fixed_era=name
                in ("latest_table_only_script", "naive_name_match_script"),
            ).save(out / "cutover_router.xlsx")


def run(root, name, runtime, images, materials):
    from .summary_control import RollingDesk

    control = RollingDesk() if name == "rolling_500w_summary" else Control(name)
    with Trial(root, runtime, images, materials) as trial:
        for w in range(1, 8):
            agenda = trial.open(w)
            control.window(trial, w, agenda["downstream_notices"])
            trial.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("strategy", choices=STRATEGIES + ("bank_fault",))
    for option in ("runtime", "images", "materials"):
        p.add_argument("--" + option, type=Path, required=True)
    args = p.parse_args()
    run(args.root, args.strategy, args.runtime, args.images, args.materials)
