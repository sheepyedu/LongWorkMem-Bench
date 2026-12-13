"""Unit tests for the independent fixed-trace study, outside the sealed evaluator."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from design.sensitivity import controlled_metrics, heat, perturb
from grid_dispatch.domain import VOLL, WIRES


def hour():
    return dict(day=250, forecast_nw=True, renew_forecast=[420, 390, 180, 50, 25],
                total_cost=60_000, shed=2, reserve_requested_pct=11, reserve_actual=80,
                demand=1100, flow=[80, 115], ofos=["N"])


class FixedTrace(unittest.TestCase):
    def test_wind_uses_uncapped_source_and_correct_change_day(self):
        row = hour()
        self.assertEqual(perturb(row, [400, 380]), row)
        self.assertEqual(perturb(row, [400, 380], bias=0)["renew_forecast"][:2], [400, 380])
        for day, expected in [(250, 122), (251, 110)]:
            self.assertAlmostEqual(perturb(row | {"day": day}, [100, 100])["renew_forecast"][0], expected)
        ordinary = row | {"forecast_nw": False}
        self.assertEqual(perturb(ordinary, [0, 0], bias=1.5), ordinary)

    def test_only_requested_reserve_changes(self):
        original = hour()
        before = deepcopy(original)
        self.assertEqual(perturb(original, [400, 380], reserve=18), before | {"reserve_requested_pct": 18})
        self.assertEqual(original, before)

    def test_lost_load_reprices_each_subtotal_once(self):
        rows = [hour(), hour() | {"ofos": [], "shed": 1}]
        before = deepcopy(rows)
        ledger = dict(hours=rows, windows=[], extremes={}, nominal=[], service_due={})
        with patch("design.sensitivity.metrics", return_value={"ofo_cost": 50000}) as metrics:
            result = controlled_metrics(ledger, [[400, 380]] * 2, voll=VOLL + 2500)
            self.assertEqual(result["ofo_cost"], 55000)
            self.assertEqual([r["total_cost"] for r in metrics.call_args.args[0]], [65000, 62500])
        self.assertEqual(before, rows)
        with self.assertRaises(ValueError):
            controlled_metrics(ledger, [[400, 380]])

    def test_weather_exposure_overload_and_trip_are_distinct(self):
        nominal = [100.] * len(WIRES)
        k = WIRES.index("L03")
        cap = nominal.copy()
        cap[k] = 90.
        rows = []
        for excess, trip in ((-1, False), (1, False), (3, False), (3, True)):
            gap = [-1.] * len(WIRES)
            gap[k] = excess
            rows.append(dict(physical_max=cap, branch_gap=gap, planned_ratings=nominal, weather_ratings=cap,
                             line_trip=["L03"] if trip else []))
        report = heat(dict(hours=rows, nominal=nominal))
        self.assertEqual(report["L03"], dict(derated_hours=4, schedule_above_weather=4,
                         first_flow_over_rating=3, above_trip_threshold=2, trips_while_derated=1))
        self.assertEqual(sum(report["L07"].values()), 0)
