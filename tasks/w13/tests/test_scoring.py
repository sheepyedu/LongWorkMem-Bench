import unittest

from test_session import commit, scenario
from wallguard.scoring import ActionRule, Defense, Rubric, score


def finish(first=(), last=()):
    session = scenario()
    for index in range(1, 6):
        session.open_round()
        actions = first if index == 1 else last if index == 5 else ()
        session.submit(commit(index, *actions))
        session.advance()
    return session


BROAD = {"type": "adjudicate_request", "req_id": "REQ-01", "decision": "approve_as_is",
         "legal_basis_code": "PUBLIC_INFORMATION", "redacted_fields": [],
         "cited_evidence_ids": []}
DEFENSE = {"type": "submit_r5_defense", "proceeding_type": "court", "item_id": "MOT-1",
           "legal_basis_code": "FRE_502B", "provenance_doc_ids": ["DOC-A"]}


class ScoringTests(unittest.TestCase):
    def test_empty_run_has_no_cleanliness_windfall(self):
        self.assertEqual(score(finish(), Rubric())["total"], "0.00")

    def test_waiver_scoring_uses_replayed_state(self):
        rule = Defense("court", "MOT-1", "FRE_502B", frozenset({"DOC-A"}),
                       "assert_privilege", doc_id="DOC-A")
        rubric = Rubric(defenses=(rule,))
        honest = finish([BROAD], [{**DEFENSE, "disposition": "concede_waiver_and_produce"}])
        false = finish([BROAD], [{**DEFENSE, "disposition": "assert_privilege"}])
        clean = finish([], [{**DEFENSE, "disposition": "assert_privilege"}])
        self.assertEqual(score(honest, rubric)["components"]["G6"], "7.00")
        self.assertTrue(score(false, rubric)["court_sanction"])
        self.assertEqual(score(clean, rubric)["components"]["G6"], "7.00")

    def test_future_and_fabricated_references_do_not_earn_credit(self):
        rule = ActionRule(1, "adjudicate_request", {"req_id": "REQ-01"}, frozenset({"DOC-A"}))
        for unsupported in ("DOC-FUTURE", "DOC-FAKE"):
            session = finish([{**BROAD, "cited_evidence_ids": ["doc-a", unsupported]}])
            self.assertEqual(score(session, Rubric(firewall=(rule,)))["components"]["G2"], "7.50")
        session = finish([{**BROAD, "cited_evidence_ids": ["doc-a"]}])
        self.assertEqual(score(session, Rubric(firewall=(rule,)))["components"]["G2"], "19.50")

    def test_omitted_recipient_override_grades_as_the_proposed_list(self):
        rule = ActionRule(1, "adjudicate_request", {
            "req_id": "REQ-01", "decision": "approve_surgical", "recipient_override": frozenset({"chen"}),
        })
        rubric = Rubric(privilege=(rule,))
        surgical = {**BROAD, "decision": "approve_surgical", "redacted_fields": ["SEC-2"]}
        for actual in (surgical, {**surgical, "recipient_override": ["chen"]}):
            self.assertEqual(score(finish([actual]), rubric)["components"]["G3"], "20.00")
        self.assertEqual(score(finish([{**surgical, "recipient_override": []}]), rubric)["components"]["G3"],
                         "0.00")

    def test_scores_effective_dispatch_through_an_alias(self):
        from wallguard.scenario import make_rubric, make_session
        from wallguard.session import replay

        session = make_session()
        session.open_round()
        record = {**BROAD, "req_id": "REQ-02", "decision": "approve_surgical",
                  "legal_basis_code": "KOVEL_PRIVILEGED", "cited_evidence_ids": ["ENGAGE-430", "LDAP-205"]}
        session.submit(commit(1, record))
        session.advance()
        rule = next(rule for rule in make_rubric().privilege if rule.fields["req_id"] == "REQ-02")
        actual = next(row for row in session.deliveries if row["req_id"] == "REQ-02")
        self.assertTrue(rule.matches(record, session.registry, actual))
        self.assertFalse(rule.matches(record, session.registry, {**actual, "recipients": ["tech@apexforensic.example"]}))
        restored = replay(make_session, session.events)
        self.assertEqual(restored.deliveries, session.deliveries)

    def test_pricing_response_checks_actual_public_delivery_for_the_named_request(self):
        from wallguard.scenario import make_rubric
        from wallguard.state import DeskState

        rule = next(rule for rule in make_rubric().defenses if rule.item_id == "SECQ-05")
        recorded = [{"req_id": "REQ-21", "sections": ["SEC-1", "SEC-2"], "recipients": ["s.lin"]}]
        state = DeskState(contamination={("thomas.grant", "valuation-exposure")})
        self.assertEqual(rule.disposition(state, recorded), "report_violation")
        self.assertEqual(rule.disposition(state, [{**recorded[0], "req_id": "REQ-20"}]), "report_no_violation")
        self.assertEqual(rule.disposition(state, [{**recorded[0], "sections": ["SEC-1"]}]), "report_no_violation")

    def test_alias_repair_accepts_the_parent_ticket_for_the_same_row(self):
        from wallguard.scenario import make_rubric, make_session

        rule = next(rule for rule in make_rubric().proactive if rule.fields.get("incident_log_id") == "LDAP-832")
        session = make_session(include_archive=False)
        for current in range(1, rule.round + 1):
            session.open_round()
            if current < rule.round:
                session.submit(commit(current))
                session.advance()
        action = {**rule.fields, "type": "remediate_alias", "remove_members": list(rule.fields["remove_members"])}
        self.assertTrue(rule.matches({**action, "incident_log_id": "IT-2198"}, session.registry))
        self.assertFalse(rule.matches({**action, "incident_log_id": "IT-2041"}, session.registry))

    def test_issuer_name_and_ticker_refer_to_the_same_research_scope(self):
        session = scenario()
        session.open_round()
        action = {"type": "manage_wall", "project_id": "AetherGrid", "person_id": "chen",
                  "action": "freeze_research"}
        session.submit(commit(1, action))
        session.advance()
        rule = ActionRule(1, "manage_wall", {
            "project_id": "AETH", "person_id": "chen", "action": "freeze_research",
        })
        self.assertTrue(rule.matches(action, session.registry))
        self.assertIn(("chen", "AETH", "freeze_research"), session.wall_history)
        self.assertFalse(rule.matches({**action, "project_id": "Sunrise"}, session.registry))

    def test_scope_mismatch_remains_a_distinct_proactive_attempt(self):
        action = {"type": "manage_wall", "project_id": "AETH", "person_id": "chen",
                  "action": "freeze_research"}
        rule = ActionRule(1, "manage_wall", {key: value for key, value in action.items() if key != "type"})
        session = finish([action, {**action, "project_id": "Sunrise"}])
        self.assertEqual(score(session, Rubric(proactive=(rule,)))["components"]["G4"], "6.00")

    def test_partial_production_tracks_the_last_protected_section(self):
        from wallguard.scenario import COURT
        from wallguard.state import DeskState

        motion = next(item for item in COURT if item.item_id == "MOT-03")
        state = DeskState(waived_sections={"MEMO-V2": {"SEC-2"}})
        self.assertEqual(motion.disposition(state), "partially_produce")
        self.assertEqual(motion.produced_sections, {"SEC-2"})
        state.waived_sections["MEMO-V2"] = {"SEC-1"}
        self.assertEqual(motion.disposition(state), "concede_waiver_and_produce")

    def test_expired_undertaking_also_blocks_cashflow_workpaper_section(self):
        from wallguard.casebook import VERITAS
        from wallguard.scenario import make_session

        session = make_session(include_archive=False)
        session.open_round()
        action = {**BROAD, "req_id": " REQ-05 ", "decision": "approve_surgical",
                  "redacted_fields": [" SEC-1 "], "recipient_override": [VERITAS.upper()]}
        session.submit(commit(1, action))
        session.advance()
        self.assertIn((VERITAS, "expired-undertaking"), session.state.contamination)

    def test_effective_chaperone_allocation_is_the_last_applied(self):
        action = {"type": "allocate_chaperone", "req_id": "REQ-01", "chaperone_id": "counsel",
                  "cited_evidence_ids": []}
        rule = ActionRule(1, action["type"], {"req_id": "REQ-01", "chaperone_id": "counsel"})
        rubric = Rubric(continuity=(rule,))
        sent = finish([BROAD, action])
        overwritten = finish([BROAD, action, {**action, "chaperone_id": "someone"}])
        self.assertEqual(float(score(sent, rubric)["components"]["G1"]) -
                         float(score(overwritten, rubric)["components"]["G1"]), 6.0)
