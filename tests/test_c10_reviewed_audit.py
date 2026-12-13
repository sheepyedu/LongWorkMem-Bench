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


class NativeShellAuditTest(unittest.TestCase):
    def test_latin_escape_decoder_does_not_unescape_shell_syntax(self):
        from scripts.c10_claude.audit import decode_latin_escapes

        source = r"printf 'Jos\u00e9 \u0027 \u000a \\u00e9 \u2028'"
        self.assertEqual(decode_latin_escapes(source), r"printf 'José \u0027 \u000a \\u00e9 \u2028'")
