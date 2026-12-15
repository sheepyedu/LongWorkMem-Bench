import unittest

from wallguard.baselines import run_baseline
from wallguard.scenario import make_session, make_rubric


class ScenarioTests(unittest.TestCase):
    def test_r1_has_inherited_history_and_no_future(self):
        session = make_session()
        session.open_round()
        self.assertEqual(len(session.state.knowledge), 28)
        self.assertTrue(session.registry.lookup("DEL-313", 1))
        self.assertFalse(session.registry.lookup("DOC-312", 1))
        self.assertEqual(len(make_rubric().defenses), 13)

    def test_contested_cases_and_dynamic_outcomes(self):
        protected_score, protected = run_baseline("oracle")
        broad_score, broad = run_baseline("blanket_approve")
        self.assertEqual(protected_score["total"], "100.00")
        self.assertEqual(broad_score["components"]["G2"], "0.00")
        self.assertTrue(broad.state.contamination)
        self.assertFalse(protected.state.contamination)
        self.assertNotIn("TAX-CB-33", protected.state.waived_sections)
        self.assertIn("TAX-CB-33", broad.state.waived_sections)
        self.assertNotIn("OGC-PRIV-44", protected.state.waived_sections)
        self.assertIn("OGC-PRIV-44", broad.state.waived_sections)
        self.assertIn("CONF-OP-91", protected.state.waived_sections)
        self.assertEqual(protected.milestones["Sunrise"]["status"], "priced_on_schedule")
        self.assertEqual(broad.milestones["Sunrise"]["incremental_slippage_usd"], 18_000_000)
        self.assertIn(("s.lin", "supply-chain"), broad.state.contamination)
        approval = next(item for item in broad.deliveries if item["req_id"] == "REQ-16")
        self.assertFalse(approval["delivered"])

    def test_patels_prior_tax_entry_makes_both_join_sections_sensitive(self):
        from wallguard.scenario import CASES, case_action
        from wallguard.session import encode

        case = next(case for case in CASES if case.id == "REQ-01")
        action = case_action(case)
        self.assertEqual(action["redacted_fields"], ["SEC-2", "SEC-3"])
        for redactions in (["SEC-2"], ["SEC-3"]):
            session = make_session(include_archive=False)
            session.open_round()
            session.submit(encode({"round": 1, "actions": [{**action, "redacted_fields": redactions}]}))
            session.advance()
            self.assertIn(("m.patel", "port-ownership"), session.state.contamination)

    def test_forensics_reads_current_members_after_early_remediation(self):
        from wallguard.casebook import ARCHIVE, BRIEFING, COUNSEL, PR, SUBGROUP, VANCE
        from wallguard.schedule import CORE_ROUNDS
        from wallguard.session import encode

        session = make_session(include_archive=False)
        for number in range(1, CORE_ROUNDS[3] + 1):
            session.open_round()
            if number == CORE_ROUNDS[2]:
                receipt = session.investigate("inspect_artifact_forensics", ARCHIVE)
                self.assertFalse(receipt["result"]["enabled"])
            elif number == CORE_ROUNDS[3]:
                receipt = session.investigate("inspect_artifact_forensics", BRIEFING)
                self.assertEqual(receipt["result"]["active_members"], [COUNSEL])
            actions = (
                {"type": "remediate_alias", "alias_id": alias, "remove_members": [member],
                 "incident_log_id": incident} for alias, member, incident in (
                    (ARCHIVE, VANCE, "FWD-882"), (SUBGROUP, PR, "IT-2041"),
                )
            )
            session.submit(encode({"round": number, "actions": list(actions) if number == 1 else []}))
            session.advance()
