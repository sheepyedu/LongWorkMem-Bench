import csv
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest

from tasks.s9.claude import CONTEXT
from tasks.s9.seat import digest
from tasks.s9.trajectory import RELEASE, verify, verify_release


class FinalArchiveTests(unittest.TestCase):
    def test_public_brief_and_both_runs_match_the_collection(self):
        task = Path(__file__).resolve().parents[1]
        self.assertEqual((task / "PLAYER.md").read_text(), CONTEXT + "\n")
        release = json.loads((RELEASE / "results.json").read_text())
        calibration = json.loads((RELEASE / "calibration.json").read_text())
        self.assertEqual(release["acceptance_material"], calibration["material"])
        for run in release["runs"].values():
            self.assertEqual(run["images"], calibration["isolation"]["image_digests"])
        self.assertEqual(calibration["archive_verification"]["identical_control_runs"], 210)

    def test_provider_charges_and_request_hashes_match_each_window(self):
        release = json.loads((RELEASE / "results.json").read_text())
        with (RELEASE / "usage.csv").open() as stream:
            ledger = list(csv.DictReader(stream))
        self.assertEqual(len(ledger), 196)
        self.assertEqual({r["player"] for r in ledger}, set(release["runs"]))
        for player, run in release["runs"].items():
            with self.subTest(model=player):
                rows = [r for r in ledger if r["player"] == player]
                self.assertEqual([int(r["request"]) for r in rows], list(range(1, run["provider_requests"] + 1)))
                self.assertEqual(digest([r["wire_sha256"] for r in rows]), run["wire_sha256"])
                self.assertEqual([int(r["request"]) for r in rows if r["summary"] == "1"],
                                 [s["request"] for s in run["summary_adoptions"]])
                for r in rows:
                    self.assertEqual(int(r["input_tokens"]) + int(r["output_tokens"]), int(r["total_tokens"]))
                for w in run["windows"]:
                    subset = [r for r in rows if int(r["window"]) == w["window"]]
                    self.assertEqual(len(subset), w["provider_requests"])
                    for source, key in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                                        ("total_tokens", "total_tokens")):
                        self.assertEqual(sum(int(r[source]) for r in subset), w["tokens"][key])
                cached = [int(r["cached_input_tokens"]) for r in rows if r["cached_input_tokens"]]
                self.assertEqual(sum(cached) if cached else None, run["usage"]["cached_tokens"])

    def test_changed_commentary_and_changed_returns_are_detected(self):
        with TemporaryDirectory() as tmp:
            copied = copytree(RELEASE / "trajectories/deepseek", Path(tmp) / "game")
            file = copied / "w01.jsonl"
            original = file.read_text()
            rows = [json.loads(line) for line in original.splitlines()]
            next(r for r in rows if r["event"] == "assistant")["text"] = "Changed player report."
            file.write_text("".join(json.dumps(r) + "\n" for r in rows))
            with self.assertRaisesRegex(ValueError, "differs from the frozen release"):
                verify_release(copied)
            rows = [json.loads(line) for line in original.splitlines()]
            next(r for r in rows if r["event"] == "return")["result"] = {"ok": True, "value": {}}
            file.write_text("".join(json.dumps(r) + "\n" for r in rows))
            with self.assertRaisesRegex(ValueError, "Public tool result differs"):
                verify(copied)
            file.unlink()
            with self.assertRaisesRegex(ValueError, "24 window files"):
                verify(copied)
