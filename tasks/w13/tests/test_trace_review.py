import tempfile
from pathlib import Path
import unittest
from collections import Counter

from trace_review import packet_sources
from wallguard.abc_client import digest
from wallguard.experiment import contract, load
from wallguard.measure import correct
from wallguard.report import explain, report
from wallguard.tree import ROOT, closure


class TraceReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree, cls.qa = contract()
        cls.guide = explain(cls.tree)
        cls.points = {p["point_id"]: p for p in cls.tree["points"]}

    def test_full_packet_path_content_and_visibility(self):
        nodes = {"one": dict(path="registers/a", visible_round=2)}
        files = {"registers/a": "paper\n"}
        exact = "--- BEGIN /desk/registers/a ---\npaper\n--- END ---"

        def found(text, role="user", window="W02"):
            raw = {"messages": [{"role": role, "content": text}]}
            return packet_sources(raw, window, "000001", nodes, files)

        self.assertIn("one", found(exact))
        self.assertFalse(found(exact, "assistant"))
        self.assertFalse(found(exact, window="W01"))
        self.assertFalse(found(exact.replace("/a ", "/b ")))
        self.assertFalse(found(exact.replace("paper", "partial")))
        self.assertFalse(found("paper"))

    def test_business_labels_and_physical_sizes(self):
        self.assertEqual(len({p["title"] for p in self.points.values()}), 121)
        self.assertEqual(len(self.guide["files"]), 165)
        self.assertEqual(self.guide["bytes"], 45673)
        for q in self.qa:
            p = self.points[q["point_id"]]
            self.assertEqual(set(q["nodes"]), closure(self.tree["nodes"], p["root"]))
            sizes = {}
            for k in p["leaves"]:
                n = self.tree["nodes"][k]
                self.assertRegex(n["title"], "[一-龥]")
                sizes[n["path"]] = len(self.guide["files"][n["path"]].encode())
            self.assertEqual(sum(sizes.values()), p["size"])
        point = self.points["W05-REQ-12"]
        self.assertEqual(
            (len(point["leaves"]), len(point["paths"]), point["size"]), (8, 6, 3124)
        )

    def test_published_diagnostics_from_public_observations(self):
        root = ROOT.parents[1] / "rollout/w13-abc"
        if not (root / "trace-review.json").is_file():
            self.skipTest("published observations not mounted")
        review = load(root / "trace-review.json")
        for j, name in enumerate(("run1", "run2")):
            inp = root / (name + ".json")
            entry = review[name]
            self.assertEqual(entry["sha256"], digest(inp))
            run = load(inp)
            origins = Counter()
            sources = 0
            for w in run["windows"]:
                for v in w["observations"]:
                    r = v["pair"]
                    p = self.points[r["point_id"]]
                    x = entry["rows"][r["point_id"]]
                    self.assertEqual(x["source"], correct(self.tree, p, v["Ahits"]))
                    self.assertEqual(x["exact"], x["source"])
                    sources += x["source"]
                    self.assertEqual(x["draft"], r["B2"])
                    self.assertEqual(x["literal"], v.get("literal", v)["pair"]["B2"])
                    self.assertFalse(x["unmatched_history"])
                    self.assertEqual(x["history"], 1)
                    for k in x["pushed"]:
                        self.assertLessEqual(entry["packets"][k]["round"], r["round"])
                    if not r["B1"] and r["B2"]:
                        self.assertTrue(set(x["new"]) <= set(x["pushed"]))
                        channels = {v["B2"][k]["source"] for k in x["new"]}
                        self.assertEqual(len(channels), 1)
                        origins[channels.pop()] += 1
            self.assertEqual(sources, 111)
            self.assertEqual(origins, Counter(user=(15, 18)[j], summary=(1, 4)[j]))
        cf = review["run2"]["rows"]["W05-REQ-12"]
        self.assertEqual(cf["cf_missing"], ["DEL-313"])
        self.assertEqual([a["after"]["req_id"] for a in cf["cf1_changes"]], ["REQ-14"])

    def test_mismatched_publication_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "trace-review.json").write_text('{"run1":{"sha256":"wrong"}}')
            (root / "run1.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "fingerprints differ"):
                report(root / "report.html", [{"run_id": "run1"}])
