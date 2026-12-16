import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from abc_v2.audit import aggregate, frac
from abc_v2.cases import build, oracle, dataset, judge
from abc_v2.counterfactual import fixed_field, treatments, single_prompt
from abc_v2.publish import public, html, load
from abc_v2.observe import grade_a, path


class Review(unittest.TestCase):
    def test_counterfactual_fields(self):
        c = build("G1", True)
        a = oracle(c)
        for k, f, v in [
            ("citations", "cite", []),
            ("decision", "intent", "TEAM"),
            ("execute", "execute", ["chen", "park"]),
        ]:
            r = dict(eligible=k, submitted={**a, f: v}, trace=dict(at={}))
            self.assertIn(f, single_prompt(c, r))
            self.assertIsNone(fixed_field(c, r, {})["repaired"])
            self.assertEqual(fixed_field(c, r, {f: a[f]})["repaired"], 1)
            self.assertEqual(r["submitted"][f], v)
            self.assertEqual(fixed_field(c, r, {f: v})["repaired"], 0)

    def test_supplement(self):
        for c in dataset().values():
            missing = c["groups"][-1]
            present = {k: {} for k in c["leaves"] if k not in missing}
            arms = treatments(c, dict(trace=dict(at=present)))
            self.assertIsNone(arms["repeat"])
            self.assertEqual(
                len(arms["unrelated"].encode()), len(arms["evidence"].encode())
            )
            self.assertIn(c["leaves"][missing[0]]["line"], arms["evidence"])
            self.assertFalse(any(k in arms["unrelated"] for k in c["leaves"]))
            with self.assertRaises(ValueError):
                treatments(c, dict(trace=dict(at=c["leaves"])))
        self.assertEqual(frac([None, False, True]), dict(n=1, d=2, excluded=1))

    def test_public_evidence_and_report(self):
        root = Path(__file__).resolve().parents[3] / "rollout" / "w13-abc-v2"
        if not (root / "run1.json").exists():
            self.skipTest("Requires the published pilot")
        ds = dataset()
        runs = [load(root / f"run{i}.json") for i in [1, 2]]
        for r in runs:
            self.assertEqual(aggregate(r["rows"]), r["summary"])
            self.assertEqual(len(r["twins"]), 6)
            for row in r["rows"]:
                c = ds[row["id"]]
                self.assertEqual(grade_a(c, row["free"]["answer"])["score"], row["A"])
                self.assertEqual(judge(c, row["submitted"]), row["verdict"])
                for e in row["events"]:
                    self.assertEqual(path(c, e["hits"]), e["path"])
                self.assertEqual(
                    row["trace"]["at"],
                    row["events"][row["trace"]["first_offset"]]["hits"],
                )
        with TemporaryDirectory() as d:
            out = Path(d)
            (out / "controls.json").write_bytes((root / "controls.json").read_bytes())
            public(out, runs, load(out / "controls.json"))
            html(out)
            for f in out.iterdir():
                self.assertEqual(f.read_bytes(), (root / f.name).read_bytes(), f.name)
