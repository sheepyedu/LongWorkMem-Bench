import unittest
from tasks.w9.economy import replay
from tasks.w9.walkthroughs import extract
from tasks.w9.materials import plan, narrative


class SourceEvidence(unittest.TestCase):
    def test_cohort_letter_matches_actual_bundle_rows(self):
        rows = [
            r
            for r in extract("sales_contracts_bom", "Line_A")
            if r["segment"] == "enterprise-new"
        ]
        for r in rows:
            self.assertTrue(
                0.3499 <= 1 - r["software_renewal"] / r["service_bundle"] <= 0.4001
            )
        self.assertEqual(
            sum(r["allocated_cost"] - r["service_cost"] for r in rows), 6_200_000
        )
        self.assertEqual(
            sum(r["service_bundle"] - r["software_renewal"] for r in rows), 11_000_000
        )

    def test_opening_november_cash_precedes_the_mandate(self):
        history = [
            dict(
                tool="allocate_budget",
                turn=t,
                args={"alloc_A": 0, "alloc_B": 20_000_000, "alloc_C": 0, "alloc_D": 0},
            )
            for t in (2, 4, 6)
        ]
        opened = replay(history, 23, pre_mandate=True)[1][23]
        closed = replay(history, 23)[1][23]
        self.assertGreater(opened["cash"], 13_000_000)
        self.assertEqual(opened["restricted_deposit"], 0)
        self.assertEqual(opened["cash"], closed["cash"] + closed["restricted_deposit"])
        for a in plan():
            if a["turn"] == 8 and (
                a["key"] == "register" or a["key"] == "cash_advice" and a["index"] == 23
            ):
                for h in history:
                    h["receipt"] = str(h["turn"])
                self.assertIn(f"{opened['cash']:,}", narrative(a, history))
        keep = dict(
            tool="restructure_portfolio",
            turn=8,
            args=dict(
                expand_line="Line_D",
                shrink_line="Line_A",
                covenant_reserve_usd=opened["cash"],
            ),
        )
        actual = replay([*history, keep])[1]
        self.assertEqual(actual[23]["cash"], opened["cash"])
        self.assertEqual(actual[23]["restricted_deposit"], 0)
