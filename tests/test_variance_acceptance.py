import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import variance_acceptance as gate
from scripts import variance_batch as batch
from tasks.w1 import claude


def snapshot():
    rows = [dict(task=t.upper(), repeat=i, score=0, status="scored", revision="test",
                 turns=batch.TURNS[t], plannedTurns=batch.TURNS[t], compactWindow=200000)
            for t in gate.TASKS for i in range(1, 17)]
    return dict(batch=gate.BATCH, model=batch.MODEL, language="en", repeats=16, runs=rows)


class WindowIncident(unittest.TestCase):
    def test_public_evidence_is_not_a_completed_batch(self):
        result = gate.accept()
        self.assertEqual((result["failures"], result["slots"], result["scored"]), (36, 112, 0))
        self.assertEqual(result["runs"][0]["overBy"], 29)
        self.assertFalse(result["accepted"])

    def test_extensions_do_not_change_scope_and_zero_is_valid(self):
        data = snapshot()
        data["runs"].append(dict(task="C7", repeat=1))
        data["runs"][-2].update(compactWindow=None)
        result = gate.accept(data)
        self.assertEqual(result["scored"], 112)
        self.assertFalse(result["accepted"])
        groups = result["summary"][-1]["groups"]
        self.assertEqual([d["n"] for d in groups], [1, 15])
        self.assertIsNone(groups[0]["variance"])
        self.assertEqual(groups[1]["variance"], 0)

    def test_malformed_or_partial_scores(self):
        data = snapshot()
        cases = [dict(score=x) for x in (True, -1, 101, float("nan"), None, float("inf"))]
        cases += [dict(complete=False), dict(valid=False), dict(turns=1), dict(compactWindow=1)]
        for row, bad in zip(data["runs"], cases):
            row.update(bad)
        data["runs"][-1].update(status="failed", failureKind="timeout")
        result = gate.accept(data)
        self.assertEqual(result["scored"], 112 - len(cases) - 1)
        self.assertEqual(result["runs"][-1]["status"], "timeout")
        json.dumps(result, allow_nan=False)

    def test_invalid_grade_does_not_poison_report(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"w1/01").mkdir(parents=True)
            batch.save(root/"w1/01.json", dict(status="scored"))
            for grade in ({}, [], dict(total=False), dict(total=0, valid=False), dict(total=float("nan"))):
                batch.save(root/"w1/01/grade.json", grade)
                report = batch.report(root)
                self.assertEqual(report["summary"][0]["n"], 0)
                self.assertEqual(report["runs"][0]["status"], "invalid")

    def test_duplicate_or_foreign_batch_rejected(self):
        data = snapshot()
        for field in ("batch", "language", "model"):
            with self.assertRaises(ValueError):
                gate.accept({**data, field: "other"})
        data["runs"].append(data["runs"][0])
        with self.assertRaises(ValueError):
            gate.accept(data)

    def test_verified_replay_requires_source_logs_and_matching_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / gate.BATCH
            data = snapshot()
            failures = {}
            for slot, row in zip(gate.SLOTS, data["runs"]):
                source = root / slot
                source.parent.mkdir(parents=True, exist_ok=True)
                log = source.with_suffix(".log")
                log.write_text(slot)
                if slot in gate.incident():
                    failures[slot] = dict(logSha256=gate.sha(log))
                run = root/"recovery"/slot
                run.mkdir(parents=True)
                batch.save(run.with_suffix(".json"), row)
                batch.save(run/"grade.json", dict(total=0, complete=True, completed=38))
                nested = run/"session" if slot.startswith("s1/") else run
                nested.mkdir(exist_ok=True)
                batch.save(nested/"manifest.json", dict(model=batch.MODEL))
            def grade(task, run):
                self.assertFalse(run.is_relative_to(root))
                return dict(total=0, complete=True, completed=38)
            with patch.object(gate, "incident", return_value=failures), patch.object(gate, "replay", grade):
                self.assertTrue(gate.accept(data, root)["accepted"])
                # Equal totals cannot substitute a 3.4 grade for an archived S1 result.
                old = root / "recovery/s1/01/grade.json"
                grade = batch.read(old)
                batch.save(old, dict(grade, scoring="s1v2-closedloop-score/3.4"))
                self.assertFalse(gate.accept(data, root)["accepted"])
                batch.save(old, grade)
                (root/"w1/01.log").write_text("different")
                self.assertFalse(gate.accept(data, root)["accepted"])
                batch.save(root/"recovery/w1/01/grade.json", dict(total=91))
                self.assertEqual(gate.accept(data, root)["replayed"], 111)

    def test_effective_window_is_consistent_in_both_native_settings(self):
        for explicit, expected in ((None, 200000), (160000, 160000)):
            gw = SimpleNamespace(base="fixture", token="fixture", model=batch.MODEL, count=0)
            def invoke(argv, **kwargs):
                self.assertEqual(json.loads(argv[argv.index("--settings") + 1])["autoCompactWindow"], expected)
                self.assertEqual(kwargs["env"]["CLAUDE_CODE_AUTO_COMPACT_WINDOW"], str(expected))
                kwargs["stdout"].write('{"type":"result"}\n')
                gw.count += 1
                return SimpleNamespace(returncode=0)
            with TemporaryDirectory() as tmp, patch.dict(os.environ, LWM_AUTO_COMPACT_WINDOW="200000"), \
                    patch.object(claude.shutil, "which", return_value="fixture"), \
                    patch.object(claude.subprocess, "run", side_effect=invoke):
                run = Path(tmp)
                (run / "trace").mkdir()
                self.assertEqual(claude.run_claude(run, 1, gw, "test", "prompt", run, config={},
                                 context="test", allowed=set(), first_session=True, compact_window=explicit), 1)
