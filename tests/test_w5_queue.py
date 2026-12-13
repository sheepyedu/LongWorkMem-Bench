import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import queue_extension as ext
from scripts import variance_batch as batch


class W5Queue(unittest.TestCase):
    def test_w5_uses_distinct_slots_and_never_borrows_its_own_slot(self):
        jobs = list(batch.jobs())
        self.assertEqual(len(set(jobs)), 208)
        self.assertEqual([r for task, r in jobs if task == "w5"], list(range(1, 17)))
        self.assertEqual(batch.TURNS["w5"], 12)
        with patch.object(
            ext.batch, "read", side_effect=AssertionError("recursive dispatch")
        ):
            ext.before_session("w5", Path("/unused/w5/01"))

    def test_converter_crash_does_not_become_a_planning_score(self):
        from tasks.w5.group import planning

        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"
            book = run / "snapshots/12/handover.xlsx"
            book.parent.mkdir(parents=True)
            book.touch()
            with patch.object(
                planning,
                "shell",
                return_value={
                    "status": 0,
                    "output": '{"as delivered":"CalledProcessError"}',
                },
            ):
                with self.assertRaisesRegex(RuntimeError, "recalculation unavailable"):
                    planning.probe(run, "fixture", {})

    def test_w5_requires_the_frozen_scoring_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            batch.save(
                dest / "manifest.json",
                dict(
                    status="complete",
                    instance="17217/A",
                    material="w5-group-en/3",
                    scoring="w5-group-score/3.2",
                    turns=[dict(turn=i) for i in range(1, 13)],
                ),
            )
            with (
                patch.dict(
                    "os.environ", {"LWM_QWEN_BASE": "http://127.0.0.1:19148/v1"}
                ),
                patch("tasks.w5.run.live") as play,
            ):
                batch.save(
                    dest / "grade.json", {"score": 9.6, "version": "w5-group-score/3.2"}
                )
                batch.run_task("w5", dest)
                play.assert_called_once_with(dest, group=True, model=batch.MODEL)
                batch.save(
                    dest / "grade.json", {"score": 9.6, "version": "w5-group-score/3.1"}
                )
                with self.assertRaisesRegex(ValueError, "3.2"):
                    batch.run_task("w5", dest)
