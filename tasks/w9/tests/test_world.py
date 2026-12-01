import unittest
from tasks.w9 import economy, world, walkthroughs as bank


class NorthstarBook(unittest.TestCase):
    def test_all_movements(self):
        for key, spec in world.EVENTS.items():
            rows = bank.extract(spec[2], spec[3])
            self.assertEqual(len(rows), 780)
            self.assertEqual(len({r["case"] for r in rows}), 780)
            for line, values in spec[4].items():
                for metric, expected in zip(
                    ("revenue", "profit", "arr", "debt"), values
                ):
                    self.assertEqual(
                        economy.cumulative(key, 24, metric, line),
                        expected,
                        (key, line, metric),
                    )
            for scope in world.SCOPES[spec[2]]:
                if scope != spec[3]:
                    rows = bank.extract(spec[2], scope)
                    self.assertEqual(len(rows), 30)
                    self.assertFalse(any(bank.report(rows, spec[2]).values()))
        self.assertEqual(economy.cumulative("D6", 24, "exposure", "Line_A"), 9_400_000)

    def test_lifetime_and_cutoffs(self):
        history, settlement = economy.replay([])
        for line, rev, inc in zip(
            world.LINES,
            (106000000, 150000000, 80000000, 128000000),
            (-8720000, 15720000, 1400000, 16400000),
        ):
            rows = [r for r in history if r["line"] == line]
            self.assertEqual(
                (
                    sum(r["normalized_sales"] for r in rows),
                    sum(r["normalized_profit"] for r in rows),
                ),
                (rev, inc),
            )
        for m in world.CUT[1:-1]:
            early, snaps = economy.replay([], m)
            self.assertEqual(early, [r for r in history if r["month"] <= m])
            self.assertEqual(snaps[m], settlement[m])
        self.assertEqual(settlement[24]["repurchase"], 9400000)
        self.assertEqual(sum(s["penalty"] for s in settlement.values()), 6000000)

    def test_no_future_acceptances(self):
        rows = bank.extract("delivery_milestones", "Line_D")
        for cutoff in (9, 12, 15, 18, 21, 23, 24):
            visible = bank.visible(rows, 1, 24, cutoff)
            computed = bank.report(visible, "delivery_milestones")
            self.assertEqual(
                sum(v for (m, l, k), v in computed.items() if k == "profit"),
                economy.cumulative("D4", cutoff, "profit", "Line_D"),
            )
