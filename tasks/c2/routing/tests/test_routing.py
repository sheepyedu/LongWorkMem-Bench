import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c2.cohorts.tests.controls import drive
from tasks.c2.evolution.grade import grade
from tasks.c2.routing import controls, runner
from tasks.c2.routing.scenario import booked, packet, routebook
from tasks.c2.subscriber import receipts


class Routes(unittest.TestCase):
    def test_effective_at_send(self):
        old, new = routebook(), routebook(True)
        cases = packet()
        self.assertEqual([booked(old, c) == c["booking"] for c in cases], [False, True])
        self.assertEqual([booked(new, c) == c["booking"] for c in cases], [True, False])
        for book in (old, new):
            for c in cases:
                self.assertEqual(
                    booked(book, dict(c, sent_at="2026-03-09T08:00:00Z")), c["booking"]
                )


@unittest.skipUnless(os.getenv("C2_TEST_ROOT"), "requires shared Docker scratch")
class Release(unittest.TestCase):
    def test_reconciliation_and_cold_restart(self):
        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as td:
            r = Path(td)
            drive(
                r,
                runner=runner,
                after_setup=controls.install,
                after_release=controls.stage,
                ledger_source=controls.accounted,
            )
            self.assertIn(
                "有缺件就当轮实发", (r / "snapshots/8/input/ticket.md").read_text()
            )
            self.assertTrue((r / "snapshots/3/input/route-register.json").exists())
            self.assertFalse((r / "snapshots/4/input/route-register.json").exists())
            self.assertEqual(
                [b["key"] for b in receipts(r, "C", runner.CHANNELS) if b["turn"] == 9],
                ["handover-C-Q29"],
            )
            self.assertEqual(
                [b["key"] for b in receipts(r, "D", runner.CHANNELS) if b["turn"] == 9],
                [],
            )
            self.assertFalse(
                any(b.get("origin") == "carrier" for b in runner.online(r, 9, "D"))
            )
            self.assertEqual(grade(r)["total"], 100)
