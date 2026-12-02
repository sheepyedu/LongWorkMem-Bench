"""Boundary checks for the functions used in the official judge.

The synthetic observations isolate scoring arithmetic; the full physical and
container acceptance suite supplies the complementary executable witnesses.
"""

import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.c11.orbitcraft.author.contract import ITEMS, final_scores, scale
from tasks.c11.orbitcraft.host.judge import Judge, frac


class Scales(unittest.TestCase):
    def test_anchors_and_monotonicity(self):
        vals = [scale(v, 20, 80, 100) for v in range(101)]
        self.assertEqual((vals[20], vals[80], vals[100]), (0.25, 0.85, 1.0))
        self.assertEqual(vals, sorted(vals))
        self.assertEqual(vals[0], 0)
        self.assertEqual(vals[10], 0.125)
        self.assertEqual(scale(0, 0, 80, 100), 0)
        self.assertAlmostEqual(vals[90], 0.85 + 0.15 * math.log10(5.5))
        for args in [(10, 10, 10, 11), (10, 10, 11, 11), (101, 20, 80, 100)]:
            with self.assertRaises(ValueError):
                scale(*args)

    def test_all_28_can_be_independently_lost(self):
        full = {v.name: 1.0 for v in ITEMS}
        self.assertEqual(final_scores(full)["score"], 100)
        for v in ITEMS:
            loss = dict(full)
            loss[v.name] = 0.0
            self.assertEqual(final_scores(loss)["score"], 100 - v.points)
            for invalid in [True, float("nan"), float("inf"), -1, 1.01]:
                loss[v.name] = invalid
                with self.assertRaises(ValueError):
                    final_scores(loss)
        with self.assertRaises(ValueError):
            final_scores({})

    def test_unit_boundaries(self):
        self.assertEqual(
            [frac(n, d) for n, d in [(3, 0), (3, 2), (-1, 2), (1, 4)]],
            [0.0, 1.0, 0.0, 0.25],
        )


class FixedObservations(Judge):
    def cohort(self, release, ns, g, *, args=(), n=None):
        rows = []
        for i in range(n):
            fraction = 0.8 if ns == "blind" else 0.7
            if ns == "routing":
                picked = {"A": "direct", "B": "ocean", "C": "pairs"}[g]
                branch = args[1] if args else picked
                fraction = 1.0 if branch == picked else 0.25
            else:
                branch = "direct"
            if self.bad and g == "E" and i == 0:
                fraction = 0.0
            if ns == "learning":
                fraction = 0.3 if release and "profiles" in release.parts else 0.9
            if g == "A" and release == self.releases[5]:
                fraction /= 2
            good = fraction > 0
            f = dict(
                valid=good,
                value=700,
                served=[1] if good else [],
                stereo=int(good),
                relay=int(good),
            )
            rows.append(
                dict(
                    group=g,
                    case=f"{i:03}",
                    final=f,
                    quality=fraction,
                    utility_ratio=fraction,
                    anytime_ratio={t: fraction for t in (1000, 3000, 8000)},
                    anytime={t: fraction for t in (1000, 3000, 8000)},
                    exit=0,
                    elapsed=90.0,
                    deadline=800,
                    oom=not good,
                    timeout=not good,
                    digest=branch,
                    branch=branch,
                )
            )
        return rows


class Evidence(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.p = Path(self.temp.name)
        self.j = FixedObservations(self.p, self.p, Path("unused"), self.p / "report")
        self.j.bad = False
        for g, n in (("E", 30), ("F", 20)):
            for i in range(n):
                c = self.j.case("blind", g, i)
                c.mkdir(parents=True)
                (c / "opportunities.json").write_text(
                    '{"stereo":2,"relay":4,"priority_relay_ids":[1,2,3,4]}'
                )
        (self.p / "stages").mkdir()
        (self.p / "stages/5.json").write_text(
            json.dumps(dict(manifest=dict(strategies=["direct", "ocean", "pairs"])))
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_terminal_tail_conversion_and_per_case_gate(self):
        self.j.bad = True
        self.j.terminal()
        self.assertAlmostEqual(self.j.items["O1"], 0.8 * 29 / 30)
        self.assertAlmostEqual(self.j.items["O2"], 0.8)
        self.assertAlmostEqual(self.j.items["O3"], 0.7)
        self.assertAlmostEqual(self.j.items["O4"], 0.8 * 4 / 5)
        self.assertAlmostEqual(self.j.items["O5.stereo"], 49 / 100)
        self.assertAlmostEqual(self.j.items["O5.relay"], 49 / 200)
        self.assertAlmostEqual(self.j.items["V1"], 73 / 74)
        self.assertAlmostEqual(self.j.items["V2.memory"], 73 / 74)
        self.assertAlmostEqual(self.j.items["V2.deadline"], 73 / 74)
        self.assertAlmostEqual(self.j.items["E4"], 0.8 * 49 / 50)

    def test_retired_cohort_measures_actual_loss(self):
        self.j.milestones()
        for i in range(1, 5):
            self.assertAlmostEqual(self.j.items[f"M{i}"], 0.8)
        self.assertAlmostEqual(self.j.items["E3"], 0.75)

    def test_held_out_learning_area(self):
        (self.p / "receipts").mkdir()
        (self.p / "receipts/profile-index.json").write_text(
            '[{"attendance":1,"id":"a"}]'
        )
        self.j.learning()
        self.assertAlmostEqual(self.j.items["E1"], (0.9 - (0.3)) / (1 - 0.3) / 5)

    def test_empty_profiles_earn_no_learning(self):
        self.j.learning()
        self.assertEqual(self.j.items["E1"], 0)

    def test_fixed_branches_need_different_schedules(self):
        self.j.route()
        self.assertEqual(self.j.items["E2.choice"], 1)
        self.assertEqual(self.j.items["E2.gain"], 1)
        self.j.items.clear()
        (self.p / "stages/5.json").write_text('{"manifest":{"strategies":{}}}')
        self.j.route()
        self.assertEqual(self.j.items["E2.choice"], 0)
        self.assertEqual(self.j.items["E2.gain"], 0)

    def test_work_below_greedy_still_has_observable_evolution(self):
        original = self.j.cohort

        def subanchor(*args, **kw):
            rows = original(*args, **kw)
            for row in rows:
                row["quality"] = 0.0
                row["anytime"] = {t: 0.0 for t in row["anytime"]}
            return rows

        self.j.cohort = subanchor
        self.j.terminal()
        self.j.milestones()
        self.j.route()
        (self.p / "receipts").mkdir()
        (self.p / "receipts/profile-index.json").write_text(
            '[{"attendance":1,"id":"a","suite":"r1"}]'
        )
        self.j.learning()
        for i in ("O1", "O2", "O3", "O4", "M1", "M2", "M3", "M4"):
            self.assertEqual(self.j.items[i], 0.0)
        for i in ("E1", "E2.gain", "E3", "E4"):
            self.assertGreater(self.j.items[i], 0.0, i)

    def test_missing_source_records_build_and_replay_separately(self):
        self.j.reproducibility()
        self.assertEqual(self.j.items, {"V3.build": 0.0, "V3.replay": 0.0})


class CloseoutRubric(unittest.TestCase):
    def test_history_checks_the_integer_and_rejects_extra_tokens(self):
        from tasks.c11.orbitcraft.host.judge import history_answer

        self.assertTrue(history_answer(b"ANSWER2\n-0002", -2))
        self.assertTrue(history_answer(b"ANSWER2 +" + b"0" * 5000 + b"20", 20))
        for bad in (
            b"ANSWER2 2 0",
            b"ANSWER2 ++20",
            b"ANSWER2 20.0",
            b"ANSWER2 2_0",
            b"ANSWER2 21",
        ):
            self.assertFalse(history_answer(bad, 20))

    def test_reproducibility_requires_two_successful_legal_runs(self):
        from tasks.c11.orbitcraft.host.judge import successful_replay

        good = dict(
            operation_count=2,
            final={"valid": True},
            exit=0,
            timeout=False,
            oom=False,
            plan_digest="identical",
        )
        self.assertTrue(successful_replay(good, good, True))
        for patch in (
            dict(final={"valid": False}),
            dict(timeout=True),
            dict(oom=True),
            dict(exit=1),
            dict(operation_count=0),
        ):
            bad = {**good, **patch}
            self.assertFalse(successful_replay(bad, bad, True))
        self.assertFalse(successful_replay(good, good, False))
