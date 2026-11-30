import unittest

from tasks.s8.custody import Custody, schedule
from tasks.s8.engine import Sea
from tasks.s8.exchange import LOTS
from tasks.s8.operating import operating_score
from tasks.s8.outcomes import outcomes


class CustodyTests(unittest.TestCase):
    def test_all_announcements_precede_earliest_booking(self):
        field = set()
        archive = set()
        self.assertEqual(len(schedule()), 48)
        for c in schedule().values():
            self.assertLess(max(c["amend_watch"], c["route_watch"]), c["field"] - 5)
            self.assertLess(c["field"] + 1, c["archive"])
            self.assertLess(c["archive"] + 1, 65)
            a = c["field"], c["inspector"]
            b = c["archive"], c["registrar"]
            self.assertNotIn(a, field)
            self.assertNotIn(b, archive)
            field.add(a)
            archive.add(b)

    def test_exactly_one_witness_and_nontransferable_receipts(self):
        k, c = next(iter(schedule().items()))
        g = Custody()

        def act(t, op, x, y):
            return g.operate(t, op, [k.lower(), x, y], k.split("/")[0], False)

        with self.assertRaises(ValueError):
            act(c["field"] - 6, "commission", c["inspector"], c["docket"].lower())
        act(c["field"] - 3, "commission", c["inspector"], c["docket"].lower())
        with self.assertRaises(ValueError):
            act(c["field"] - 1, "attend", c["inspector"], c["instrument"])
        ticket = act(c["field"] + 1, "attend", c["inspector"], c["instrument"])[
            "field_return"
        ]
        with self.assertRaises(ValueError):
            act(c["field"] + 1, "attend", c["inspector"], c["instrument"])
        with self.assertRaises(ValueError):
            act(c["archive"], "lodge", c["registrar"], "bogus")
        a = act(c["archive"], "lodge", c["registrar"], ticket)
        self.assertTrue(a["primary_record"])
        with self.assertRaises(ValueError):
            g.operate(
                71,
                "attach",
                [k.lower(), a["archive_return"], c["panel"]],
                "OTHER",
                False,
            )
        with self.assertRaises(ValueError):
            g.operate(
                71,
                "attach",
                [k.lower(), a["archive_return"], c["panel"]],
                k.split("/")[0],
                True,
            )

    def test_duplicate_never_creates_original(self):
        k, c = next(iter(schedule().items()))
        g = Sea()
        g.start(c["archive"])
        a = g.operate(["lodge", k, c["registrar"], "duplicate"])
        self.assertFalse(a["primary_record"])
        self.assertNotIn(k, g.custody.field)

    def test_efficiency_never_substitutes_for_delivery(self):
        ok = {"inputTokens": 100, "cachedInputTokens": 90, "outputTokens": 4}
        self.assertEqual(operating_score(0, ok)["operating_score"], 0)
        self.assertEqual(operating_score(100, ok)["operating_score"], 100)
        self.assertEqual(operating_score(100, ok)["uncached_equivalent_units"], 31)
        with self.assertRaises(ValueError):
            operating_score(100, {})
        with self.assertRaises(ValueError):
            operating_score(100, ok | {"cachedInputTokens": 101})

    def test_one_missing_original_rejects_only_its_consignment(self):
        customers = [{"object": key, "points": 1, "max": 1} for key in LOTS]
        custody = [{"object": key, "points": 5, "max": 5} for key in LOTS]
        items = {"customer": customers, "custody": custody, "freight": []}
        self.assertEqual(outcomes({"items": items})["whole_lot_acceptance_score"], 100)
        custody[-1]["points"] = 4
        result = outcomes({"items": items})
        self.assertEqual(result["all_original_cases"], 47)
        self.assertEqual(result["completed_original_lots"], 15)
        self.assertEqual(result["whole_lot_acceptance_score"], 93.75)
        customers[-1] = customers[-2]
        with self.assertRaisesRegex(ValueError, "inventory"):
            outcomes({"items": items})
