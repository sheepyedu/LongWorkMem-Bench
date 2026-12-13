"""Run from this directory with python3 -B -m unittest test_controls."""
import copy
import json
import unittest

from compare import compare, load
from verify import HERE, summarize


class ControlTests(unittest.TestCase):
    def setUp(self):
        root = HERE / "baseline"
        self.receipts = json.loads((root / "receipts.json").read_text())
        self.histograms = json.loads((root / "histograms.json").read_text())
        self.runs = self.receipts["runs"]

    def test_identity(self):
        reference = load(HERE / "baseline")
        changes = compare(reference, summarize(self.receipts, self.histograms))
        self.assertEqual(changes["anchor"]["change_pct"]["weighted"], 0)
        self.assertTrue(all(not row["flipped"] for row in changes["rank"].values()))

    def test_rank_flip(self):
        a = load(HERE / "baseline")
        b = copy.deepcopy(a)
        b["medians"]["anchor"]["weighted"] *= 2
        self.assertTrue(compare(a, b)["rank"]["weighted"]["flipped"])

    def test_output_mismatch(self):
        self.runs["anchor-count-2"]["output"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "input/output"):
            summarize(self.receipts, self.histograms)

    def test_wrong_image(self):
        self.receipts["host"]["image"] = "latest"
        with self.assertRaisesRegex(ValueError, "host"):
            summarize(self.receipts, self.histograms)

    def test_missing_repeat(self):
        del self.runs["baseline-native-3"]
        with self.assertRaisesRegex(ValueError, "receipts"):
            summarize(self.receipts, self.histograms)

    def test_short_pairing(self):
        self.runs["anchor-official-3"]["cases"][0]["pairs_ms"].pop()
        with self.assertRaisesRegex(ValueError, "official"):
            summarize(self.receipts, self.histograms)

    def test_score_mismatch(self):
        self.runs["anchor-official-1"]["cases"][0]["score"] = 0
        with self.assertRaisesRegex(ValueError, "score"):
            summarize(self.receipts, self.histograms)

    def test_missing_histogram(self):
        del self.histograms["baseline-count-1"]
        with self.assertRaisesRegex(ValueError, "histograms"):
            summarize(self.receipts, self.histograms)

    def test_duplicate_bin(self):
        bins = self.histograms["anchor-count-3"]
        bins.append(bins[0])
        with self.assertRaisesRegex(ValueError, "histogram"):
            summarize(self.receipts, self.histograms)
