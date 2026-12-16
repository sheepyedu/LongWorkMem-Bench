"""Validate safe C7 receipt recovery without starting a model or relay."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


class ReceiptTests(unittest.TestCase):
    def recover(self, trial, result=None):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            files = root / "lwm-ranklab"
            if result is not None:
                (files / "trial").mkdir(parents=True)
                (files / "trial" / "result.json").write_text(json.dumps(result))
            process = subprocess.run(
                ["bash", str(Path(__file__).with_name("run-forward.sh")), "--receipt-only"],
                env={**os.environ, "GITHUB_WORKSPACE": str(root), "RUNNER_TEMP": str(root), "C7_TRIAL_ID": trial},
                check=False,
                capture_output=True,
                text=True,
            )
            if process.returncode:
                return process, None, None
            return (
                process,
                json.loads((files / "receipt.json").read_text()),
                json.loads((files / "partial.json").read_text()),
            )

    def test_all_enrolled_trials_recover_the_complete_verified_score(self):
        for trial in ("trial-01", "trial-02", "trial-03", "trial-04"):
            with self.subTest(trial=trial):
                raw = {
                    "status": "complete", "stage_code": "complete", "total": 25.5,
                    "seal_sha256": ["a" * 64] * 5,
                    "score_row_sha256": ["b" * 64] * 35,
                    "context_assertion": {"window": 272000, "percent": 90, "verified_invocations": 5},
                }
                process, receipt, _ = self.recover(trial, raw)
                self.assertEqual(process.returncode, 0, process.stderr)
                self.assertEqual(receipt, {"trial": trial, **raw})

    def test_trial_four_recovers_a_typed_failure_and_partial_seals(self):
        raw = {"status": "failed", "stage_code": "grade", "partial_seal_sha256": ["a" * 64] * 2}
        process, receipt, partial = self.recover("trial-04", raw)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(receipt, {"trial": "trial-04", "status": "failed", "stage_code": "grade"})
        self.assertEqual(partial, {"trial": "trial-04", "sealed_stages": 2, "seal_sha256": ["a" * 64] * 2})

    def test_incomplete_score_cannot_be_recovered_as_complete(self):
        raw = {"status": "complete", "stage_code": "complete", "total": 25.5}
        process, receipt, _ = self.recover("trial-04", raw)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(receipt["status"], "failed")
        self.assertNotIn("total", receipt)

    def test_an_unenrolled_identity_cannot_publish_a_receipt(self):
        process, _, _ = self.recover("trial-05")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("Unsupported C7 retry identity", process.stderr)
