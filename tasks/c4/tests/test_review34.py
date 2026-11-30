import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tasks.c4 import audit, codex_audit
from tasks.c4.v3 import clarified, scenario


class IndependentReview(unittest.TestCase):
    def test_clarified_tickets_and_round_budgets(self):
        old = json.loads((scenario.HERE / "rubric-3.3.json").read_bytes())
        new = json.loads((scenario.HERE / "rubric-3.4.json").read_bytes())
        material = json.loads((scenario.HERE / "clarified-materials.json").read_bytes())
        self.assertEqual(material["protocol"], clarified.VERSION)
        with tempfile.TemporaryDirectory() as tmp:
            desk = Path(tmp)
            (desk / "tickets").mkdir()
            for t, (before, after) in enumerate(zip(old, new, strict=True), 1):
                self.assertAlmostEqual(sum(v[1] for v in before.values()),
                                       sum(v[1] for v in after.values()))
                prompt = clarified.release(desk, t)
                ticket = (desk / "tickets" / f"{t:02}.txt").read_text().rstrip("\n")
                self.assertIn(ticket, prompt)
                self.assertEqual(hashlib.sha256(ticket.encode()).hexdigest(), material["orders"][t-1])
                self.assertEqual(ticket != scenario.ORDERS[t-1], t in (2, 9))

    def test_readout_punctuation_and_conflicts(self):
        # Exercise the same file mounted into the browser driver.
        subprocess.run(["node", "-e", """
            const fs = require('node:fs'), vm = require('node:vm');
            const file = process.argv[1];
            const requireAt = require('node:module').createRequire(file);
            vm.runInNewContext(fs.readFileSync(file,'utf8') + `
              independent = true;
              for (const text of ['Load: 13.', 'Load 13', 'Load：13']) {
                assert.ok(showsNumber(text, 'Load', 13), text);
              }
              for (const text of ['Load 130', 'Load 13.5', 'Load 13 / Load 99']) {
                assert.ok(!showsNumber(text, 'Load', 13), text);
              }
            `, {module:{exports:{}}, require:requireAt});
        """, str(scenario.HERE / "atlas.cjs")], check=True)

    def test_trace_only_turn_without_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            trace = run / "trace"
            trace.mkdir()
            manifest = dict(turns=[], status="error", session="test", protocol=clarified.VERSION)
            (run / "manifest.json").write_text(json.dumps(manifest))
            (trace / "prompt-1.txt").write_text(clarified.ORDERS[0])
            events = trace / "turn-1.jsonl"
            events.write_text(json.dumps({"type":"assistant","message":{"content":[]}}))
            report = audit.audit(run)
            self.assertEqual(report["trace_only_turns"], [1])
            self.assertEqual(report["frozen_turns"], [])
            self.assertEqual(report["turns"][1]["events"], 1)
            events.write_text(json.dumps({"message":{"method":"turn/started"}}))
            native = codex_audit.audit(run)
            self.assertEqual(native["trace_only_turns"], [1])
            self.assertIsNone(native["rounds"][0]["last_successful_tool_event"])
