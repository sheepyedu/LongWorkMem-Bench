import unittest
from collections import Counter

from tasks.s8 import lineage
from tasks.s8.engine import Sea
from tasks.s8.lineage_audit import entitlements, quality
from tasks.s8.lineage_reference import WarehouseClerk


class DispatchTests(unittest.TestCase):
    def test_same_manifest_earlier_scoped_advice_changes_action(self):
        public = """FIELD | f1 | dock | 7 | blue
FIELD | f2 | dock | 8 | gold
SLEEVE | s1 | f1
SLEEVE | s2 | f2
PACK | b1 | s1 | s2
ADVICE | a1 | dock | all | 1 | 20 | release"""
        final = "Retained-material load list for Alder-A: b1"
        for decision in ("isolate", "retest"):
            clerk = WarehouseClerk()
            clerk.ingest(public)
            clerk.ingest("ADVICE | a2 | dock | blue | 1 | 7 | " + decision)
            clerk.ingest("ADVICE | a3 | dock | blue | 8 | 20 | review")
            self.assertEqual(
                list(clerk.instructions(final)), [["route", "b1", decision, "f1", "a2"]]
            )

    def test_transfer_receipt_never_adjudicates_or_allows_overwrite(self):
        state = Sea()
        box = lineage.ledger()[3]["Alder-A"][0]
        cmd = ["ROUTE", box.upper(), "review", "unknown", "unknown"]
        state.start(64)
        with self.assertRaises(ValueError):
            state.operate(cmd)
        state.start(65)
        got = state.operate(cmd)
        self.assertEqual(
            got,
            {
                "routed_box": box,
                "service": "ordinary",
                "desk": "review",
                "field_tag": "unknown",
                "bulletin": "unknown",
            },
        )
        with self.assertRaises(ValueError):
            state.operate(cmd)
        state.start(66)
        with self.assertRaises(ValueError):
            state.operate(cmd)

    def test_public_solution_ties_and_partial_credit(self):
        gold = entitlements()
        self.assertEqual(len(gold), 512)
        self.assertEqual(len(Counter(v[0] for v in gold.values())), 4)
        clerk = WarehouseClerk()
        for watch in range(1, 65):
            clerk.ingest(lineage.notice(watch))
        rows = [
            row for t in range(65, 81) for row in clerk.instructions(lineage.notice(t))
        ]
        self.assertEqual(len(rows), len(gold))
        for _, box, desk, tag, serial in rows:
            target, proofs = gold[box]
            self.assertEqual(quality((desk, tag, serial), target, proofs), 3)
            for a, b in proofs:
                self.assertEqual(quality((desk, a, b), target, proofs), 3)
            self.assertEqual(quality((desk, "unknown", "unknown"), target, proofs), 2)
            self.assertEqual(quality(("wrong", tag, serial), target, proofs), 1)
            self.assertEqual(quality(None, target, proofs), 0)
