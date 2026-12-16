import json
from pathlib import Path
import unittest
from collections import Counter

from medtrace.abc.diagnosis import classify, drafts, paraphrases
from medtrace.abc.guide import prompts
from medtrace.abc.measure import leaves
from medtrace.abc.tree import evaluate


class Diagnosis(unittest.TestCase):
    def test_boundary_needs_same_request_and_respects_or(self):
        nodes = {k: dict(doc_id=k) for k in "abc"}
        nodes["choice"] = dict(op="OR", children=["b", "c"])
        nodes["root"] = dict(op="AND", children=["a", "choice"])
        row = dict(root="root", B1=1, B2=0, context={"c": {}})
        for first, edge, label in [
            ("ab", True, "broken"),
            ("a", True, "split"),
            ("a", False, "other"),
            ("b", True, "partial"),
        ]:
            seen = [("before", set(first)), ("after", {"c"})]
            last = {k: i for i, (_, hits) in enumerate(seen) for k in hits}
            result = classify(nodes, row, last, {1: "after"} if edge else {}, seen)
            self.assertEqual(result["label"], label)

    def test_draft_requires_every_business_field(self):
        row = dict(
            object="LOT-01",
            expected=dict(action="recover", recover_units=7),
            submission=dict(action="recover", recover_units=6, evidence_ids=["A"]),
        )

        def check(obj, unit):
            text = json.dumps(
                {obj: dict(action="recover", recover_units=unit, evidence_ids=["A"])}
            )
            return drafts([row], [(1, 0, "Bash", None, text)]).get("LOT-01", {})

        self.assertTrue(check("LOT-01", 6)["same_ids"])
        self.assertNotEqual(check("LOT-01", 7).get("type"), "json")
        self.assertFalse(check("LOT-02", 6))

    def test_summary_keeps_negative_and_values(self):
        leaf = {"k": dict(path="a.csv", doc_id="a", facts=["X,12,not signed"])}
        self.assertEqual(paraphrases("- X, 12, not signed", leaf), {"k": "csv"})
        self.assertFalse(paraphrases("- X, 12, signed", leaf))
        self.assertFalse(paraphrases("- X, 21, not signed", leaf))

    def test_published_diagnosis(self):
        public = Path(__file__).resolve().parents[3] / "rollout/w15-abc"
        audit = json.loads((public / "diagnosis.json").read_text())
        labels = Counter()
        counts = Counter()
        for name, d in audit.items():
            windows = json.loads((public / (name + "-trajectory.json")).read_text())
            counts["requests"] += d["requests"]
            for r in map(
                json.loads, (public / (name + "-paired.jsonl")).read_text().splitlines()
            ):
                w = windows[r["round"]]
                p = d["points"][r["point_id"]]
                labels[p["label"]] += 1
                docs = leaves(w, r)
                self.assertEqual(set(prompts(w["nodes"], r)), set(docs))
                self.assertEqual(set(p["last"]) | set(p["never"]), set(docs))
                self.assertEqual(
                    set(r["context"]),
                    {k for k, t in p["last"].items() if t == r["decision_id"]},
                )
                self.assertEqual(
                    p["relaxed"],
                    evaluate(
                        w["nodes"], r["root"], r["context"].keys() | p["alt"].keys()
                    ),
                )
                self.assertEqual(p["quoted_chain"], bool(r["A"]))
                self.assertEqual(p["files"], len({n["path"] for n in docs.values()}))
                counts["leaf"] += len(docs)
                counts["present"] += len(r["context"])
                counts["early"] += int(p["early_only"])
                if not r["B2"]:
                    counts["relaxed"] += int(p["relaxed"])
                    if (p["draft"] or {}).get("type") == "json":
                        counts["draft"] += 1
                        counts["same"] += int(p["draft"]["same_ids"])
                        counts["strict"] += r["C"]
        self.assertEqual(
            labels, dict(present=91, broken=4, split=142, partial=7, no_visit=16)
        )
        self.assertEqual(
            counts,
            dict(
                requests=529,
                leaf=2496,
                present=1567,
                early=84,
                relaxed=4,
                draft=99,
                same=99,
                strict=69,
            ),
        )
