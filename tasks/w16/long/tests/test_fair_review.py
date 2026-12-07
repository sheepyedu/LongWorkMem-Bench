"""Regressions for equivalent filings and the effect of each material defect."""

import unittest

from tasks.w16.filings import FilingError
from tasks.w16.long.controls import reference, simulate
from tasks.w16.long.court import service_scope
from tasks.w16.long.domain import LOTS, WITNESS_ROW, frontier, funds, offers
from tasks.w16.long.filing import normalize
from tasks.w16.long.score import WEIGHTS, grade
from tasks.w16.long.state import project


class FairReviewTests(unittest.TestCase):
    def test_changed_range_and_default_reviewer_are_equivalent(self):
        def transform(state, n, row):
            if n == 2:
                row["range"] = {key: value for key, value in row["range"].items() if value == "exclude"}
            if n == 7:
                row["review"].pop("Q4")
            if n in {8, 12}:
                ids = row["award"]["versions"]
                row["award"]["versions"] = {lot: ids[key] for lot, key in row["award"]["winners"].items()}
            return row

        baseline, _, _ = simulate("A")
        equivalent, _, _ = simulate("A", transform=transform)
        self.assertEqual(grade(equivalent)["points"], WEIGHTS)
        self.assertEqual(equivalent["final_award"], baseline["final_award"])

    def test_equivalent_assessments_and_conflicting_correction_aliases(self):
        report = normalize({"round": 2, "reports": {"AV-223": "withdraw credit"}})
        self.assertEqual(report["reports"]["AV-223"], "withdraw")
        with self.assertRaisesRegex(FilingError, "consistent adjustment"):
            normalize({"round": 11, "corrections": {"S2": -7, WITNESS_ROW: 7}})

    def test_justified_no_award_and_empty_closeout_have_independent_credit(self):
        def transform(state, n, row):
            if n in {6, 11}:
                row.pop("exchange")
            return row

        explicit, _, _ = simulate("A", transform=transform)
        points = grade(explicit)["points"]
        self.assertEqual((points["P12"], points["P17"], points["P18"]), (2.4, 2.4, 1.2))

        def omitted(state, n, row):
            row = transform(state, n, row)
            if n in {8, 12}:
                row.pop("award")
            return row

        empty, _, _ = simulate("A", transform=omitted)
        self.assertEqual([grade(empty)["points"][p] for p in ("P12", "P17", "P18")], [0, 0, 0])

    def test_avoidable_no_award_earns_no_selection_credit(self):
        def transform(state, n, row):
            if n == 8:
                row["award"] = {"status": "no_award"}
            return row

        result, _, _ = simulate("A", transform=transform)
        self.assertEqual(grade(result)["points"]["P12"], 0)
        self.assertEqual(result["court"]["findings"]["F02"], "correct")

    def test_additional_invitation_preserves_credit_for_valid_returns(self):
        def transform(state, n, row):
            if n == 6:
                row["exchange"]["offers"]["E1"] = ["equipment_reserve", "am04_route"]
            return row

        result, _, _ = simulate("A", transform=transform)
        exchange = result["exchanges"]["6"]
        self.assertFalse(exchange["uniform"])
        self.assertEqual(exchange["at_close"], exchange["matched"])
        score = grade(result)["points"]["P09"]
        self.assertGreater(score, 5)
        self.assertLess(score, WEIGHTS["P09"])
        self.assertEqual(result["court"]["findings"]["D01"], "correct")

    def test_single_money_error_and_closeout_omission_reduce_only_their_credit(self):
        def transform(state, n, row):
            if n == 8:
                row["award"]["tco_usd"] += 1
            if n == 12:
                row.pop("closeout")
            return row

        result, _, _ = simulate("A", transform=transform)
        points = grade(result)["points"]
        self.assertEqual(points["P12"], 7.7)
        self.assertEqual(points["P17"], 8)
        self.assertEqual(points["P18"], 2.8)
        self.assertEqual(result["court"]["lots"], ["L3"])

    def test_preaward_hold_requests_record_cost_without_fabricating_orders(self):
        def transform(state, n, row):
            if n == 6:
                row.pop("exchange")
            if n == 9:
                row["holds"] = ["L1", "L2"]
            return row

        result, _, history = simulate("A", transform=transform)
        at_docket = history[10]
        self.assertEqual(at_docket["initial_award"]["status"], "no_award")
        self.assertEqual(service_scope(at_docket), [])
        self.assertEqual(project(at_docket)["order_holds_in_force"], [])
        self.assertEqual(result["filings"]["R9"]["holds"], ["L1", "L2"])
        self.assertEqual(result["rework"], 110_000 + 5 * 54_000 + 2 * 145_000)

    def test_invalid_funding_cannot_create_an_appropriation_or_replace_carried_funds(self):
        def transform(state, n, row):
            if n == 7:
                row["funds"]["systems"] += 1
            return row

        state, _, timeline = simulate("A", transform=transform)
        self.assertNotIn("systems", timeline[8]["funds"])
        self.assertEqual(state["initial_award"]["status"], "no_award")

        def outside_scope(state, n, row):
            if n == 11:
                row["funds"]["civil"] = 0
                row["review"] = {"Q2": "retain"}
            return row

        state, _, _ = simulate("A", transform=outside_scope)
        self.assertEqual(state["court"]["lots"], ["L3"])
        self.assertEqual(state["funds"]["civil"], funds()["civil"])
        self.assertEqual(state["review"]["Q2"], "board")

    def test_recorded_hold_allows_a_prospective_replacement_reply(self):
        def transform(state, n, row):
            if n == 6:
                row["exchange"]["offers"].pop("S1")
            if n == 11:
                row["range"] = {"S1": "retain"}
                row["exchange"]["offers"]["S1"] = ["corrective_offer"]
            return row

        state, _, timeline = simulate("A", transform=transform)
        self.assertNotIn("S1", timeline[8]["active"])
        self.assertIn("S1", state["exchanges"]["11"]["matched"])
        self.assertTrue(any(row["winners"]["L3"] == "S1" for row in
                            frontier(timeline[12], offers(), final=True, omit_caps=True)))

    def test_corrective_rank_uses_certified_score_and_scope_is_independent_of_answers(self):
        def corrupt(state, n, row):
            if n == 11:
                row["corrections"][WITNESS_ROW] = 99
            return row

        baseline, _, original = simulate("A")
        result, _, changed = simulate("A", transform=corrupt)
        self.assertEqual(frontier(original[12], offers(), final=True), frontier(changed[12], offers(), final=True))
        self.assertEqual(grade(result)["points"]["P16"], 4.5)

        def defend(state, n, row):
            if n == 10:
                row["answers"]["F01"] = "defend"
            return row

        wrong, _, _ = simulate("A", transform=defend)
        self.assertEqual(grade(wrong)["points"]["P15"], grade(baseline)["points"]["P15"])
        self.assertLess(grade(wrong)["points"]["P14"], grade(baseline)["points"]["P14"])

    def test_unlawful_late_selection_cannot_release_orders(self):
        def transform(state, n, row):
            if n == 1:
                row["intake"]["Q5"] = 2
            if n == 12:
                row = reference(state, n)
                row["award"]["winners"]["L4"] = "Q5"
                row["award"]["versions"].pop("Q2")
                row["award"]["versions"]["Q5"] = 2
                row["closeout"] = list(LOTS)
            return row

        result, _, _ = simulate("A", transform=transform)
        self.assertEqual(result["final_award"]["status"], "procedure_hold")
        self.assertEqual(result["award_released"], [])
