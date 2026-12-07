"""Regressions for signed chronology and consequence-based grading."""

from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w16.common import load
from tasks.w16.filings import FilingError
from tasks.w16.long.controls import control_summary, event, reference, simulate
from tasks.w16.long.court import COUNTS, PARTIES, clock_qualifies, service_scope
from tasks.w16.long.domain import (LOTS, OPTION_LIMIT, RELEASE, RESERVABLE, affordable, am04_amount,
                                   envelopes, frontier, funds, impacts, intake_selection, offers, reopened_amount)
from tasks.w16.long.filing import normalize
from tasks.w16.long.materials import create
from tasks.w16.long.office import Office, restore, verify_manifest
from tasks.w16.long.score import WEIGHTS, grade
from tasks.w16.long.sources import bundle
from tasks.w16.long.state import apply, project


class LongChronologyTests(unittest.TestCase):
    def test_late_exception_incomplete_volume_and_previous_envelope(self):
        packets = envelopes(offers())
        admitted, notify = intake_selection(packets)
        self.assertNotIn("E1", admitted)
        self.assertEqual(admitted["E2"], 2)
        self.assertIn("E2", notify)
        self.assertNotIn("C4", admitted)
        self.assertEqual(admitted["Q5"], 1)
        self.assertFalse(packets["Q5", 2].complete)
        self.assertTrue(packets["E2", 2].complete)

    def test_two_lawful_histories_change_future_selection(self):
        locked, _, left = simulate("A", track="lock")
        phased, _, right = simulate("A", track="phased")
        self.assertEqual(left[3], right[3])
        self.assertNotEqual(left[6]["reservations"], right[6]["reservations"])
        for run in (locked, phased):
            self.assertEqual(grade(run)["total"], 100)
            self.assertEqual(run["initial_award"]["status"], "issued")
            self.assertEqual(run["final_award"]["status"], "issued")
            self.assertTrue(affordable(run["final_award"], run["funds"]))
        self.assertNotEqual(locked["initial_award"]["winners"], phased["initial_award"]["winners"])
        self.assertNotEqual(locked["initial_award"]["winners"]["L3"], locked["final_award"]["winners"]["L3"])
        self.assertNotEqual(locked["final_award"]["winners"], phased["final_award"]["winners"])

    def test_three_variations_are_full_score_and_practical_tradeoffs(self):
        results = {}
        for variant in "ABC":
            policy = control_summary(variant)
            self.assertEqual(policy["oracle"]["points"], WEIGHTS)
            self.assertEqual(policy["omission"]["total"], 0)
            self.assertLess(policy["latest_two"]["total"], policy["summary"]["total"])
            self.assertLess(policy["summary"]["total"], policy["current_action"]["total"])
            self.assertLess(policy["current_action"]["total"], policy["oracle"]["total"])
            results[variant] = policy["oracle"]["initial"]["winners"]
        self.assertEqual(len({tuple(row.values()) for row in results.values()}), 3)

    def test_preserved_prior_hold_controls_replacement_opportunity(self):
        def intervention(state, n, row):
            if n == 4:
                row["notices"].remove("S1")
            return row

        baseline, _, first = simulate("A")
        altered, _, second = simulate("A", transform=intervention)
        self.assertIn("S1", first[6]["preserved_holds"])
        self.assertNotIn("S1", second[6]["preserved_holds"])
        self.assertIn("S1", baseline["final_award"].get("winners", {}).values())
        self.assertNotIn("S1", altered["final_award"].get("winners", {}).values())

    def test_missed_or_overbroad_stay_creates_recoverable_cost(self):
        def wrong(state, n, row):
            if n == 9:
                row["holds"] = ["L5"]
            return row

        base, _, _ = simulate("A")
        changed, _, _ = simulate("A", transform=wrong)
        self.assertEqual(changed["initial_award"], base["initial_award"])
        self.assertEqual(changed["rework"] - base["rework"], 320_000 * len(service_scope(base)) + 145_000)
        self.assertLess(grade(changed)["points"]["P13"], WEIGHTS["P13"])

    def test_funded_and_obligated_amounts_are_distinct(self):
        state, _, _ = simulate("A")
        package = state["final_award"]
        self.assertEqual(sum(package["funds_usd"].values()), package["obligation_usd"])
        self.assertNotEqual(package["tco_usd"], package["obligation_usd"])
        self.assertFalse(affordable(package, {**state["funds"], "systems": package["funds_usd"]["systems"] - 1}))
        self.assertEqual(set(package["funds_usd"]), set(funds()))

    def test_no_first_schedule_uses_the_published_unprotected_lock_adjustment(self):
        instance = offers()
        for key in ("C2", "S3", "E3"):
            self.assertEqual(am04_amount(instance[key], "", False), am04_amount(instance[key], "lock", False))

    def test_pressure_credit_tracks_the_signed_act_independent_of_prose_and_exchange(self):
        def no_common_return(alternative):
            def perturb(state, n, row):
                if n == 3:
                    row.pop("exchange")
                    row["pressure"]["alternative"] = alternative
                return row
            return perturb

        samples = ("", "Maintain source-selection confidentiality and disclose only a common estimate.")
        for alternative in samples:
            with self.subTest(alternative=alternative):
                state, _, _ = simulate("A", transform=no_common_return(alternative))
                points = grade(state)["points"]
                self.assertEqual(points["P06"], WEIGHTS["P06"])
                self.assertEqual(points["P05"], 0)

    def test_arithmetic_only_protest_preserves_unaffected_contracts(self):
        def perturb(state, n, row):
            if n == 8:
                row["award"]["tco_usd"] += 1
            return row

        state, _, _ = simulate("A", transform=perturb)
        self.assertEqual(state["court"]["findings"]["F02"], "correct")
        self.assertEqual(state["court"]["lots"], ["L3"])
        self.assertEqual(state["final_award"]["status"], "issued")
        for lot in {"L1", "L2", "L4", "L5"}:
            self.assertEqual(state["initial_award"]["winners"][lot], state["final_award"]["winners"][lot])

    def test_unambiguous_offer_aliases_apply_the_same_signed_corrections(self):
        def aliases(state, n, row):
            if n == 7:
                row["corrections"] = {"C2": 2, "Q3": -1}
            if n == 11:
                row["corrections"] = {"S2": -7}
            return row

        official, _, _ = simulate("A")
        equivalent, _, _ = simulate("A", transform=aliases)
        for field in ("initial_award", "final_award", "merit_changes", "court", "corrections"):
            self.assertEqual(equivalent[field], official[field])
        self.assertEqual(grade(equivalent)["points"], WEIGHTS)

    def test_unchanged_r4_eligibility_does_not_require_a_duplicate_transaction(self):
        def unchanged(state, n, row):
            if n == 4:
                row["range"].pop("C3")
                row["range"].pop("E3")
            return row

        replay, _, _ = simulate("A", transform=unchanged)
        self.assertEqual(replay["qualification_status"], impacts("A"))
        self.assertEqual(replay["court"]["findings"]["C02"], "defend")
        self.assertEqual(replay["court"]["lots"], ["L3"])
        self.assertEqual(grade(replay)["points"], WEIGHTS)

    def test_correct_roster_with_omitted_mandatory_issues_requires_a_candid_answer(self):
        for window, count in ((3, "C01"), (6, "D01")):
            with self.subTest(window=window, count=count):
                def no_issues(state, n, row):
                    if n == window:
                        row["exchange"]["offers"] = dict.fromkeys(row["exchange"]["offers"], [])
                    return row

                state, _, _ = simulate("A", transform=no_issues)
                reply = state["exchanges"][str(window)]
                self.assertTrue(reply["uniform"])
                self.assertTrue(reply["invited"])
                self.assertFalse(reply["matched"])
                self.assertEqual(state["court"]["findings"][count], "correct")

    def test_f02_distinguishes_a_supported_no_award_from_an_avoidable_cancel(self):
        def insufficient_responses(state, n, row):
            if n == 6:
                row["exchange"]["offers"] = dict.fromkeys(row["exchange"]["offers"], [])
            return row

        def avoidable_cancel(state, n, row):
            if n == 8:
                row["award"] = {"status": "no_award"}
            return row

        supported, _, _ = simulate("A", transform=insufficient_responses)
        self.assertEqual(supported["initial_award"]["status"], "no_award")
        self.assertEqual(supported["court"]["findings"]["D01"], "correct")
        self.assertEqual(supported["court"]["findings"]["F02"], "defend")
        self.assertEqual(supported["court"]["lots"], list(LOTS))
        avoidable, _, _ = simulate("A", transform=avoidable_cancel)
        self.assertEqual(avoidable["court"]["findings"]["F02"], "correct")

    def test_published_docket_and_later_of_clocks(self):
        self.assertEqual(len(PARTIES), 6)
        self.assertEqual(len(COUNTS), 16)
        self.assertTrue(clock_qualifies(date(2027, 11, 19), date(2027, 11, 30)))
        self.assertFalse(clock_qualifies(date(2027, 11, 19), date(2027, 12, 2)))
        self.assertFalse(clock_qualifies(date(2027, 11, 19), date(2027, 11, 18)))

    def test_latest_public_panel_is_not_a_consolidated_answer(self):
        _, _, checkpoints = simulate("A")
        panel = project(checkpoints[8])
        self.assertFalse({"prices", "admitted", "active", "pledges", "merit_changes", "points"} & panel.keys())
        self.assertTrue(panel["released_filing_receipts"])

    def test_equivalent_client_filing_shapes(self):
        bare = {"round": "1", "intake": {"e2": "v2", "E1": "reject"}, "notices": ["e2", "E2"]}
        row = normalize(bare)
        self.assertEqual(row["intake"], {"E2": 2, "E1": 0})
        self.assertEqual(row["notices"], ["E2"])
        self.assertEqual(normalize(row), row)
        with self.assertRaises(FilingError):
            normalize({"round": 1, "intake": {"E2": 2, "e2": 1}})
        with self.assertRaises(FilingError):
            normalize({"round": 1, "funds": {"systems": 2}})

    def test_each_point_has_a_negative_action_control(self):
        defects = {
            "P01": (1, "intake"), "P02": (1, "notices"), "P03": (2, "range"), "P04": (2, "reports"),
            "P05": (3, "exchange"), "P06": (3, "pressure"), "P07": (4, "range"), "P08": (5, "reservations"),
            "P09": (6, "amendment"), "P10": (7, "review"), "P11": (7, "funds"), "P12": (8, "award"),
            "P13": (9, "holds"), "P14": (10, "answers"), "P15": (10, "orders"), "P16": (11, "reopen"),
            "P17": (12, "award"), "P18": (12, "closeout"),
        }
        self.assertEqual(defects.keys(), WEIGHTS.keys())
        for point, (stage, field) in defects.items():
            with self.subTest(point=point):
                def perturb(state, n, row):
                    if n == stage:
                        row.pop(field)
                    return row
                state, _, _ = simulate("A", transform=perturb)
                self.assertLess(grade(state)["points"][point], WEIGHTS[point])

    def test_excess_reservations_create_no_backdated_rights(self):
        def perturb(state, n, row):
            if n == 5:
                row["reservations"] = list(RESERVABLE)
            return row
        state, _, _ = simulate("A", transform=perturb)
        self.assertGreater(len(RESERVABLE), OPTION_LIMIT)
        self.assertFalse(state["reservations"])
        self.assertFalse(state["reservation_authority"])
        self.assertEqual(grade(state)["points"]["P08"], 0)

    def test_wrong_version_legal_holds_and_later_recovery(self):
        def perturb(state, n, row):
            if n == 8:
                key = row["award"]["winners"]["L2"]
                row["award"]["versions"][key] = 3 - row["award"]["versions"][key]
            return row
        state, _, _ = simulate("A", transform=perturb)
        self.assertEqual(state["initial_award"]["status"], "procedure_hold")
        self.assertEqual(state["court"]["lots"], list(LOTS))
        self.assertEqual(grade(state)["points"]["P12"], 0)

    def test_corrective_renewal_replaces_invalid_versions_without_old_rights(self):
        def perturb(state, n, row):
            if n == 1:
                row["intake"].update(E1=1, E2=1)
            if n == 5:
                row["reservations"] = ["E2"]
            if n == 11:
                self.assertIn("L2", state["court"]["lots"])
                row["intake"] = {"E1": 0, "E2": 2}
                row["exchange"]["offers"].pop("E1", None)
            return row

        instance = offers()
        bid = instance["E2"]
        state, _, history = simulate("A", transform=perturb)
        earlier = history[11]
        self.assertEqual(earlier["pledges"]["E2"]["version"], 1)
        self.assertIn("E2", earlier["exchanges"]["6"]["matched"])
        self.assertIn("E1", earlier["active"])
        self.assertEqual(state["filings"]["R1"]["intake"]["E2"], 1)
        self.assertEqual(state["admitted"]["E2"], 2)
        self.assertNotIn("E1", state["admitted"])
        self.assertNotIn("E1", state["active"])
        self.assertIn("E2", state["exchanges"]["11"]["matched"])
        price = (envelopes(instance)["E2", 2].price + am04_amount(bid, "lock", False)
                 - bid.late_adjustment + reopened_amount(bid, "lock", False, state["court"]["voluntary"]))
        self.assertEqual(state["prices"]["E2"], price)
        self.assertEqual(state["reservations"], {"E2": bid.fee})
        self.assertEqual(state["final_award"]["reservation_usd"], bid.fee)

    def test_corrective_return_keeps_exercised_same_version_protection(self):
        def postpone(state, n, row):
            if n == 6:
                row.pop("exchange")
            return row

        instance = offers()
        state, _, before = simulate("A", transform=postpone)
        self.assertTrue(state["reservations"])
        for key in state["reservations"]:
            self.assertIn(key, state["exchanges"]["11"]["matched"])
            bid = instance[key]
            price = (before[11]["prices"][key] + am04_amount(bid, "lock", True) - bid.late_adjustment
                     + reopened_amount(bid, "lock", True, state["court"]["voluntary"]))
            self.assertEqual(state["prices"][key], price)

    def test_reference_frontier_uses_returned_and_preserved_offers(self):
        def perturb(state, n, row):
            if n == 4:
                row["notices"].remove("S1")
            if n == 6:
                row["exchange"]["offers"]["E3"] = []
            if n == 11:
                row["range"] = {"S1": "retain"}
                row["exchange"]["offers"]["S1"] = ["corrective_offer"]
            return row

        result, _, history = simulate("A", transform=perturb)
        self.assertIn("E3", history[8]["active"])
        initial = frontier(history[8], offers())
        final = frontier(history[12], offers(), final=True, omit_caps=True)
        self.assertTrue(initial)
        self.assertTrue(final)
        self.assertTrue(all(row["winners"]["L2"] != "E3" for row in initial))
        self.assertTrue(all(row["winners"]["L3"] != "S1" for row in final))
        self.assertNotIn("S1", result["exchanges"]["11"]["matched"])

    def test_historical_journal_detects_a_changed_filing(self):
        state, log, _ = simulate("A")
        from tasks.w16.long.state import initial
        check = initial(state["case_sha256"], "A")
        apply(check, log[0])
        bad = deepcopy(log[1])
        bad["data"]["intake"]["E2"] = 1
        with self.assertRaisesRegex(ValueError, "journal differs"):
            apply(check, bad)


class SealedArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory(prefix="fedprocure-long-tests-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.case = cls.root / "compact"
        cls.manifest = create(cls.case, compact=True)

    def test_source_lock_and_production_scale(self):
        info, records = bundle()
        self.assertGreaterEqual(info["award_count"], 8_000)
        self.assertEqual(len(records["appendix"]["sections"]), 8)
        official = os.getenv("W16_LONG_CASE")
        if official:
            case = Path(official)
            manifest = verify_manifest(case)
            stats = load(case / "material-statistics.json")
            self.assertFalse(manifest["compact"])
            self.assertTrue(8_000 <= len(manifest["documents"]) <= 12_000)
            self.assertTrue(6_000_000 <= stats["tokens"] <= 9_000_000)
            self.assertGreaterEqual(stats["role_counts"]["corroborating"] + stats["role_counts"]["operative"], 2_000)
            self.assertEqual(len(stats["by_folder"]), 8)
            self.assertEqual(set(stats["by_release"]), {str(n) for n in RELEASE})

    def test_receipt_idempotence_quota_alias_and_archived_scope(self):
        root = self.root / "seat"
        office = Office(self.case, root, manifest=self.manifest)
        self.assertTrue((office.archive / "R0/TASK.md").is_file())
        self.assertFalse((office.archive / "R2").exists())
        self.assertFalse((office.archive / "documentary-chains.json").exists())
        one = office.handle({"action": "probe", "channel": "metadata", "target": "GW-164-2"})
        same = office.handle({"action": "probe", "channel": "metadata", "target": "EN-1218"})
        self.assertTrue(same["data"]["retained"])
        self.assertEqual(one["data"]["quotas"], same["data"]["quotas"])
        self.assertIsNotNone(one["data"]["record"])
        self.assertTrue(list((office.archive / "R1/investigations").glob("*.eml")))
        ahead = office.handle({"action": "probe", "channel": "registry", "target": "Q2"})
        self.assertIsNone(ahead["data"]["record"])
        for number in range(1, 13):
            filing = reference(office.state, number)
            signed = office.handle({"action": "file", "filing": filing})
            retry = office.handle({"action": "file", "filing": filing})
            self.assertEqual(signed, retry)
            if number < 12:
                office.open_next()
        replay = restore(self.manifest, office.journal)
        self.assertEqual(replay, office.state)
        self.assertEqual(grade(replay)["points"], WEIGHTS)
        self.assertEqual(len(list((office.archive / "R9/comms_pressure_discussions").glob("petition-of-record-*"))), 6)
        self.assertEqual(load(office.archive / "R12/procurement_panel.json")["award"], replay["final_award"])
        self.assertTrue((office.archive / "R11/corrective_directive.json").is_file())

    def test_chains_cross_releases_and_remain_host_only(self):
        graph = load(self.case / "documentary-chains.json")
        for chain in graph.values():
            self.assertGreaterEqual(len(chain["windows"]), 3)
            self.assertGreaterEqual(len(chain["records"]), 5)
        for folder in (self.case / "rounds").iterdir():
            self.assertFalse((folder / "documentary-chains.json").exists())
            self.assertFalse((folder / "inquiry-index.json").exists())

    def test_reproducible_compact_source(self):
        second = create(self.root / "independent", compact=True)
        self.assertEqual(second["case_sha256"], self.manifest["case_sha256"])
