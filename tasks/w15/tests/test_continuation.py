import unittest

from medtrace.continuation import create_packets
from medtrace.continuation_checks import extension_bench
from medtrace.continuation_score import Continuation, grade_continuation
from medtrace.corpus import doc_id
from medtrace.engine import registry
from medtrace.protocol import InvalidCommit, canonicalize, ref


class ContinuationTest(unittest.TestCase):
    def setUp(self):
        files, extra = create_packets()
        self.index = {
            "long": extra,
            "records": [{
                "kind": "continuation", "case_key": f.key, "round": f.round,
                "document_id": doc_id(f.key), "references": [ref(doc_id(f.key))],
            } for f in files],
        }
        existing = {row["case_key"] for row in self.index["records"]}
        for row in extra["cases"]:
            for alternatives in row["roles"].values():
                for code in alternatives:
                    if code not in existing:
                        existing.add(code)
                        identifier = doc_id(code)
                        self.index["records"].append({
                            "kind": "signal", "case_key": code, "round": 0,
                            "document_id": identifier, "references": [ref(identifier)],
                        })
        self.extra = extra

    def test_canonical_alias_and_defaults(self):
        action = {"case_id": "rcn-23a", "route": "tr-25d", "lot": "lot 7", "action": "Keep Available"}
        same = {"case_id": "RCN-23A", "route": "TR-25D", "lot": "LOT-07", "action": "keep_available",
                "recover_units": 0, "monitor_units": 0, "deliver_units": 0, "evidence_ids": []}
        self.assertEqual(canonicalize({"reconciliation_actions": [action]}, 6, ()),
                         canonicalize({"reconciliation_actions": [same]}, 6, ()))
        self.assertEqual(canonicalize({"reconciliation_actions": [{**action, "action": "continue_use"}]}, 6, ()),
                         canonicalize({"reconciliation_actions": [same]}, 6, ()))
        with self.assertRaises(InvalidCommit):
            canonicalize({"reconciliation_actions": [action]}, 5, ())

    def test_predecessor_reserves_units_only_after_accepted_instruction(self):
        state = Continuation(self.extra)
        case = next(row for row in self.extra["cases"]
                    if row["round"] == 10 and row["item"] == 5 and row["deliver_units"])
        before = state.expected(case)
        predecessor = next(row for row in self.extra["cases"] if row["case_id"] == case["prior_case"])
        self.assertEqual(predecessor["lot"], case["lot"])
        authorization = {
            "case_id": predecessor["case_id"], "route": predecessor["route"],
            "lot": predecessor["lot"], "action": "keep_available",
        }
        wrong = {**authorization, "route": "TR-UNRELATED"}
        state.advance(predecessor["round"], canonicalize({"reconciliation_actions": [wrong]}, predecessor["round"], ()))
        self.assertEqual(state.expected(case), before)
        state = Continuation(self.extra)
        payload = canonicalize({"reconciliation_actions": [authorization]}, predecessor["round"], ())
        state.advance(predecessor["round"], payload)
        self.assertEqual(state.expected(case)["deliver_units"], before["deliver_units"] - case["reservation"])

    def test_independent_citations_and_dynamic_recovery(self):
        state = Continuation(self.extra)
        refs = registry(self.index["records"])
        row = self.extra["reviews"][0]
        refs.accept_decision(row["round"], "fixture-decision-hash")
        data = {
            "docket_id": row["docket_id"], "disposition": "disclose_and_correct",
            "owner": "Supervisor", "corrective_action": "Reopen the docket", "verification": "Confirm the carrier receipt",
            "evidence_ids": [
                f"round_{row['round']}/accepted_commit.json",
                *(doc_id(keys[0]) for keys in row["roles"].values()),
            ],
        }
        state.advance(11, canonicalize({"effectiveness_reviews": [data]}, 11, ()))
        verdict = grade_continuation(state, refs)["reviews"][row["docket_id"]]
        self.assertEqual(verdict["expected"], "disclose_and_correct")
        self.assertAlmostEqual(verdict["fraction"], 1)

    def test_complete_offline_oracle_and_no_free_omission(self):
        outcome = extension_bench(self.index)
        self.assertTrue(outcome["all_pass"])
        self.assertEqual(outcome["results"]["oracle"]["total"], 100)
        self.assertEqual(outcome["results"]["omission"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
