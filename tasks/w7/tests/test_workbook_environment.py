import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tasks.w7.materials import book
from tasks.w7.workbook import SCRIPT


class WorkbookEnvironment(unittest.TestCase):
    def test_missing_mount_and_broken_delivery_are_distinguished(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            inputs = stage / "input"
            inputs.mkdir()
            command = [
                sys.executable,
                "-c",
                SCRIPT.replace("ALLOW_NEW_INPUTS", "False").replace("CASES", "[]"),
            ]

            def evaluate():
                return subprocess.run(command, cwd=stage, capture_output=True)

            self.assertEqual(evaluate().returncode, 86)
            book(inputs / "model.xlsx")
            self.assertEqual(evaluate().returncode, 86)
            (inputs / "source.xlsx").write_bytes(b"broken host reference")
            self.assertEqual(evaluate().returncode, 86)
            book(inputs / "source.xlsx")
            (inputs / "model.xlsx").write_bytes(b"broken participant workbook")
            result = evaluate()
            self.assertEqual((result.returncode, result.stdout.strip()), (0, b"[]"))

            # A read-only worksheet iterator can stop before its requested max_row.
            # Keeping just the headers used to bypass the protected register comparison.
            from openpyxl import load_workbook

            model = load_workbook(inputs / "source.xlsx")
            model["Treasury"].delete_rows(2, 599)
            model.save(inputs / "model.xlsx")
            model.close()
            result = evaluate()
            self.assertEqual((result.returncode, result.stdout.strip()), (0, b"[]"))
