import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tasks.c10.train.pilot import grade
from tasks.flagship.run_codex import freeze_digest


class ReviewedPublicationTest(unittest.TestCase):
    def test_observer_error_does_not_publish_intermediate_score(self):
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory)/"submission";run.mkdir()
            (run/"manifest.json").write_text(json.dumps({"freeze_sha256":freeze_digest({})}))
            def fail(config,scratch,manifest):
                (scratch/"grading").mkdir()
                (scratch/"grading/score.json").write_text('{"total":12}')
                raise RuntimeError("observer unavailable")
            with patch("tasks.c10.train.pilot.verify"),patch("tasks.c10.train.pilot._grade_into",side_effect=fail):
                with self.assertRaisesRegex(RuntimeError,"observer unavailable"):grade({},run)
            self.assertFalse((run/"grading").exists())
            self.assertEqual(list(run.iterdir()),[run/"manifest.json"])
