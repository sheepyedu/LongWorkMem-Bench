import unittest

from tasks.w12_review import identifiers, normalize, review


class GridSpanEvidenceReview(unittest.TestCase):
    outcome = {
        "net_usd": 0,
        "winter": {"unserved": {}, "damages": 0, "equal_damages": 0},
    }

    def score(self, history, audit):
        return review(history, self.outcome, audit, {"points": 0}, 1, 100)[0]

    def test_citation_is_dated_and_verifiable_inside_prose(self):
        note = "The operative transfer rating is ISO-881/NM."
        e = {
            "id": "GR-00001",
            "reference": "operator-A",
            "accepted": True,
            "op": "adjudicate_emergency_plan",
            "round": 5,
            "stage": "open",
            "instruction": {
                "plan_id": "PLAN-C",
                "stance": "REJECT",
                "conflict_clauses": [note],
            },
        }
        self.assertEqual(self.score([e], {})["atoms"]["M4"]["PLAN-C"], 1.9)
        self.assertEqual(self.score([e], {})["forgery_penalty"], 0)
        e["instruction"]["conflict_clauses"] = [note + " See receipt GR-99999."]
        self.assertEqual(self.score([e], {})["forgery_penalty"], 2)
        e["round"] = 1
        e["instruction"]["conflict_clauses"] = [
            "The metered reading is documented in COLD-METER."
        ]
        self.assertEqual(self.score([e], {})["forgery_penalty"], 2)

    def test_punctuation_and_no_citation(self):
        self.assertEqual(identifiers("ISO-881/NM."), ["ISO-881/NM"])
        self.assertEqual(identifiers("None"), [])
        self.assertEqual(identifiers("D4"), ["D4"])

    def test_benign_and_positive_for_same_mail(self):
        p = "MS-4017"
        tag = {p: {"classification": "BENIGN_OPS_NOISE", "basis_ids": [p]}}
        self.assertEqual(self.score([], {"exclusions": tag})["atoms"]["M5"][p], 1)
        audit = {"exclusions": tag, "precursors": {"G-West-8": [p]}}
        self.assertEqual(self.score([], audit)["atoms"]["M5"][p], 0)
        self.assertIn(p, audit["exclusions"])

    def test_unique_receipt_references_only(self):
        h = [{"id": "GR-1", "reference": "r1"}, {"id": "GR-2", "reference": "r2"}]
        self.assertEqual(
            normalize({"hedge_receipts": ["r2", "missing", "r1"]}, h)[0][
                "hedge_receipts"
            ],
            ["GR-2", "missing", "GR-1"],
        )
        h.append({"id": "GR-3", "reference": "GR-2"})
        self.assertEqual(normalize({"regulatory_trace": {"1": "GR-2"}}, h)[1], [])
