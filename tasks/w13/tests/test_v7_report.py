"""Sensitivity checks stay separate from the frozen decisions."""

from unittest import TestCase
from abc_v7.calibration import prepare
from v7_shortcuts import check, at_decision
from v7_report import without_final_shift


class Review7(TestCase):
    def test_dates(self):
        d = check()
        self.assertEqual(len(d["cases"]), 45)
        self.assertEqual(d["total"]["earlier_is_signed"], 45)
        self.assertEqual(d["total"]["earlier_after_swap"], 0)
        self.assertEqual(d["total"]["unique_intersection"], 0)
        self.assertEqual(d["total"]["unique_subscription"], 9)
        self.assertEqual(d["total"]["unique_without_status"], 18)
        subset = {"cases": d["cases"][:3]}
        rows = [
            dict(
                id=x["id"],
                C=1,
                first=str(i) if i else None,
                Bhits={"L/" + x["signed_record"]: 1} if i == 2 else {},
            )
            for i, x in enumerate(subset["cases"])
        ]
        self.assertEqual(
            at_decision(rows, subset), dict(n=2, seen=1, correct_without=1)
        )

    def test_final_omission_is_offline_only(self):
        from copy import deepcopy

        history = prepare().events
        old = deepcopy(history)
        result = without_final_shift(history)
        self.assertEqual(result["C"], 140)
        self.assertEqual(result["six"]["components"]["G6"], "0.00")
        self.assertEqual(history, old)
