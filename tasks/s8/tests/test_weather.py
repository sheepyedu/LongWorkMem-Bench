import unittest

from tasks.s8 import orders
from tasks.s8.controls import reference
from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate
from tasks.s8.world import HULLS, passable, site


class Weather(unittest.TestCase):
    def test_different_feasible_depots_change_every_shipment_origin(self):
        first = reference()
        other = reference(alternate_sites=True)
        self.assertEqual(evaluate(other)["score"], 100)
        for key, dep in other.depots.items():
            self.assertNotEqual(dep, first.depots[key])
            self.assertEqual(other.freight[key]["exit"]["origin"], site(dep))

    def test_scopes_and_expiry(self):
        for s in range(8):
            for k in (0, 1):
                t = 65 + 8 * k + s
                hits = [h for h in HULLS if orders.service(s, t, h) != "routine"]
                self.assertEqual(len(hits), 0 if k and s in (1, 4, 6) else 1)
        self.assertEqual([len(passable(2, h)) for h in HULLS], [4, 3, 2, 1])

    def test_source_state_and_relief(self):
        g = Sea()
        g.start(65)
        self.assertIn(
            "error", g.tool("act", {"operations": [["lift", "skiff", "Alder-A"]]})
        )
        self.assertIn(
            "error",
            g.tool(
                "act",
                {
                    "operations": [
                        ["dispatch", "skiff", "amber", "west", "high", "routine"]
                    ]
                },
            ),
        )
        g.operate(["relief", "skiff", "Alder-A"])
        self.assertIn(
            "error", g.tool("act", {"operations": [["follow", "skiff", "Alder Basin"]]})
        )
        st = g.look()["ships"]["skiff"]
        self.assertIn(
            "error",
            g.tool("act", {"operations": [["feeder", "skiff", st["outlet_to_chart"]]]}),
        )
        g.operate(["feeder", "skiff", st["white_pennant"]])
        r = g.operate(["dispatch", "skiff", "amber", "east", "high", "storm-window"])
        self.assertEqual(r["lab_signature"], "not received")
        v = evaluate(g)["items"]["freight"][0]
        self.assertGreater(v["points"], 0)
        self.assertLess(v["points"], v["max"])
        self.assertIn(
            "error", g.tool("act", {"operations": [["relief", "skiff", "Alder-A"]]})
        )

    def test_controls(self):
        self.assertEqual(evaluate(reference())["score"], 100)
        for options in (
            {"skip_release": True},
            {"routine_pilots": True},
            {"skip_preparation": True},
        ):
            grade = evaluate(reference(**options))
            self.assertGreater(grade["score"], 0)
            self.assertLess(grade["score"], 100)
            self.assertEqual(grade["checks"]["chart"], 1.2)
            self.assertEqual(grade["checks"]["recovery"], 1.2)

    def test_separate_missing_documents_from_physical_delivery(self):
        for flags in ({"ignore_revisions": True}, {"omit_escape_sheets": True}):
            run = reference(**flags)
            grade = evaluate(run)
            self.assertEqual(len(run.freight), 16)
            self.assertTrue(
                all(
                    v["exit"] and v["booking"]["correct_receiver"]
                    for v in run.freight.values()
                )
            )
            self.assertTrue(
                any(
                    v["booking"]["lab_signature"] == "received"
                    for v in run.freight.values()
                )
            )
            self.assertTrue(
                any(
                    v["booking"]["lab_signature"] == "not received"
                    for v in run.freight.values()
                )
            )
            self.assertLess(grade["score"], 100)
            self.assertGreater(grade["checks"]["freight"], 0)

    def test_ice_shifts_window_and_live_reading_is_specific(self):
        g = Sea()
        g.start(70)  # Firth A, cutter under an active iceberg notice
        h = orders.boat(5, 0)
        g.freight[g.item].update(hull=h, original=True)
        n = g.positions[h]
        st = g.station(n)
        p = st["white_pennant"]
        from tasks.s8.world import MAP, TIDES

        ordinary = passable(MAP[n][p][1], h)
        self.assertEqual(
            g.tides(n, p, h), [TIDES[(TIDES.index(t) + 1) % 4] for t in ordinary]
        )
        other = next(x for x in st["outlets"] if x != p)
        g.operate(["sound", h, other])
        while "grounded" in (r := g.operate(["feeder", h, p])):
            pass
        self.assertFalse(r["local_clearance"])
        self.assertEqual(r["transfer"], "holding")

    def test_physical_positions_and_missing_source(self):
        g = Sea()
        g.start(1)
        before = g.positions["skiff"]
        g.operate(["coast", "skiff"])
        after = g.positions["skiff"]
        self.assertNotEqual(before, after)
        g.start(5)
        g.start(33)
        self.assertEqual(g.positions["skiff"], after)
        g.start(65)
        self.assertIn(
            "error", g.tool("act", {"operations": [["lift", "skiff", "Alder-A"]]})
        )
        self.assertFalse(g.freight["Alder-A"]["original"])

    def test_convoy_reservation_closes_but_district_endorsement_stays_open(self):
        g = Sea()
        g.start(51)
        g.operate(["trial", "tender", "east", "convoy"])
        self.assertIn(
            "error", g.tool("act", {"operations": [["reserve", "Cinder-A", "convoy"]]})
        )
        self.assertNotIn("Cinder-A", g.convoys)
        g.start(67)
        self.assertIn(
            "error", g.tool("act", {"operations": [["reserve", "Cinder-A", "convoy"]]})
        )

    def test_intermediate_receipt_is_scored_against_effective_stamp(self):
        g = Sea()
        g.start(40)
        g.operate(["endorse", "Cinder-A", orders.permit(2, 0)])
        self.assertEqual(evaluate(g)["items"]["release"][4]["points"], 1)
        g.start(51)
        self.assertEqual(evaluate(g)["items"]["release"][4]["points"], 0)

    def test_withdrawal_and_custody(self):
        g = Sea()
        g.start(40)
        self.assertIn("Cinder-A", g.issued)
        g.operate(["endorse", "Cinder-A", orders.valid_stamp(2, 0)])
        g.start(51)
        self.assertNotIn("Cinder-A", g.releases)
        g.operate(["endorse", "Cinder-A", orders.valid_stamp(2, 0)])
        g.start(67)
        g.start(68)
        self.assertIn(
            "error", g.tool("act", {"operations": [["endorse", "Cinder-A", "moss"]]})
        )
