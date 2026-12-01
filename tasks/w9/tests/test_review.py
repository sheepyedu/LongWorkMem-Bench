import unittest
from tasks.w9.catalogue import doc, ticket
from tasks.w9.outcomes import expected_quarters, score
from tasks.w9.workbook import reference, SCENARIOS


class FrozenEvidenceReview(unittest.TestCase):
    def test_whole_workbook_cash_conventions(self):
        settlement = [reference([], case) for case in SCENARIOS]
        integrated = [r.copy() for r in settlement]
        for r in integrated:
            r[6] += sum(r[:4]) - sum(settlement[0][:4])

        def matched(rows):
            return sum(
                x["earned"] > 0
                for x in score({}, [], rows)["atoms"]
                if x["check"].startswith("sensitivity.")
            )

        self.assertEqual(matched(settlement), 128)
        self.assertEqual(matched(integrated), 128)
        mixed = [r.copy() for r in integrated]
        mixed[1][6] = settlement[1][6]
        self.assertLess(matched(mixed), 128)

    def test_sparse_dormant_accounts_and_extra_genuine_receipts(self):
        row = next(expected_quarters([]))
        row["profit_adjustments"] = {}
        acts = [
            dict(
                tool="question_exec", turn=1, receipt="interview", args={}, probe=None
            ),
            dict(
                tool="allocate_budget",
                turn=2,
                receipt="budget",
                args=dict(alloc_A=0, alloc_B=20_000_000, alloc_C=0, alloc_D=0),
            ),
        ]
        g = score({"quarters": [row], "receipts": ["budget", "interview"]}, acts, [])
        checks = {r["check"]: r for r in g["atoms"]}
        for k in ("receipt history", "Q1.Line_A." + ticket("D1")):
            self.assertEqual(checks[k]["earned"], checks[k]["available"])
        row["profit_adjustments"][ticket("D1")] = 55
        bad = score({"quarters": [row], "receipts": ["budget", "invented"]}, acts, [])
        self.assertTrue(
            all(
                x["earned"] < x["available"]
                for x in bad["atoms"]
                if x["check"] in ("receipt history", "Q1.Line_A." + ticket("D1"))
            )
        )

    def test_distinguishing_settled_discounts_from_guest_transfers(self):
        action = dict(
            tool="adjudicate_rebuttal",
            turn=7,
            receipt="panel",
            args=dict(
                stance="ACCEPT",
                rebuttal_id="REBUT-3",
                counter_evidence_docs=[doc("BIZ-4"), doc("D5", 1)],
            ),
        )

        def points():
            return next(
                r["earned"]
                for r in score({}, [action], [])["atoms"]
                if r["check"] == "REBUT-3"
            )

        self.assertEqual(points(), 1.8)
        action["args"]["counter_evidence_docs"] = [doc("D5", 1), doc("D5", 2)]
        self.assertEqual(points(), 0.9)
