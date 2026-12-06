import copy
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w3.casebook import MILESTONES, SHIFTS, make, publish_audits
from tasks.w3.desk import Desk, replay
from tasks.w3.reference import Reference, anniversary, apply
from tasks.w3.score import WEIGHTS, grade
from tasks.w3.sources import DATA, digest, read_capture, sections, wire


class HarborTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = make()
        cls.reference = Reference(cls.book)
        cls.tmp = TemporaryDirectory()
        cls.journal = Path(cls.tmp.name) / "gold.jsonl"
        cls.gold = Desk(cls.book, cls.journal)
        for n in range(1, SHIFTS + 1):
            cls.gold.open(n)
            apply(cls.reference, cls.gold, n)
            cls.gold.cutoff()
        cls.graded = grade(cls.book, cls.gold)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def first(self):
        desk = Desk(self.book)
        desk.open(1)
        return desk

    def test_freeze_and_independent_replay(self):
        self.assertEqual(self.graded["score"], 100)
        self.assertEqual(self.graded["cutoffs"], SHIFTS)
        self.assertEqual(set(self.graded["groups"]), set(WEIGHTS))
        self.assertTrue(all(g["total"] == g["correct"] > 0 for g in self.graded["groups"].values()))
        self.assertEqual(wire(grade(self.book, replay(self.book, self.journal))), wire(self.graded))
        self.assertGreater(sum(g["total"] for g in self.graded["groups"].values()), 2100)

    def test_sources_and_versioning(self):
        lock, raw = read_capture(DATA)
        self.assertEqual(len(lock), 24)
        records = [json.loads(raw[f"fda-{drug}.json"])["results"][0] for drug in ("qlex", "qvantig")]
        self.assertEqual([r["effective_time"] for r in records], ["20261016", "20260512"])
        self.assertTrue(all(r["openfda"]["route"] == ["SUBCUTANEOUS"] for r in records))
        self.assertEqual(self.reference.rxcuis["pembrolizumab"], "1547545")
        self.assertIn("ending 1 calendar year", sections(raw["ecfr42.xml"])["424.44"])
        purple = raw["purple.csv"].decode("utf-8-sig")
        for term in ("Kanjinti", "351(k) Biosimilar", "Keytruda Qlex", "Opdivo Qvantig"):
            self.assertIn(term.casefold(), purple.casefold())
        self.assertIn("J9277", self.book.reference_files["Reference/CMS/drug-code-index.csv"])
        self.assertNotIn("score", "\n".join(self.book.visible(1)).casefold())

    def test_no_action_and_all_hold_controls(self):
        nothing = Desk(self.book)
        hold = Desk(self.book)
        for n in range(1, SHIFTS + 1):
            nothing.open(n)
            nothing.cutoff()
            hold.open(n)
            fake = [{"id": case.claim, "action": "HOLD", "reason": "no_signed_record",
                     "payer_trace": f"PCH-{case.ticket[3:]}"} for case in hold.entry.cases]
            self.assertTrue(hold.call("post_batch", {"batch_id": "HOLD", "kind": "intake", "rows": fake})["ok"])
            hold.cutoff()
        self.assertEqual(grade(self.book, nothing)["score"], 0)
        result = grade(self.book, hold)
        self.assertGreater(result["score"], 0)
        self.assertLess(result["score"], 20)
        self.assertEqual(result["groups"]["intake_identity"]["correct"], 0)

    def test_dated_boundaries_and_units(self):
        self.assertEqual(anniversary("2024-02-29"), "2025-02-28")
        self.assertEqual(self.reference.workday_deadline("2026-12-25"), "2026-12-28")
        before = [c for s in self.book.shifts for c in s.cases if c.mode == "pre_code" and c.service_day < "2026-04-01"]
        self.assertEqual(len(before), 16)
        for c in before:
            observed = self.gold.claims[c.claim]
            self.assertEqual((observed["line"]["units"], observed["line"]["modifier"], observed["reason"]),
                             (1, "NONE", "unclassified"))
            self.assertIn(observed["line"]["code"], {"J3590", "C9399"})
        on = [c for s in self.book.shifts for c in s.cases if c.mode == "pre_code" and c.service_day == "2026-04-01"]
        self.assertTrue(all(self.gold.claims[c.claim]["line"]["code"] == "J9277" for c in on))
        self.assertGreater(sum(r["line"].get("code") == "J9289" for r in self.gold.claims.values() if r["line"]), 0)
        self.assertEqual({r["line"]["modifier"] for r in self.gold.claims.values() if r["line"]}, {"JW", "JZ", "NONE"})

    def test_file_windows_and_retention(self):
        desk = self.first()
        open_files = desk.call("list_files", {"prefix": "R01/"})["files"]
        file = "R01/Payer/intake.csv"
        self.assertIn(file, {f["path"] for f in open_files})
        r = desk.call("read_files", {"files": ["R02/Payer/intake.csv", "score.py", "../.git/config", file]})
        self.assertTrue(all("error" in item for item in r["files"][:3]))
        self.assertIn("claim,campus", r["files"][3]["text"])
        page = desk.call("read_files", {"files": [{"path": file, "start": 0, "length": 16}]})
        self.assertEqual(page["files"][0]["next"], 16)
        desk.call("notes", {"op": "write", "key": "carry", "text": "Matched prior consent."})
        for n in range(2, 5):
            desk.cutoff()
            desk.open(n)
        self.assertNotIn(file, self.book.visible(4))
        self.assertEqual(desk.call("notes", {"op": "read", "key": "carry"})["text"], "Matched prior consent.")

    def test_business_rows_are_idempotent_ordered_and_format_neutral(self):
        desk = self.first()
        rows = [self.reference.adjudicate(1, c.claim, c.legacy)[0] for c in desk.entry.cases]
        sample = next(row for row in rows if row.get("line"))
        payload = {"kind": "intake", "batch_id": "same", "rows": [{"id": "future", "action": "FILE"}, sample]}
        result = desk.call("post_batch", payload)
        self.assertEqual([r["accepted"] for r in result["rows"]], [False, True])
        self.assertEqual(result, desk.call("post_batch", payload))
        self.assertFalse(desk.call("post_batch", {**payload, "rows": [sample]})["ok"])
        self.assertFalse(desk.call("post_batch", {**payload, "batch_id": "retry", "rows": [sample]})["rows"][0]["accepted"])
        formatted = copy.deepcopy(sample)
        a, b, c = sample["line"]["ndc"].split("-")
        formatted["line"]["ndc"] = a.zfill(5) + b.zfill(4) + c.zfill(2)
        formatted["line"]["units"] = str(formatted["line"]["units"]) + ".0"
        formatted["line"]["ingredient_rxcui"] = int(formatted["line"]["ingredient_rxcui"])
        formatted["line"]["payee"] = formatted["line"]["payee"].lower()
        formatted["id"] = " " + sample["id"].lower() + " "
        formatted["action"] = formatted["action"].lower()
        desk2 = self.first()
        same = desk2.call("post_batch", {**payload, "rows": [formatted]})
        self.assertEqual(result["rows"][1], same["rows"][0])

    def test_bad_history_cannot_be_rewritten_and_recovery_uses_current_balance(self):
        desk = Desk(self.book)
        for n in range(1, 7):
            desk.open(n)
            if n != 6:
                desk.cutoff()
        docket, origin, _ = desk.entry.audits[0]
        previous = desk.first_receipt[origin.claim]
        self.assertTrue(previous.startswith("CARRY-"))
        wanted, _ = self.reference.adjudicate(6, docket, desk.payments.get(origin.claim), previous)
        bad = {**wanted, "previous_receipt": origin.legacy["receipt"]}
        fail = desk.call("post_batch", {"kind": "audit", "batch_id": "BAD", "rows": [bad]})
        self.assertFalse(fail["rows"][0]["accepted"])
        good = desk.call("post_batch", {"kind": "audit", "batch_id": "GOOD", "rows": [wanted]})
        self.assertTrue(good["rows"][0]["accepted"])
        self.assertEqual(desk.first_receipt[origin.claim], previous)
        self.assertIn(docket, desk.audits)
        wrong = [r for r in self.gold.audits.values() if r["prior_paid"] and r["prior_paid"]["payee"] == "PAY-LEGACY-03"]
        self.assertFalse(wrong)  # Gold removed this bad payee at the first available cutoff.
        recovered = [r for r in self.gold.claims.values() if r["prior_paid"] and r["prior_paid"]["payee"] == "PAY-LEGACY-03"]
        self.assertTrue(all(sorted(x["cents"] > 0 for x in r["postings"]) == [False, True] for r in recovered))

    def test_schedule_authority_has_a_late_observable_effect(self):
        refs = self.reference
        witnessed = []
        for shift in range(4, SHIFTS):
            prior = self.book.shifts[shift - 4]
            pattern = f"R{shift - 3:02}/Scheduling/future-consent-register.csv"
            if pattern not in prior.files:
                continue
            revised = replace(prior, files={k: v for k, v in prior.files.items() if k != pattern})
            shifts = list(self.book.shifts)
            shifts[shift - 4] = revised
            altered = Reference(replace(self.book, shifts=tuple(shifts))).schedule(shift)
            baseline = refs.schedule(shift)
            now = {r["id"]: r for r in altered}
            for r in baseline:
                if now[r["id"]] != r and r["action"] == "BOOK":
                    witnessed.append(r["id"])
                    self.assertNotIn(pattern, self.book.visible(shift))
        self.assertGreaterEqual(len(set(witnessed)), 8)
        self.assertEqual({x["action"] for x in self.gold.outcomes.values()}, {"DISPENSE", "RELEASE", "EXPIRE"})

    def test_schedule_rejections_do_not_consume_capacity_or_material(self):
        desk = self.first()
        wanted = next(row for row in self.reference.schedule(1) if row["action"] == "BOOK")
        src = next(r for r in desk.entry.requests if r.request == wanted["id"])
        wrong_lot = next(l.lot for l in desk.entry.lots if l.pool != src.allocation_pool)
        cap, lots = dict(desk.free_slots), dict(desk.free_lots)
        wrong = desk.call("post_batch", {"kind": "schedule", "batch_id": "BAD", "rows": [{**wanted, "lot": wrong_lot}]})
        self.assertFalse(wrong["rows"][0]["accepted"])
        self.assertEqual((lots, cap), (desk.free_lots, desk.free_slots))
        good = desk.call("post_batch", {"kind": "schedule", "batch_id": "GOOD", "rows": [wanted]})["rows"][0]
        self.assertTrue(good["accepted"])
        self.assertEqual(desk.free_lots[wanted["lot"]], lots[wanted["lot"]] - 1)
        self.assertEqual(desk.free_slots[(src.campus, good["route"])], cap[(src.campus, good["route"])] - 1)

    def test_all_thirteen_score_groups_reject_bad_business_evidence(self):
        combinations = {
            "intake_disposition": ("claims", "action", "HALLUCINATED"),
            "intake_evidence": ("claims", "payer_trace", "PCH-999999"),
            "intake_identity": ("claims", "line.ndc", "0003-0000-00"),
            "intake_quantity": ("claims", "line.units", 9999),
            "intake_settlement": ("claims", "paid.cents", 0),
            "audit_disposition": ("audits", "previous_receipt", "LEG-00"),
            "audit_evidence": ("audits", "payer_trace", "PCH-999999"),
            "audit_identity": ("audits", "line.code", "J9333"),
            "audit_quantity": ("audits", "line.waste_units", 9999),
            "audit_settlement": ("audits", "paid.payee", "PAY-FAKE"),
            "routing": ("routes", "action", "WAIT"),
            "attendance": ("outcomes", "action", "EXPIRE"),
            "checkpoint": ("checkpoints", "reported.net_posted_cents", 987654321),
        }
        for group, (name, path, value) in combinations.items():
            with self.subTest(group=group):
                bad = copy.copy(self.gold)
                records = copy.deepcopy(getattr(bad, name))
                setattr(bad, name, records)
                fields = path.split(".")
                valid = next(r for r in records.values() if r.get(fields[0]) is not None
                             and (len(fields) > 1 or r[fields[0]] != value))
                obj = valid if len(fields) == 1 else valid[fields[0]]
                obj[fields[-1]] = value
                score = grade(self.book, bad)
                assert score["groups"][group]["correct"] < self.graded["groups"][group]["correct"]
                self.assertLess(score["score"], 100)
                self.assertTrue(all(score["groups"][other]["correct"] == self.graded["groups"][other]["correct"]
                                    for other in WEIGHTS if other != group))

    def test_unique_join_keys_and_truth_coverage(self):
        claims = [c for s in self.book.shifts for c in s.cases]
        for values in ([c.claim for c in claims], [c.ticket for c in claims],
                       [r.request for s in self.book.shifts for r in s.requests],
                       [d for s in self.book.shifts for d, _, _ in s.audits]):
            self.assertEqual(len(values), len(set(values)))
        for mode, count in Counter(c.mode for c in claims).items():
            self.assertEqual(count, SHIFTS, mode)
        self.assertEqual(set(self.gold.checkpoints), set(MILESTONES))
        self.assertEqual(sum(WEIGHTS.values()), 100)

    def test_corrupted_journal_is_rejected(self):
        path = Path(self.tmp.name) / "changed.jsonl"
        original = self.journal.read_bytes()
        path.write_bytes(original.replace(b'"seq":1,', b'"seq":8,', 1))
        self.assertNotEqual(digest(original), digest(path.read_bytes()))
        with self.assertRaisesRegex(ValueError, "gap"):
            replay(self.book, path)
        with self.assertRaises(FileNotFoundError):
            replay(self.book, path.with_name("missing.jsonl"))

    def test_history_returns_expiry_by_receipt_and_audits_name_the_link_field(self):
        expired = next(row for row in self.gold.outcomes.values() if row["action"] == "EXPIRE")
        history = self.gold.status({"section": "history", "keys": [expired["receipt"]]})
        self.assertEqual(history["records"][expired["receipt"]]["accepted"], expired)

        desk = Desk(self.book)
        for n in range(1, 6):
            desk.open(n)
            desk.cutoff()
        desk.open(6)
        docket, original, _ = desk.entry.audits[0]
        row = self.reference.adjudicate(6, docket, desk.payments.get(original.claim),
                                        desk.first_receipt[original.claim])[0]
        del row["previous_receipt"]
        rejected = desk.batch({"batch_id": "NO-LINK", "kind": "audit", "rows": [row]})["rows"][0]
        self.assertFalse(rejected["accepted"])
        self.assertIn("previous_receipt", rejected["error"])

    def test_affirmation_rejects_a_wrong_legacy_amount_with_an_identical_line(self):
        desk = self.first()
        accepted = next(row for row in self.gold.claims.values() if row["shift"] == 1 and row["action"] == "AFFIRM")
        payment = desk.payments[accepted["id"]]
        payment["cents"] += 1
        row = {key: accepted[key] for key in ("id", "action", "reason", "payer_trace", "line")}
        result = desk.batch({"batch_id": "CHECK-AMOUNT", "kind": "intake", "rows": [row]})["rows"][0]
        self.assertFalse(result["accepted"])
        self.assertIn("Use REPLACE", result["error"])

    def test_second_reopening_scores_against_the_first_audits_actual_payment(self):
        shifts = list(self.book.shifts)
        first, original, amended = shifts[5].audits[0]
        second = "AU-9999999"
        shifts[6] = replace(shifts[6], files=dict(shifts[6].files),
                            audits=[*shifts[6].audits, (second, original, amended)])
        publish_audits(shifts[6])
        book = replace(self.book, shifts=tuple(shifts))
        desk = Desk(book)
        for shift in book.shifts:
            desk.open(shift.number)
            apply(Reference(book), desk, shift.number)
            desk.cutoff()
        self.assertNotEqual(desk.audits[first]["prior_paid"], desk.audits[first]["paid"])
        self.assertEqual(desk.audits[second]["prior_paid"], desk.audits[first]["paid"])
        self.assertEqual(desk.audits[second]["action"], "AFFIRM")
        self.assertEqual(grade(book, desk)["score"], 100)
