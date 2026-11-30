"""Check that DSH reports preserve C5 scores and missing measurements."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

from plugins.dsh import compare
from tasks.c5 import scenario


IMAGE = "sha256:recorded-image"
SCORE = {
    "version": scenario.VERSION,
    "total": 60,
    "tracks": {"new": 24, "continued": 27, "regression": 9},
    "shifts": {"1": [{"name": "first check", "earned": 6}]},
}


class CompareTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def run_folder(self, name, sealed=8, status="complete", **metadata):
        root = self.root / name
        (root / "dsh").mkdir(parents=True)
        scenario.write(root / "dsh/run.json", {
            "task": "c5", "taskVersion": scenario.VERSION, "shifts": 8,
            "stopAfter": 8 if status != "short" else sealed,
            "provider": "deepseek-official", "model": "deepseek-v4-flash",
            "image": IMAGE, "status": status, "elapsedSeconds": 17.5,
            "usage": {"totalTokens": 240}, **metadata,
        })
        scenario.write(root / "manifest.json", {
            "version": scenario.VERSION, "turn": min(sealed + 1, 8), "sealed": sealed,
        })
        return root

    @patch.object(compare, "grade", return_value=SCORE)
    def test_complete_run_uses_the_recorded_image_for_both_replays(self, grade):
        root = self.run_folder("official")
        row = compare.summarize(root, verify=True)
        self.assertEqual(row, (
            "official", "deepseek-official", "deepseek-v4-flash", "complete",
            "8/8", 60, 24, 27, 9, 17.5, 240,
        ))
        self.assertEqual(grade.call_args_list, [call(root, IMAGE), call(root, IMAGE)])

    @patch.object(compare, "grade")
    def test_verify_detects_changed_checks_even_when_totals_match(self, grade):
        changed = {**SCORE, "shifts": {"1": [{"name": "first check", "earned": 0}]}}
        grade.side_effect = [SCORE, changed]
        with self.assertRaises(ValueError):
            compare.summarize(self.run_folder("changed"), verify=True)

    @patch.object(compare, "grade")
    def test_short_and_interrupted_runs_have_no_grade(self, grade):
        for status in ("short", "incomplete"):
            with self.subTest(status=status):
                root = self.run_folder(status, sealed=2, status=status, usage={"totalTokens": None})
                row = compare.summarize(root, verify=True)
                self.assertEqual(row[3:], (status, "2/8", None, None, None, None, 17.5, None))
        grade.assert_not_called()

    @patch.object(compare, "grade")
    def test_cli_puts_zero_scores_and_short_runs_in_the_same_table(self, grade):
        grade.return_value = {**SCORE, "total": 0, "tracks": {name: 0 for name in SCORE["tracks"]}}
        official = self.run_folder("official")
        short = self.run_folder("second", 2, "short", provider="lab-chat", model="model-b")
        stdout = StringIO()
        with redirect_stdout(stdout):
            compare.main([str(official), str(short)])
        rows = [
            [cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in stdout.getvalue().splitlines() if line.startswith("|")
        ]
        self.assertEqual(rows[0], [
            "Run", "Provider", "Model", "Status", "Shifts", "Score", "New",
            "Continued", "Regression", "Seconds", "Tokens",
        ])
        self.assertEqual(rows[2][:9], [
            "official", "deepseek-official", "deepseek-v4-flash", "complete", "8/8",
            "0", "0", "0", "0",
        ])
        self.assertEqual(rows[3][:5], ["second", "lab-chat", "model-b", "short", "2/8"])
        grade.assert_called_once_with(official.resolve(), IMAGE)
