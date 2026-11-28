import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.c2.spool.controls import drive
from tasks.c2.spool.scenario import waves


class Feed(unittest.TestCase):
    def test_same_sequence_new_epoch(self):
        x, y = waves()[2][:2]
        self.assertEqual(x["offset"], y[2])
        self.assertEqual(x["stream"][0], y[0])
        self.assertNotEqual(x["stream"][1], y[1])
        self.assertNotEqual(x["record"]["slot"], y[3]["slot"])

    @unittest.skipUnless(os.getenv("C2_TEST_ROOT"), "requires shared Docker scratch")
    def test_reference_cold_recovery(self):
        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as td:
            r = Path(td) / "desk"
            drive(r)
            self.assertEqual(json.loads((r / "grade.json").read_text())["total"], 100)
            logs = json.loads((r / "receipts/4.json").read_text())
            self.assertEqual(
                {v["key"] for v in logs["D"] if v["turn"] == 4},
                {"resend-dy31-09", "resend-dz65-09"},
            )
            self.assertEqual(len([v for v in logs["C"] if v["turn"] == 4]), 1)


class CheckpointFailures(unittest.TestCase):
    @unittest.skipUnless(os.getenv("C2_TEST_ROOT"), "requires shared Docker scratch")
    def test_extended_reference(self):
        from tasks.c2.spool.recovery import runner
        from tasks.c2.spool.recovery.controls import harden
        from tasks.c2.spool.recovery.grade import score

        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as td:
            run = Path(td) / "reference"
            drive(run, runner=runner, extra_repair=harden, grader=score)
            result = json.loads((run / "grade.json").read_text())
            self.assertEqual(result["total"], 100)
            self.assertEqual(len(result["items"]), 312)
