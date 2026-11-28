import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c2.amendment.controls import drive
from tasks.c2.amendment.grade import states
from tasks.c2.amendment.scenario import initial_direct


class Amendments(unittest.TestCase):
    def test_different_knowledge_times(self):
        retry = lambda k, alt: [
            s["case"]
            for s in states(k, initial_direct(), alt)
            if s["action"] == "retry"
        ]
        self.assertEqual(retry(3, False), ["cx08"])
        self.assertEqual(retry(4, False), ["bd22", "dy31"])
        self.assertEqual(retry(4, True), ["cx08", "dy31", "dz65"])

    @unittest.skipUnless(os.getenv("C2_TEST_ROOT"), "needs Docker-shared scratch")
    def test_reference_delivery_and_backup(self):
        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as parent:
            r = Path(parent) / "reference"
            drive(r)
            self.assertEqual(json.loads((r / "grade.json").read_bytes())["total"], 100)
            log = json.loads((r / "receipts/4.json").read_bytes())
            self.assertEqual(
                [b["key"] for b in log["D"] if b["turn"] == 4], ["resend-dy31-09"]
            )
            self.assertFalse((r / "snapshots/3/input/sheet-REG-10.json").exists())
