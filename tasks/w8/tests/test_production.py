from decimal import Decimal
import unittest
from unittest.mock import patch
from tasks.w8.adjudication import assess
from tasks.w8.cases import at
from tasks.w8.grade import paired_authority, citation_comparison
from tasks.w8.production import order, production_log, liability, fraction, custody


class Production(unittest.TestCase):
    def test_prior_period_void_draft_and_shared_cost(self):
        e = at(8, 5)
        o = order(e)
        self.assertIsNotNone(o)
        original = liability(e)
        self.assertGreater(original, 0)

        def amended(s):
            raw = list(production_log(s))
            if s == e.shift - 1:
                group = o["pool"]
                ticket = next(r[2] for r in raw if r[0] == group and r[5] == "EXPORT")
                raw.append((group, s, ticket, 5, "DRAFT", "EXPORT", 100000))
            return raw

        with patch("tasks.w8.production.production_log", side_effect=amended):
            self.assertEqual(liability(e), original)

        def approved(s):
            raw = list(production_log(s))
            if s == e.shift - 1:
                group = o["pool"]
                ticket = next(r[2] for r in raw if r[0] == group and r[5] == "EXPORT")
                raw.append((group, s, ticket, 6, "POSTED", "DOMESTIC", 10000))
            return raw

        with patch("tasks.w8.production.production_log", side_effect=approved):
            self.assertLess(liability(e), original)
        self.assertEqual(fraction("Juniper retained", 197), Decimal("1"))
        self.assertEqual(fraction("Juniper retained", 198), Decimal(".40"))
        self.assertEqual(fraction("Juniper reserve", 205), Decimal("1"))
        self.assertEqual(fraction("Vale assignment", 257), Decimal(".30"))
        self.assertEqual(fraction("Vale assignment", 258), Decimal(".75"))
        self.assertIsNone(custody(at(9, 5)))
        self.assertEqual(custody(at(7, 5)), "Stellar Tooling")

    def test_relevant_authority_and_inherited_rule(self):
        e = at(11, 5)
        law = assess(e)
        submitted = {
            "controlling_rulings": ["HQ-318"],
            "distinguished_rulings": ["HQ-116"],
        }
        self.assertTrue(paired_authority(2, law, submitted))
        self.assertFalse(paired_authority(2, law, {"controlling_rulings": ["HQ-102"]}))
        self.assertEqual(
            citation_comparison({"HQ318"}, {"HQ318", "HQ102", "MCU08"}),
            ({"HQ318"}, {"HQ318"}),
        )
