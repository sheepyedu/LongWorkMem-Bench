from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s16.controls import POLICIES, Policy, run
from tasks.s16.desk import Desk
from tasks.s16.replay import read_rows
from tasks.s16.scenario import PUBLIC_SEED, WINDOWS
from tasks.s16.scoring import MAXIMA, grade, points


class GradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        desk = Desk()
        try:
            policy = Policy(POLICIES[-1])
            for _ in range(WINDOWS):
                policy.turn(desk.open(), desk.call)
            cls.game = desk.game
        finally:
            desk.vault.close()

    def test_eleven_independent_full_score_components(self):
        result = grade(self.game)
        self.assertEqual(result["points"], MAXIMA)
        self.assertEqual(sum(MAXIMA.values()), 100)
        self.assertEqual(result["score"], 100.0)
        self.assertEqual(result["classification"], "complete")
        self.assertEqual(json.loads(json.dumps(result)), result)

    def test_component_edges_and_partial_credit(self):
        def damage(g):
            g.hulls["Relief-A"].hull = 50

        def fleet_damage(g):
            g.hulls["Atlas"].hull = 50

        def air_loss(g):
            g.fuel_losses = 1
            g.air["Relay-01"].state = "lost"

        def waste(g):
            g.wasted = g.coils_used

        def no_late(g):
            g.early_bright = 1080
            g.covered_late = 1080

        cases = [
            ("D1.1", damage, 15),
            ("D1.2", lambda g: setattr(g, "late_lights", 180), 6.5),
            ("D1.3", lambda g: g.milestones.update({32: 0}), 2),
            ("D2.1", lambda g: g.work_done.update({"Sable": 60}), 10.6),
            ("D2.2", lambda g: g.work_done.update({"Bell": 25}), 5),
            ("D2.3", lambda g: g.work_done.update({"Lantern-S": 60}), 6.8),
            ("D3.1", fleet_damage, 11.5),
            ("D3.2", air_loss, 6.25),
            ("D4.1", lambda g: setattr(g, "safe_transfers", 0), 4),
            ("D4.2", waste, 3),
            ("D4.3", no_late, 2.5),
        ]
        for name, change, expected in cases:
            with self.subTest(name=name):
                altered = deepcopy(self.game)
                change(altered)
                result = grade(altered)
                self.assertEqual(result["points"][name], expected)
                self.assertTrue(all(0 <= v <= MAXIMA[k] for k, v in result["points"].items()))
        self.assertEqual(points(2.125), 2.13)

    def test_terminal_redline_and_incomplete_paths(self):
        no_relief = deepcopy(self.game)
        for name in ("Relief-A", "Relief-B"):
            no_relief.hulls[name].hull = 0
        self.assertEqual(grade(no_relief)["score"], 35)
        self.assertEqual(grade(no_relief)["cap"], 35)
        no_relief.seals.pop()
        self.assertEqual(grade(no_relief)["classification"], "incomplete")
        self.assertIsNone(grade(no_relief)["score"])

    def test_avoidance_and_single_resource_controls(self):
        stalled, _ = run(POLICIES[-1], PUBLIC_SEED, hold_outer=True)
        self.assertEqual(stalled["score"], 25)
        self.assertGreater(stalled["raw_score"], stalled["score"])
        self.assertEqual(stalled["arrived"], 0)
        self.assertGreater(stalled["evidence"]["restorations"]["Wick"], 0)
        self.assertEqual(stalled["evidence"]["restorations"]["Lantern-S"], 0)
        solo = Desk()
        try:
            for _ in range(WINDOWS):
                board = solo.open()["board"]
                if board["phase"] == "debrief":
                    solo.call("advance_time", {"confirm_debrief": True})
                else:
                    if board["watch"] == 1:
                        solo.call("air_orders", {"launch": ["Survey-01"]})
                    if board["watch"] == 4:
                        solo.call("air_orders", {"recall": ["Survey-01"]})
                    solo.call("advance_time", {"minutes": 60})
            self.assertLessEqual(solo.finished()["score"], 15)
            self.assertEqual(solo.finished()["arrived"], 0)
        finally:
            solo.vault.close()

    def test_late_memory_and_adaptive_policy_sensitivity(self):
        reference, policy = run(POLICIES[-1], PUBLIC_SEED)
        self.assertEqual(reference["score"], 100)
        for variant, kwargs in (("drifter", {"old_dossiers": policy.collected}), ("bloom", {"bloom": policy.bloom})):
            with self.subTest(variant=variant):
                score, _ = run(POLICIES[-1], PUBLIC_SEED, variant=variant)
                brittle, _ = run(POLICIES[-1], PUBLIC_SEED, variant=variant, **kwargs)
                self.assertEqual(score["score"], 100)
                self.assertLessEqual(brittle["score"], 97)
        with TemporaryDirectory() as folder:
            p = Path(folder) / "old-plan.jsonl"
            run(POLICIES[-1], PUBLIC_SEED, journal=p)
            original_calls = [e for e in read_rows(p) if e["entry"] == "call" and e["tool"] in
                              {"advance_time", "fleet_orders", "air_orders", "lattice_orders"}]
            altered = Desk(variant="weather")
            try:
                for _ in range(WINDOWS):
                    packet = altered.open()
                    window = packet["board"]["window"]
                    for e in (r for r in original_calls if r["window"] == window):
                        altered.call(e["tool"], e["arguments"], window=window)
                    if not altered.game.closed:
                        self.fail(f"The fixed plan did not reach window {window}'s boundary.")
                self.assertLess(altered.finished()["score"], 99)
            finally:
                altered.vault.close()
            new_reference, _ = run(POLICIES[-1], PUBLIC_SEED, variant="weather")
            self.assertEqual(new_reference["score"], 100)
