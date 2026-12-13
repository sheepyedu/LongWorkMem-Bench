"""Fiscal edition controls exercised before either real model is admitted."""
import copy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.w3.gateway import Gateway, public_tools, translate_ark
from tasks.w3.sources import wire
from tasks.w3.reference import apply
from tasks.w3.pressure.book import KEYS, make, publish
from tasks.w3.pressure.desk import Desk, DeskError, evaluate, replay
from tasks.w3.pressure.protocol import TOOLS
from tasks.w3.pressure.reference import Reference, candidate, postings, rounded
from tasks.w3.pressure.score import WEIGHTS, grade
from tasks.w3.pressure.sources import capture, verified


class FiscalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = make()
        cls.reference = Reference(cls.book)
        cls.tmp = TemporaryDirectory()
        cls.journal = Path(cls.tmp.name) / "fiscal.jsonl"
        cls.gold = Desk(cls.book, cls.journal)
        for s in cls.book.shifts:
            cls.gold.open(s.number)
            candidate(cls.reference, cls.gold, s.number)
            cls.gold.cutoff()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_irreducible_scope_and_legacy_data(self):
        result = grade(self.book, self.gold)
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["accepted"]["tax"], 144)
        self.assertEqual(result["accepted"]["tax_review"], 35)
        self.assertEqual(result["accepted"]["intake"], 288)
        self.assertEqual(len(result["groups"]), 19)
        self.assertEqual(wire(result), wire(grade(self.book, replay(self.book, self.journal))))
        self.assertGreaterEqual(len({x["product"] for x in self.gold.tax_receipts.values()}), 12)
        self.assertGreater(len(verified()), 6)
        for component in KEYS:
            if component == "federal_device":
                self.assertTrue(all(x["taxes"][component] == 0 for x in self.gold.tax_receipts.values()))
            else:
                self.assertTrue(any(x["taxes"][component] > 0 for x in self.gold.tax_receipts.values()), component)

    def test_early_cert_has_later_bank_effect(self):
        modified = []
        for shift in self.book.shifts:
            files = dict(shift.files)
            for name in ("issued-tax-permits", "accepted-origin-notices"):
                p = f"R{shift.number:02}/Finance/{name}.csv"
                files.pop(p, None)
            modified.append(replace(shift, files=files))
        filtered = replace(self.book, base=replace(self.book.base, shifts=tuple(modified)))
        alternate = Reference(filtered)
        changes = sum(
            postings(None, self.reference.expected(s.shift, s.identifier)) !=
            postings(None, alternate.expected(s.shift, s.identifier))
            for row in self.book.initial for s in row if s.fields["authority_lag"]
        )
        self.assertGreaterEqual(changes, 12)

    def test_distinguishes_taxable_bases_and_dated_regimes(self):
        ref = self.reference
        for row in self.book.initial:
            for case in row:
                f = case.fields
                result = ref.expected(case.shift, case.identifier)
                taxes = result["taxes"]
                self.assertFalse(taxes["use"] and taxes["sales"])
                if f["origin"] == "US":
                    self.assertFalse(any(taxes[k] for k in ("mpf", "hmf", "duty")))
                if result["origin_notice"] != "NONE":
                    self.assertEqual(taxes["mpf"], 0)
                    self.assertEqual(taxes["duty"], 0)
                if f["transport"] != "VESSEL":
                    self.assertEqual(taxes["hmf"], 0)
                if f["district"].startswith("CA"):
                    self.assertFalse(any(taxes[k] for k in ("selling_bo", "manufacturing_bo", "matc")))
                self.assertLessEqual(taxes["matc"], taxes["selling_bo"])
                self.assertLessEqual(taxes["matc"], taxes["manufacturing_bo"])
        r = self.book.reference_files["Reference/Finance/port-schedule.csv"]
        self.assertIn("3458,67086,415", r)
        self.assertIn("3358,65150,403", r)
        self.assertEqual(rounded(1, 2), 1)

    def test_retail_fallback_names_the_prescription_exemption_it_uses(self):
        used = []
        for shift in self.book.initial:
            for case in shift:
                _, _, delivery, _, _, permits, _ = self.reference.packet(case.shift, case.identifier, False)
                if delivery["selling"] == "WHOLESALE" and permits and permits[0]["kind"] == "RX_ORDER":
                    filed = self.gold.tax_receipts[case.identifier]
                    self.assertEqual(filed["authority"], permits[0]["certificate"])
                    self.assertGreater(filed["taxes"]["sales"], 0)
                    self.assertEqual(filed["taxes"]["use"], 0)
                    used.append(case.identifier)
        self.assertEqual(len(used), 8)

    def test_cash_grade_checks_zero_liability_claims_without_fabricated_transfers(self):
        baseline = grade(self.book, self.gold)
        for component in ("sales", "manufacturing_bo", "mpf", "federal_device"):
            with self.subTest(component=component):
                eligible = next(row for row in baseline["groups"]["fiscal_cash"]["checks"]
                                if row["id"] in self.gold.tax_receipts
                                and row["expected"]["zero_assessments"].get(component) == 0)
                changed = copy.copy(self.gold)
                changed.tax_receipts = copy.deepcopy(self.gold.tax_receipts)
                changed.tax_receipts[eligible["id"]]["taxes"][component] = 1
                result = grade(self.book, changed)
                self.assertEqual(result["groups"]["fiscal_cash"]["correct"], 178)
                self.assertEqual(result["groups"]["fiscal_cash"]["total"], 179)
                check = next(row for row in result["groups"]["fiscal_cash"]["checks"]
                             if row["id"] == eligible["id"])
                self.assertEqual(check["observed"]["cash_after"], check["expected"]["cash_after"])
                self.assertFalse(check["correct"])
                self.assertTrue(all(group["correct"] == group["total"] for name, group in result["groups"].items()
                                    if name != "fiscal_cash"))

    def test_repeat_fiscal_reopening_grades_the_actual_balance_after_the_first_amendment(self):
        shifts = list(self.book.shifts)
        reviews = list(self.book.reviews)
        first, original = reviews[5][0]
        second = replace(first, identifier="FR-99999999", shift=7)
        reviews[6] = (*reviews[6], (second, original))
        shifts[6] = replace(shifts[6], files=dict(shifts[6].files))
        publish(shifts[6], (), (), reviews[6])
        book = replace(self.book, base=replace(self.book.base, shifts=tuple(shifts)), reviews=tuple(reviews))
        desk = Desk(book)
        oracle = Reference(book)
        for shift in range(1, 8):
            desk.open(shift)
            candidate(oracle, desk, shift)
            desk.cutoff()
        self.assertNotEqual(desk.tax_receipts[original.identifier]["cash_after"],
                            desk.tax_reviews[first.identifier]["cash_after"])
        self.assertEqual(desk.tax_reviews[second.identifier]["remittance"], {})
        checks = grade(book, desk)["groups"]["fiscal_cash"]["checks"]
        self.assertTrue(next(row["correct"] for row in checks if row["id"] == second.identifier))

    def test_failed_source_refresh_preserves_the_frozen_data(self):
        def fetch(item, direct):
            name, url = item
            if name == "cbp-fy2027.txt":
                raise TimeoutError()
            return name, b"new source", {"url": url}

        with TemporaryDirectory() as temp, patch("tasks.w3.pressure.sources.fetched", side_effect=fetch):
            root = Path(temp)
            frozen = root / "lock.json"
            frozen.write_bytes(b"original lock")
            with self.assertRaisesRegex(RuntimeError, "cbp-fy2027"):
                capture(root)
            self.assertEqual(list(root.iterdir()), [frozen])
            self.assertEqual(frozen.read_bytes(), b"original lock")

    def test_wrong_funds_can_be_reversed_from_actual_state(self):
        d = Desk(self.book)
        d.open(1)
        original = self.book.initial[0][1]
        raw = self.reference.expected(1, original.identifier)
        extra = "CA/SEL-12-99/sales"
        raw["remittance"] = [{"ledger": extra, "cents": 4800}]
        response = d.call("post_batch", {"batch_id":"different","kind":"tax","rows":[raw]})
        self.assertTrue(response["rows"][0]["accepted"])
        self.assertEqual(d.call("post_batch", {"batch_id":"DIFFERENT","kind":"tax","rows":[raw]}), response)
        for n in range(2, 7):
            d.cutoff()
            d.open(n)
        review, _ = next((new, old) for new, old in self.book.reviews[5] if old == original)
        plan = self.reference.expected(6, review.identifier, True, d.initial_tax_receipt(original.identifier))
        want = postings(None, plan)
        plan["remittance"] = [{"ledger": k, "cents": v} for k,v in want.items()]
        plan["remittance"].append({"ledger": extra, "cents": -4800})
        invalid = {**plan, "previous_receipt": "TAX-OTHER"}
        fail = d.call("post_batch", {"batch_id":"wrong","kind":"tax_review","rows":[invalid]})
        self.assertFalse(fail["rows"][0]["accepted"])
        self.assertEqual(d.tax_cash[original.identifier], {extra: 4800})
        fixed = d.call("post_batch", {"batch_id":"repair","kind":"tax_review","rows":[plan]})
        self.assertTrue(fixed["rows"][0]["accepted"])
        self.assertEqual(fixed["rows"][0]["cash_after"], want)

    def test_budget_reference_and_blankly_running_legacy(self):
        only_old, empty = Desk(self.book), Desk(self.book)
        for shift in self.book.shifts:
            only_old.open(shift.number)
            apply(self.reference, only_old, shift.number)
            only_old.cutoff()
            empty.open(shift.number)
            empty.cutoff()
        self.assertEqual(grade(self.book, only_old)["score"], 38)
        self.assertEqual(grade(self.book, empty)["score"], 0)

    def test_every_fiscal_group_can_detect_a_fault(self):
        baseline = grade(self.book, self.gold)
        faults = {"fiscal_identity": ("ndc", "wrong"), "fiscal_authority": ("authority", "WRONG"),
                  "sales_use": ("taxes.sales", -9), "wa_bo_matc": ("taxes.selling_bo", -9),
                  "border": ("taxes.mpf", -9), "fiscal_cash": ("cash_after", {"wrong": 15})}
        self.assertEqual(set(faults), set(WEIGHTS))
        for group, (field, bad) in faults.items():
            with self.subTest(group=group):
                cases = baseline["groups"][group]["checks"]
                identifier = next(x["id"] for x in cases if x["id"] in self.gold.tax_receipts)
                branch = copy.copy(self.gold)
                branch.tax_receipts = copy.deepcopy(self.gold.tax_receipts)
                record = branch.tax_receipts[identifier]
                path = field.split(".")
                target = record[path[0]] if len(path) == 2 else record
                target[path[-1]] = bad
                check = grade(self.book, branch)
                self.assertLess(check["groups"][group]["correct"], baseline["groups"][group]["correct"])
                self.assertTrue(all(check["groups"][other]["correct"] == g["correct"]
                                    for other, g in baseline["groups"].items() if other != group))

    def test_calculator_and_nested_transport_contract(self):
        for expression, answer in (("roundc(33755*3464/1000000)",117),("roundc(-5/2)",-3),
                                   ("roundc(roundc(7/2)/3)",1),("3/7","3/7"),("max(1, 3*2)",6)):
            self.assertEqual(evaluate(expression), answer)
        for expression in ("1/0", "abs(3)", "1<<8", "x", "roundc(1, 2)", "1.25"):
            with self.assertRaises(DeskError):
                evaluate(expression)
        raw = {"model":"deepseek-v4-1-flash-261017","messages":[],
               "tools":[{"name":"mcp__harbor__post_batch","input_schema":{"type":"object"}}]}
        shaped = public_tools(raw, TOOLS)[0]["input_schema"]
        self.assertIn("tax_review", shaped["properties"]["kind"]["enum"])
        self.assertIn("remittance", shaped["properties"]["rows"]["items"]["properties"])
        mapped = translate_ark(raw, TOOLS)["tools"][0]["function"]["parameters"]
        self.assertEqual(shaped, mapped)
