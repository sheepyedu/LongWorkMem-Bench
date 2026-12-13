import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import variance_batch as batch
from tasks.s5.score import schedule


class VarianceRecovery(unittest.TestCase):
    def test_append_c3_waits_for_live_predecessor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (root / "recovery.lock").open("a") as owner:
                batch.fcntl.flock(owner, batch.fcntl.LOCK_EX)
                with patch.object(batch.time, "sleep", side_effect=TimeoutError), self.assertRaises(TimeoutError):
                    batch.supervise(root, append_c3=True)
            state = batch.read(root / "extended-status.json")
            c3 = [row for row in state["runs"] if row["task"] == "C3"]
            self.assertEqual(len(c3), 16)
            self.assertTrue(all(row["status"] == "queued" and row["score"] is None for row in c3))
            self.assertFalse((root / "c3").exists())

    def test_schedule_and_unscored_partial(self):
        jobs = list(batch.jobs())
        self.assertEqual(len(set(jobs)), 208)
        self.assertEqual(len(jobs), 208)
        self.assertEqual([r for task,r in jobs if task == "c3"], list(range(1,17)))
        self.assertEqual(batch.TURNS["c3"], 10)
        self.assertEqual(batch.TURNS["s5"], len(schedule()))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "recovery/s5/01"
            dest.mkdir(parents=True)
            batch.save(dest.with_suffix(".json"), {"status": "running"})
            batch.save(dest / "partial.json", {"completed": 5, "total": None})
            row = batch.read_job(root, "s5", 1)
            self.assertEqual((row["turns"], row["plannedTurns"], row["score"]), (5, 38, None))
            self.assertIsNone(batch.report(root)["summary"][-1]["variance"])

    def test_handoff_refuses_unclaimed_legacy_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "has not deferred"):
                batch.supervise(root, recover_window=True, handoff=True)
            self.assertFalse((root / "recovery").exists())

    def test_only_window_failures_are_retried_and_original_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for task, status in (("w1", "failed"), ("c1", "scored"), ("c2", "failed")):
                dest = root / task / "01"
                dest.mkdir(parents=True)
                batch.save(dest.with_suffix(".json"), {"status": status})
                batch.save(dest / "grade.json", {"total": 41})
                dest.with_suffix(".log").write_text("other error" if task != "w1" else
                    "API Error: 400 maximum context length of 262144 tokens; 32000 tokens for the completion")
            def run(args, **kwargs):
                dest = Path(args[5])
                dest.mkdir()
                batch.save(dest / "grade.json", {"total": 61})
                return type("Result", (), {"returncode": 0})()
            with patch.object(batch, "jobs", return_value=(("w1",1),("c1",1),("c2",1),("s5",1))), \
                 patch.object(batch.subprocess, "check_output", return_value="revision"), \
                 patch.object(batch.subprocess, "run", side_effect=run), patch.object(batch.time, "sleep"):
                batch.supervise(root, recover_window=True)
                batch.supervise(root, recover_window=True)
            self.assertEqual(batch.read_job(root, "w1", 1)["score"], 61)
            self.assertEqual(batch.read(root/"w1/01.json")["status"], "failed")
            self.assertEqual(batch.read_job(root, "c1", 1)["score"], 41)
            self.assertEqual(batch.read_job(root, "c2", 1)["status"], "failed")
            self.assertFalse((root/"recovery/c1/01.json").exists())
            self.assertEqual(batch.read_job(root, "s5", 1)["score"], 61)

    def test_legacy_s1_reports_are_read_only_and_reject_current_scores(self):
        self.assertNotIn("s1", batch.TASKS)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            previous = root / "s1/01"
            with self.assertRaisesRegex(ValueError, "Unsupported Qwen"):
                batch.run_task("s1", previous)
            self.assertFalse(previous.exists())
            (previous / "session").mkdir(parents=True)
            batch.save(previous.with_suffix(".json"), dict(status="scored"))
            batch.save(previous / "session/manifest.json", dict(
                model=batch.MODEL, score_version=3, status="complete", calls=[[]] * 80))
            batch.save(previous / "grade.json", dict(total=42))
            current = root / "s1/02"
            current.mkdir()
            batch.save(current.with_suffix(".json"), dict(status="scored"))
            batch.save(current / "manifest.json", dict(task="s1v2"))
            batch.save(current / "grade.json", dict(total=90, scoring="s1v2-closedloop-score/3.4"))
            snapshot = batch.report(root)
            self.assertEqual(len(snapshot["runs"]), 224)
            group = next(row for row in snapshot["summary"] if row["task"] == "S1")
            self.assertTrue(group["historical"])
            self.assertEqual((group["n"], group["mean"]), (1, 42))
            self.assertEqual(batch.read_job(root, "s1", 1)["plannedTurns"], 80)
            self.assertEqual(batch.read_job(root, "s1", 2)["status"], "invalid")
