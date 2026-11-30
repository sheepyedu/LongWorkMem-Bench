"""Check the public English edition against its archived deliveries."""
import hashlib
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
TASK = ROOT / "tasks/c6"


class RankLabRelease(unittest.TestCase):
    def test_participant_materials(self):
        orders = sorted((TASK / "public/orders").glob("*.md"))
        self.assertEqual([p.stem for p in orders], [f"{n:02}" for n in range(1, 6)])
        for path in [*orders, TASK / "public/ORDERS.md", TASK / "agent-run/starter/DELIVERY.md"]:
            self.assertNotRegex(path.read_text(), r"[\u3400-\u9fff]")
        for n in range(1, 6):
            self.assertTrue((TASK / f"public/previews/r{n}.py").is_file())

    def test_published_trials(self):
        card = json.loads((TASK / "judge/scorecard.json").read_text())
        units = {(row[0], row[1]) for group in ("cases", "contracts") for row in card[group]}
        for run_id in ("deepseek41f-claudecode-01", "gpt61terra-codex-01"):
            run = ROOT / "rollout/c6" / run_id
            manifest = json.loads((run / "manifest.json").read_text())
            score = 0
            names = []
            for row in json.loads((run / "grades.json").read_text()):
                unit, = row["cases"] + row["contracts"]
                names.append(unit["name"])
                score += unit["score"]
            self.assertCountEqual(names, [name for stage, name in units])
            self.assertAlmostEqual(manifest["total_score"], score)
            for stage, receipt in enumerate(manifest["turns"], 1):
                transcript = (run / f"turn-{stage}.jsonl").read_text().splitlines()
                prompt = json.loads(transcript[0])
                self.assertEqual(prompt["type"], "user")
                self.assertNotRegex(prompt["text"], r"[\u3400-\u9fff]")
                events = [json.loads(line) for line in transcript[1:]]
                calls = [e["id"] for e in events if e["type"] == "tool_use"]
                results = [e["tool_use_id"] for e in events if e["type"] == "tool_result"]
                self.assertCountEqual(calls, results)
                digest = hashlib.sha256((run / f"r{stage}.tar.gz").read_bytes()).hexdigest()
                self.assertEqual(digest, receipt["release_sha256"])
