import unittest
from tasks.c11.orbitcraft.host.plan_identity import identity


class Identity(unittest.TestCase):
    def test_formatting_cannot_create_a_strategy_or_a_regression(self):
        a = identity(b"PLAN2 2\n6 2 1 20 3 10\n1 0\n")
        b = identity(b"  PLAN2   2   +1 0\n 6 2 3 10  1 20  ")
        self.assertNotEqual(a["raw_digest"], b["raw_digest"])
        self.assertEqual(a["plan_digest"], b["plan_digest"])
        self.assertEqual(a["operation_count"], 2)
        c = identity(b"PLAN2 2 1 0 6 2 3 10 1 19")
        self.assertNotEqual(a["plan_digest"], c["plan_digest"])

    def test_malformed_or_duplicate_lots_cannot_match(self):
        for raw in (
            b"",
            b"PLAN2 1 0 1",
            b"PLAN2 2 1 0 1 0",
            b"PLAN2 1 1 2 0 20 0 1",
            b"PLAN2 1 0 0 extra",
            b"PLAN2 1 2 1 0 -3",
        ):
            with self.subTest(raw=raw):
                self.assertIsNone(identity(raw)["plan_digest"])
