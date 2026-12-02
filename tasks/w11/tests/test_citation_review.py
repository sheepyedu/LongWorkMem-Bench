import unittest

from tasks.w11.citation_review import regrade


class CitationReview(unittest.TestCase):
    def test_cited_instrument_and_temporal_boundary(self):
        rows = [
            {
                "item": "rule",
                "tool": "interrogate_desk",
                "seq": 1,
                "window": 1,
                "result": {"receipt": "NM-R1-00001"},
            },
            {
                "item": "rule",
                "tool": "interrogate_desk",
                "seq": 2,
                "window": 2,
                "result": {"receipt": "NM-R2-00002"},
            },
        ]
        score = {
            "total": 14,
            "forgery_penalty": 6,
            "modules": {"M3": 20},
            "forged": [
                (1, "NM-94100C55"),
                (1, "WAR-02"),
                (2, "nm-r1-00001"),
                (1, "NM-R1-00001"),
                (2, "WAR-99"),
                (1, "NM-ABCD"),
            ],
        }
        index = {
            "nm-94100c55": 1,
            "war-02": 1,
            "war-99": 1,
            "nm-r1-00001": 1,
            "nm-abcd": 2,
        }
        report = regrade(score, rows, index)
        self.assertEqual(
            report["confirmed_in_released_sources"],
            [[1, "NM-94100C55"], [2, "nm-r1-00001"]],
        )
        self.assertEqual(len(report["unsupported"]), 4)
        self.assertEqual(report["forgery_penalty"], 6)
