from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s1v2 import corpus, pipeline
from tasks.s1v2.circuit import Circuit


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.c = Circuit()

    def test_full_export_merge_and_blind_redaction(self):
        pipeline.export_workspaces(self.root)
        path = self.root / "corpus.json"
        report = pipeline.merge_and_lint(self.root / "translate_part_a.json", self.root / "translate_part_b.json", path)
        self.assertTrue(report["ok"], report)
        pipeline.export_blind_packets(path, self.root / "blind")
        for part, names in pipeline.PARTS.items():
            packet = json.loads((self.root / "blind" / f"blind_{part}.json").read_text())
            self.assertEqual([d["desk"] for d in packet["districts"]], list(names))
            for district in packet["districts"]:
                self.assertEqual(set(district), {"desk", "opening_roster", "messages"})
                for m in district["messages"]:
                    self.assertEqual(set(m), {"desk", "shift", "msg_id", "channel", "text"})
                    self.assertNotIn("archive_status", m["text"])
                    self.assertNotRegex(m["text"], r"\bC\d{3}\b")

    def test_linter_rejects_leaks_and_bad_channels(self):
        rows = corpus.default_rows(self.c.districts)
        self.assertTrue(corpus.lint(self.c.districts, rows)["ok"])
        cases = []
        changed = deepcopy(rows); changed[0]["channel"] = "unplanned"; cases.append(changed)
        changed = deepcopy(rows); changed.append(changed[0]); cases.append(changed)
        changed = deepcopy(rows); changed.pop(); cases.append(changed)
        for bad in (" Papa-one", " Foxtrot 4", " P one", " desk W", " C013"):
            changed = deepcopy(rows)
            next(r for r in changed if r["channel"] == "email")["text"] += bad
            cases.append(changed)
        d = next(iter(self.c.districts.values()))
        command = next(x for x in d.commands if x.kind == "approve_ref_only")
        changed = deepcopy(rows)
        next(r for r in changed if r["desk"] == d.desk and r["msg_id"] == command.msg_id)["text"] += " " + command.value
        cases.append(changed)
        for rows in cases:
            self.assertFalse(corpus.lint(self.c.districts, rows)["ok"])

    def test_hash_guarded_patches(self):
        rows = corpus.default_rows(self.c.districts)
        corpus.write(self.root / "corpus.json", rows)
        row = next(r for r in rows if r["channel"] == "slip")
        patch = dict(desk=row["desk"], msg_id=row["msg_id"], original_sha256=corpus.digest(row["text"]), text=row["text"] + " Filed.")
        corpus.write(self.root / "patch.json", [patch])
        loaded = corpus.load(self.c.districts, self.root / "corpus.json", self.root / "patch.json")
        self.assertIn(patch["text"], [r["text"] for r in loaded])
        patch["original_sha256"] = "0" * 64
        corpus.write(self.root / "patch.json", [patch])
        with self.assertRaises(ValueError):
            corpus.load(self.c.districts, self.root / "corpus.json", self.root / "patch.json")

    def test_blind_diff_correct_changed_ambiguous_missing_duplicate(self):
        pipeline.export_workspaces(self.root)
        rows = [dict(desk=d.desk, msg_id=m.msg_id, reviewer_ambiguous_flag=False,
                     operations=[pipeline.semantics(c) for c in d.commands if c.msg_id == m.msg_id])
                for d in self.c.districts.values() for m in d.messages]
        path = self.root / "extraction.json"
        corpus.write(path, dict(messages=rows))
        result = pipeline.diff_blind_audit(self.root / "meta_ground_truth.json", path)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["passed"]), 144)
        for mutation in ("value", "status", "ambiguous", "missing", "duplicate"):
            altered = deepcopy(rows)
            if mutation == "value":
                altered[0]["operations"][0]["value"] = "incorrect"
            elif mutation == "status":
                altered[0]["operations"][0]["status"] = "approved"
            elif mutation == "ambiguous":
                altered[0]["reviewer_ambiguous_flag"] = True
            elif mutation == "missing":
                altered.pop()
            else:
                altered.append(altered[0])
            corpus.write(path, dict(messages=altered))
            self.assertFalse(pipeline.diff_blind_audit(self.root / "meta_ground_truth.json", path)["ok"])

    def test_voice_normalization(self):
        for value in ("Papa-one", "P one", "P-1", "P1"):
            self.assertEqual(pipeline.canonical_value(value, "kit"), "P1")
        self.assertEqual(pipeline.canonical_value("Foxtrot four", "kit"), "F4")

    def test_single_shard_audit_requires_all_declared_districts(self):
        pipeline.export_workspaces(self.root)
        names = pipeline.PARTS["part_a"]
        rows = [dict(desk=d.desk, msg_id=m.msg_id, reviewer_ambiguous_flag=False,
                     operations=[pipeline.semantics(c) for c in d.commands if c.msg_id == m.msg_id])
                for d in self.c.districts.values() if d.desk in names for m in d.messages]
        path = self.root / "extraction.json"
        corpus.write(path, dict(districts=names, messages=rows))
        self.assertTrue(pipeline.diff_blind_audit(self.root / "meta_ground_truth.json", path)["ok"])
        corpus.write(path, dict(districts=names, messages=[r for r in rows if r["desk"] != names[0]]))
        self.assertFalse(pipeline.diff_blind_audit(self.root / "meta_ground_truth.json", path)["ok"])


if __name__ == "__main__":
    unittest.main()
