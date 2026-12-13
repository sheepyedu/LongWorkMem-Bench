import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tasks.s1.circuit import Circuit, read_command
from tasks.s1.circuit_review import review
from tasks.s1.english import retry_message
from tasks.s1.tests.english_roster import play_public


class EnglishReviewTest(unittest.TestCase):
    def test_review_uses_the_manifest_language(self):
        circuit = Circuit(17217, "A", 10, 2, 2, version=3, language="en")
        result = circuit.score(play_public(circuit))
        meta = dict(seed=17217, variant="A", desks=10, level=2, qualifiers=2, language="en",
                    score_version=3, parser_version=5, status="complete")
        with tempfile.TemporaryDirectory() as tmp, patch("tasks.s1.circuit_review.audit",
                                                        return_value=dict(result, usage={})):
            root = Path(tmp)
            (root/"manifest.json").write_text(json.dumps(meta))
            (root/"grade.json").write_text(json.dumps(result))
            summary = review(root)
        self.assertEqual(summary["score"], 100)
        self.assertEqual(summary["turns"], 80)
        self.assertLess(summary["stock_only"], 100)
        self.assertGreater(summary["historical_fields"][1], 0)
        self.assertEqual(*summary["historical_fields"])

    def test_malformed_orders_retry_only_on_new_parser(self):
        for row in ([], "bad", ["P1", "20", True, "West"], [[], 1, 2, 3], {"final": [1, 2, 3, 4]}):
            for command in ({"12": row}, {"orders": {"12": row}}):
                text = json.dumps(command)
                self.assertEqual(read_command(text, 4), {"orders": {"12": row}})
                with self.assertRaises(ValueError) as exc:
                    read_command(text, 5)
                self.assertIn("four-element array", retry_message(exc.exception, "en"))

    def test_valid_shape_does_not_disclose_wrong_contents(self):
        for data in ({"orders": {"99": ["wrong", 0, "bad", "bad"]}}, {"orders": {}},
                     {"register": {"12": {"final": ["P1", "00", "Pine", "West"]}}}):
            self.assertEqual(read_command(json.dumps(data), 5), data)
        self.assertEqual(read_command('{"12":["P1",42,"Fir","West"]}', 5),
                         {"orders": {"12": ["P1", 42, "Fir", "West"]}})
