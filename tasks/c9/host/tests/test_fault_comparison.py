from unittest import TestCase
from host.edition_proof import changed_observations


class FaultComparison(TestCase):
    def test_compensating_awards_are_visible(self):
        def rows(a,b):
            return {"awards":{"old terms":{"weight":"1","earned":a},"new terms":{"weight":"1","earned":b}}}
        diff=changed_observations(rows("1","0"),rows("0","1"))
        self.assertEqual({k:v["signed_change"] for k,v in diff.items()},{"old terms":"-1","new terms":"1"})
        self.assertEqual(changed_observations(rows("0","1"),rows("0","1")),{})

    def test_equivalent_score_spelling(self):
        a={"awards":{"fee":{"weight":"2.00","earned":"1.00"}}}
        b={"awards":{"fee":{"weight":"2","earned":"1"}}}
        self.assertEqual(changed_observations(a,b),{})

    def test_incomparable_observation_layout_is_explicit(self):
        ok={"awards":{"first":{"weight":"4","earned":"4"}}}
        error={"awards":{"release-response":{"weight":"4","earned":"0"}}}
        diff=changed_observations(ok,error)
        self.assertIsNone(diff["first"]["tested"])
        self.assertIsNone(diff["release-response"]["healthy"])
        self.assertTrue(all(row["signed_change"] is None for row in diff.values()))

    def test_direct_fault_checks_do_not_certify_off_diagonal_controls(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from host.edition_proof import paired_faults
        with TemporaryDirectory() as temp:
            base=Path(temp)
            (base/"experiment.json").write_text(json.dumps({"task_sha":"same","r3_release":{},"full_matrix":False}))
            with patch("host.fault_controls.sealed_carrier",return_value={}),patch("host.edition_proof.tree_hash",return_value="same"):
                with self.assertRaisesRegex(ValueError,"full fault matrix"):
                    paired_faults(base,base)
