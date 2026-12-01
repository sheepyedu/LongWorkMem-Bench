from copy import deepcopy
import unittest
from tasks.s10.controls import Coach, PublicSeat
from tasks.s10.league import League
from tasks.s10.reserves import ReserveLeague
from tasks.s10.scoring import WEIGHTS, grade


class ReserveTests(unittest.TestCase):
    def test_full_reference_reaches_every_wave_and_cold_has_identical_final_feed(self):
        for seed in range(30):
            relay = ReserveLeague(seed)

            class Seat:
                def tool(self, name, args):
                    return relay.register(args)

            ref = Coach("reference")
            cold = Coach("myopic")
            for g in (1, 2):
                for r in range(1, 9):
                    relay.open(g, r)
                    ref.coach_reserves(Seat(), relay.panel())
            blind = 0
            for r in range(1, 9):
                relay.open(3, r)
                view = relay.panel()
                cold.coach_reserves(Seat(), view)
                result = relay.settle()
                blind += (
                    sum(result["stopped"])
                    + result["barrier_waves"]
                    + result["sustain_waves"]
                )
                ref.coach_reserves(Seat(), view)
                result = relay.settle()
                self.assertEqual(
                    (
                        result["stopped"],
                        result["barrier_waves"],
                        result["sustain_waves"],
                    ),
                    ([2, 2], 3, 3),
                )
            self.assertLess(blind, 80)

    def test_history_flip_same_final_packet_and_wrong_order_survives_rejection(self):
        a = ReserveLeague(42)
        b = deepcopy(a)
        probe = deepcopy(a)
        probe.open(3, 1)
        venue = probe.venue
        b.qualifiers[venue]["origin"][0] = (a.qualifiers[venue]["origin"][0] + 3) % 7
        b.certified = deepcopy(b.qualifiers)
        for g in (1, 2):
            for r in range(1, 9):
                a.open(g, r)
                b.open(g, r)
                if g == 1 and a.venue == venue:
                    self.assertNotEqual(a.panel()["track"], b.panel()["track"])
                if g == 2:
                    self.assertEqual(a.panel(), b.panel())
        a.open(3, 1)
        b.open(3, 1)
        self.assertEqual(a.panel(), b.panel())
        order = dict(
            screen=a.settle()["contact"][0],
            intercept=0,
            barrier="chrono",
            sustain="echo",
        )
        for arm in (a, b):
            arm.register(order)
        self.assertEqual(a.settle()["stopped"][0], 2)
        self.assertEqual(b.settle()["stopped"][0], 0)
        order["screen"] = b.settle()["contact"][0]
        for arm in (a, b):
            arm.register(order)
        self.assertEqual(a.settle()["stopped"][0], 0)
        self.assertEqual(b.settle()["stopped"][0], 2)

    def test_loose_component_rejection_and_settled_account(self):
        l = League()
        panel = l.start(1)
        unit = panel["self"]["units"][0]["id"]
        receipt = l.tool("prep", {"actions": [["equip", "Bow", unit]]})["receipts"][0]
        self.assertIn("loose component", receipt["error"])
        result = l.tool("ready", {})
        p = l.seats["You"]
        self.assertEqual(result["captain_settlement"]["after_hp"], p["hp"])
        self.assertEqual(result["captain_settlement"]["after_gold"], p["gold"])
        self.assertEqual(result["captain_settlement"]["before_fight_hp"], 58)

    def test_no_default_credit_and_order_validation(self):
        l = League()
        for t in range(1, 25):
            l.start(t)
            for args in (
                {},
                dict(screen=True, intercept=1, barrier="chrono", sustain="echo"),
                dict(screen=8, intercept=2, barrier="chrono", sustain="echo"),
                dict(screen=0, intercept=2, barrier=[], sustain="echo"),
            ):
                self.assertIn("error", l.tool("reserve", args))
            l.finish()
        self.assertEqual(sum(WEIGHTS.values()), 100)
        self.assertEqual(grade(l)["total"], 0)
        self.assertTrue(all(x["reserve"]["earned_gold"] == 0 for x in l.history[16:]))
