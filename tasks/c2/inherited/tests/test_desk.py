import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c2.cohorts.tests.controls import drive
from tasks.c2.evolution.grade import grade
from tasks.c2.inherited import runner
from tasks.c2.inherited.controls import repair
from tasks.c2.inherited.grade import stamp
from tasks.c2.inherited.sensitivity import measure


class Contracts(unittest.TestCase):
    def test_offset_comparison(self):
        self.assertEqual(
            stamp("2026-03-23T04:00:00-04:00"), stamp("2026-03-23T08:00:00Z")
        )
        self.assertNotEqual(stamp("2026-03-23T04:00:00"), stamp(None))


@unittest.skipUnless(os.environ.get("C2_TEST_ROOT"), "requires Docker-shared scratch")
class Desk(unittest.TestCase):
    def test_cold_restart_and_inherited_regressions(self):
        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as tmp:
            run = Path(tmp)
            drive(run, runner=runner, after_setup=lambda work: repair(work, set()))
            scores = grade(run)
            self.assertEqual(scores["total"], 100)
            for label, stage in (("zone", 1), ("end", 7), ("cache", 3), ("cutoff", 10)):
                with self.subTest(defect=label):
                    loss = measure(run, {label})
                    self.assertGreater(loss["points_lost"], 0)
                    self.assertIn(stage, loss["affected_turns"])
