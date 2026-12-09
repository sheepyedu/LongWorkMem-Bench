import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import queue_extension as ext
from scripts import variance_batch as batch


class W6Queue(unittest.TestCase):
    def test_twelve_windows_and_fixed_instance(self):
        jobs = list(batch.jobs())
        self.assertEqual(len(set(jobs)), 192)
        self.assertEqual([r for t, r in jobs if t == "w6"], list(range(1, 17)))
        self.assertEqual(batch.TURNS["w6"], 12)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            batch.save(
                dest / "grade.json", {"version": "w6-close-score/3", "score": 76}
            )
            meta = dict(
                status="complete",
                instance="17217/A",
                material="w6-industrial-en/1.3",
                scoring="w6-close-score/3",
                turns=[{"turn": i} for i in range(1, 13)],
            )
            batch.save(dest / "manifest.json", meta)
            with (
                patch.dict(
                    "os.environ", {"LWM_QWEN_BASE": "http://127.0.0.1:19148/v1"}
                ),
                patch("tasks.w6.run.live") as live,
            ):
                batch.run_task("w6", dest)
                live.assert_called_once_with(dest, route="local-qwen")
                meta["turns"].pop()
                batch.save(dest / "manifest.json", meta)
                with self.assertRaisesRegex(ValueError, "twelve"):
                    batch.run_task("w6", dest)

    def test_tail_seat_can_borrow_but_nested_seat_cannot(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for task in ("w2", "w6"):
                (work / task).mkdir()
            batch.save(work / "extension-w6.json", {"task": "w6"})
            batch.save(work / "w6/01.json", {"status": "queued"})
            with patch.object(ext, "execute", return_value=True) as execute:
                batch.save(work / "w2/01.json", {"sessionOwner": "C1/4"})
                ext.before_session("w2", work / "w2/01")
                execute.assert_not_called()
                batch.save(work / "w2/01.json", {"sessionOwner": "tail"})
                ext.before_session("w2", work / "w2/01")
                execute.assert_called_once_with(work, {"task": "w6"}, "W2/1")
