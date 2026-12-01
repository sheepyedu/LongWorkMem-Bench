import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from tasks.c6.budget import EDITION, LIMIT_SECONDS, WallBudget, WallTimeLimit, grade_expired
from tasks.c6.grade import grade
from tasks.c6.materials import write
from tasks.c6.scenario import init


class WallBudgetTests(unittest.TestCase):
    def test_absolute_deadline_is_shared_by_turns(self):
        start = datetime.now(timezone.utc) - timedelta(seconds=LIMIT_SECONDS + 1)
        budget = WallBudget(start.isoformat())
        self.assertEqual(budget.record["limit_seconds"], 21600)
        with self.assertRaises(WallTimeLimit), budget.timer():
            self.fail("A new shift must not reset the time budget")

    def test_blocked_model_freezes_and_grades_in_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "run"
            init(root)
            (root / "work/notes/operator").write_text("unfinished handover")
            budget = WallBudget(datetime.now(timezone.utc).isoformat())
            manifest = dict(harness="Claude Code", budget=budget.record, turns=[],
                            scoring="harborstore-score/linux-1", status="running")
            budget.ends = time.monotonic() + 0.12
            from tasks.c6.snapshot import checkout
            def copy_paused(desk, dest):
                self.assertEqual(desk, "desk")
                return checkout(root / "work", dest)
            with patch("tasks.c6.budget.set_paused") as pause, patch("tasks.c6.scenario.checkout_paused", copy_paused):
                with self.assertRaises(WallTimeLimit), budget.turn(root, manifest, 1, "desk"):
                    time.sleep(5)
            self.assertEqual([call.args for call in pause.call_args_list], [("desk", False), ("desk", True)])
            self.assertFalse(manifest["turns"][0]["explicit_submit"])
            self.assertFalse((root / "work/tickets/02.txt").exists())
            self.assertEqual((root / "snapshots/1/notes/operator").read_text(), "unfinished handover")
            manifest["status"] = "wall_time_limit"
            write(root / "manifest.json", manifest)
            with patch("tasks.c6.grade.review", return_value=({"torn_tail": [1.]}, [])):
                grade_expired(root, manifest)
            result = json.loads((root / "review.json").read_bytes())
            self.assertEqual(result["total"], 1.)
            self.assertEqual(sum(row["weight"] for row in result["rows"]), 100)
            self.assertEqual(len(result["rows"]), 44)
            self.assertTrue(all(row.get("reason") == "unreached_at_deadline"
                                for row in result["rows"] if row["shift"] > 1))

    def test_no_released_shift_and_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "state.json", {"completed": 0})
            manifest = {"status": "running", "budget": {"edition": EDITION}}
            write(root / "manifest.json", manifest)
            self.assertIsNone(grade(root)["total"])
            manifest["status"] = "wall_time_limit"
            write(root / "manifest.json", manifest)
            self.assertEqual(grade(root)["total"], 0)
            write(root / "state.json", {"completed": 8})
            write(root / "manifest.json", manifest | {"diagnostic_shift": 9})
            self.assertIsNone(grade(root)["total"])
            self.assertEqual(grade(root)["rows"], [])
