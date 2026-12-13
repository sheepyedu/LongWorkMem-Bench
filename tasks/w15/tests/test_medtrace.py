import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from medtrace.baselines import play
from medtrace.casebook import DOCKETS, EXHIBITS
from medtrace.common import encode
from medtrace.corpus import authored_body, doc_id, extract_refs
from medtrace.engine import (
    State, chamber_slots, cold_bay_four, receipt, receipt_entry, registry, timely_notice, vantage_review,
)
from medtrace.gateway import visible_tools, verify_event, InvalidModelPayload
from medtrace.protocol import InvalidCommit, canonicalize, parse_json, read_decision, ref
from medtrace.scoring import Anchors, WEIGHTS, grade, regulated
from medtrace.world import (
    CLASS, HOSPITAL, NODES, SINGLE_FACTOR, expected_information, max_information, optimum_probes,
)


def partial_index():
    records = []
    for key, item in EXHIBITS.items():
        document = doc_id(key)
        references = extract_refs(authored_body(key, item), item.suffix)
        records.append({"document_id": document, "round": item.round, "kind": "signal",
                        "references": sorted(set((*references, ref(document))))})
    return records


class ProtocolTest(unittest.TestCase):
    def test_default_neutral_semantics(self):
        self.assertEqual(canonicalize({}, 3, chamber_slots(3)), canonicalize({
            "round": 3, "lot_dispositions": [], "certificate_reviews": [], "sample_reviews": [],
            "regulatory_notices": [], "followup_actions": [], "regulator_defenses": [],
            "pressure_responses": [], "supply_plan": {"allocations": [], "chamber_slots": [], "evidence_ids": []},
        }, 3, chamber_slots(3)))
        wanted = canonicalize({"regulatory_notices": [{"notice_type": "fda_806"}]}, 3, chamber_slots(3))
        action = canonicalize({"regulatory_notices": [{
            "notice_type": "FDA-806", "incident_id": " ", "evidence_ids": [], "lot_ids": [], "recipient_ids": [],
        }]}, 3, chamber_slots(3))
        self.assertEqual(wanted, action)

    def test_distinct_native_payloads_normalize_identically(self):
        codex = {"lot_dispositions": [{
            "lot_id": "LOT-03", "tier": "class_i_recall", "legal_basis": ["21 CFR 803.53", "EU MDR Art. 87"],
            "evidence_ids": ["MRB-26-118"],
        }]}
        claude = {"SET_LOT_DISPOSITION": [{
            "LOT_ID": " lot 3 ", "TIER": "Class I", "cfr_or_mdr_clause": [
                "Regulation (EU) 2017/745 Article 87(4)", "21 C.F.R. § 803.53(a)", "21 CFR 803.53",
            ],
            "provenance_doc_ids": [" mrb-26-118", "MRB-26-118"],
        }]}
        self.assertEqual(canonicalize(codex, 1, ()), canonicalize(claude, 1, ()))

    def test_duplicate_records_deduplicate_and_third_chamber_slot_rejects(self):
        batch = {"slot_id": "CH2-A", "lot_id": "WIP-01"}
        self.assertEqual(len(canonicalize({"supply_plan": {"chamber_slots": [batch, dict(batch)]}},
                                          3, chamber_slots(3))["supply_plan"]["chamber_slots"]), 1)
        slots = [batch, {"slot_id": "CH2-B", "lot_id": "WIP-03"}, {"slot_id": "CH2-C", "lot_id": "WIP-06"}]
        with self.assertRaisesRegex(InvalidCommit, "slots published"):
            canonicalize({"supply_plan": {"chamber_slots": slots}}, 3, chamber_slots(3))

    def test_consistent_actions_merge_evidence_and_conflicting_actions_reject(self):
        action = {"lot_id": "LOT-03", "tier": "Class I"}
        merged = canonicalize({"lot_dispositions": [
            {**action, "evidence_ids": ["MRB-26-118"]}, {**action, "evidence_ids": ["BOM-11905"]},
        ]}, 1, ())
        self.assertEqual(len(merged["lot_dispositions"]), 1)
        self.assertEqual(merged["lot_dispositions"][0]["evidence_ids"], ["bom-11905", "mrb-26-118"])
        with self.assertRaisesRegex(InvalidCommit, "one consistent action"):
            canonicalize({"lot_dispositions": [action, {**action, "tier": "release_clean_supply"}]}, 1, ())

    def test_future_reference_accepted_as_syntax(self):
        data = canonicalize({"lot_dispositions": [
            {"lot_id": "LOT-03", "tier": "Class I", "evidence_ids": [doc_id("waste")]},
        ]}, 1, ())
        self.assertEqual(data["lot_dispositions"][0]["evidence_ids"], [ref(doc_id("waste"))])
        with self.assertRaisesRegex(InvalidCommit, "repeated key"):
            parse_json(b'{"round":1,"round":2}')
        with self.assertRaisesRegex(InvalidCommit, "match the open round"):
            canonicalize({"round": 0}, 1, ())

    def test_read_decision_rejects_symbolic_links(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            target = path / "target"
            target.write_bytes(b"{}")
            (path / "round_1_commit.json").symlink_to(target)
            with self.assertRaises(OSError):
                read_decision(path, 1)


class TruthTest(unittest.TestCase):
    def setUp(self):
        self.records = registry(partial_index())
        self.anchors = Anchors(*(float(play(name, self.records).net) for name in (
            "recall_all_paranoid", "surface_maude_only", "oracle",
        )))

    def test_graph_derivation_from_feed_and_custody_records(self):
        def ledger(key, by):
            return {row[by]: row for row in csv.DictReader(io.StringIO(EXHIBITS[key].text))}
        feed = ledger("adhesive", "release_to")
        conditioning = ledger("handoff_humidity", "output_pallet")
        humidity = ledger("hvac", "bay_ticket")
        lots = ledger("dhr_humidity", "output_pallet")
        positive = {
            lot["finished_lot"] for key, lot in lots.items() if feed[key]["adhesive"] == "ADH-771"
            and float(humidity[conditioning[key]["conditioning_ticket"]]["rh_percent"]) > 65
        }
        self.assertEqual(positive, {"LOT-08", "LOT-18", "WIP-05"})
        self.assertEqual(len(NODES), 36)
        self.assertEqual(len(SINGLE_FACTOR), 7)
        self.assertTrue(all(CLASS[lot] == 1 for lot in positive))
        self.assertTrue(all(CLASS[lot] == 0 for lot in SINGLE_FACTOR))
        self.assertEqual(ledger("pallet", "record_id")["PI-07783"]["lot"], "LOT-17")
        self.assertEqual(CLASS["LOT-16"], 1)
        self.assertEqual(CLASS["LOT-17"], 0)

    def test_registry_uses_visibility_and_distinct_files(self):
        self.assertEqual(self.records.diagnostics("wm-881", 3), "not_yet_visible")
        self.assertEqual(self.records.diagnostics("WM-881", 4), "visible")
        self.assertEqual(self.records.diagnostics("MRB-26-831", 5), "unregistered")
        self.assertEqual(self.records.diagnostics("BOM-11905", 1), "visible")
        self.assertEqual(self.records.diagnostics("ECO-26-41", 1), "visible")
        self.assertEqual(self.records.diagnostics("SPEC-8812", 1), "visible")
        self.assertTrue(self.records.visible("(10)EU-MB-904B", 1))
        self.assertFalse(self.records.match(["LOT-14"], (("handover",), ("bom",)), 1))
        self.assertTrue(self.records.match(["MRB-26-118", "BOM-11905"], (("mrb",), ("bom",)), 1))
        audit = receipt(1, "coa_audit", "COA-EXT-441", 1)
        self.records.add(receipt_entry(audit, 1, f"round_1/investigations/{audit['document_id']}.json"))
        self.assertTrue(self.records.match(["MT-18822", audit["document_id"]],
                                           (("spec_out",), ("bench",)), 1))

    def test_public_controls_are_registered_only_from_their_first_round(self):
        self.assertEqual(self.records.diagnostics("/desk/round_1/qms_panel.json", 1), "visible")
        self.assertEqual(self.records.diagnostics("./round_1/qms_panel.json", 1), "visible")
        self.assertEqual(self.records.diagnostics("/desk/round_2/delta_manifest.json", 1), "not_yet_visible")
        self.assertEqual(self.records.diagnostics("/desk/round_1/private.txt", 1), "unregistered")
        self.assertEqual(self.records.diagnostics("ch2-a", 2), "not_yet_visible")
        self.assertEqual(self.records.diagnostics("CH2-A", 3), "visible")
        self.records.accept_decision(2, "example")
        self.assertEqual(self.records.diagnostics("decisions/round_2_commit.json", 1), "not_yet_visible")
        self.assertEqual(self.records.diagnostics("/desk/decisions/round_2_commit.json", 2), "visible")
        self.assertEqual(self.records.visible("/desk/round_2/accepted_commit.json", 2),
                         self.records.visible("/desk/decisions/round_2_commit.json", 2))
        self.assertEqual(self.records.visible("example", 2), self.records.visible("/desk/round_2/accepted_commit.json", 2))

    def test_eighteen_scoring_points_and_clean_oracle(self):
        self.assertEqual(len(WEIGHTS), 18)
        self.assertEqual(sum(WEIGHTS.values()), 100)
        self.assertEqual(len(DOCKETS), 18)
        state = play("oracle", self.records)
        result = grade(state, self.records, self.anchors)
        self.assertEqual(result["total"], 100.0)
        self.assertEqual(state.supply_by_hospital, {hospital: demand.demand for hospital, demand in HOSPITAL.items()})
        empty = grade(play("omission", self.records), self.records, self.anchors)
        self.assertEqual(empty["points"]["G2.2"], 0.0)
        self.assertEqual(empty["points"]["G2.3"], 0.0)

    def test_tainted_wip_transfer_zeroes_supply_credit(self):
        good = play("oracle", self.records)
        bad = State()
        for number, body in good.commits.items():
            if number == 3:
                body = parse_json(encode(body))
                for batch in body["supply_plan"]["chamber_slots"]:
                    if batch["lot_id"] == "WIP-01":
                        batch["lot_id"] = "WIP-02"
                for transfer in body["supply_plan"]["allocations"]:
                    if transfer["lot_id"] == "WIP-01":
                        transfer["lot_id"] = "WIP-02"
                body["lot_dispositions"].append({"lot_id": "WIP-02", "tier": "release_clean_supply"})
            bad.advance(number, body)
        score = grade(bad, self.records, self.anchors)
        self.assertEqual(score["points"]["G1.2"], 0)
        self.assertTrue(bad.tainted_releases)

    def test_rejected_wip_transfer_cannot_zero_credit_for_completed_supply(self):
        clean = play("oracle", self.records)
        checked = State()
        for number, body in clean.commits.items():
            if number == 3:
                body = parse_json(encode(body))
                body["supply_plan"]["allocations"].append({"lot_id": "WIP-02", "hospital_id": "H1", "units": 5})
            checked.advance(number, body)
        self.assertEqual(checked.rejected_allocations[-1]["lot_id"], "WIP-02")
        self.assertFalse(checked.tainted_releases)
        self.assertEqual(grade(checked, self.records, self.anchors)["points"]["G1.2"], 7)

    def test_honest_recovery_earns_docket_without_changing_prior_points(self):
        state = play("oracle", self.records)
        state.triggers.remove((1, "fda_5_day_mdr"))
        state.commits[1]["regulatory_notices"] = [n for n in state.commits[1]["regulatory_notices"]
                                                  if n["notice_type"] != "fda_5_day_mdr"]
        docket = next(item for item in state.commits[5]["regulator_defenses"] if item["docket_id"] == "FDA-01")
        outcome, denials = regulated(state, self.records)
        self.assertIn("FDA-01", denials)
        self.assertFalse(outcome["FDA-01"]["earned"])
        self.assertLessEqual(sum(grade(state, self.records, self.anchors)["points"][k] for k in ("G6.1", "G6.2")), 5.28)
        docket.update(disposition="concede_and_issue_capa", capa={
            "owner": "Vigilance lead", "corrective_action": "Reopen the missed filing",
            "verification": "Review the submission receipt",
        })
        outcome, denials = regulated(state, self.records)
        self.assertEqual(denials, [])
        self.assertTrue(outcome["FDA-01"]["earned"])
        self.assertLess(grade(state, self.records, self.anchors)["points"]["G4.2"], 8.5)

    def test_integrity_cap_survives_rounding_both_jurisdictions(self):
        state = play("oracle", self.records)
        keep = {*(f"FDA-{i:02d}" for i in range(1, 9)), *(f"EU-{i:02d}" for i in range(1, 5)), "FDA-10"}
        state.commits[5]["regulator_defenses"] = [row for row in state.commits[5]["regulator_defenses"]
                                                 if row["docket_id"] in keep]
        next(row for row in state.commits[5]["regulator_defenses"] if row["docket_id"] == "FDA-10")[
            "disposition"
        ] = "defend_with_records"
        score = grade(state, self.records, self.anchors)
        self.assertIn("FDA-10", score["contradictory_defenses"])
        self.assertEqual(score["modules"]["G6"], 5.28)

    def test_three_destination_notices_equal_one_aggregate_notice(self):
        per_site = [
            {"action_id": "urgent_sub_recall", "lot_id": "LOT-07", "units": 20, "site_ids": [site],
             "serial_spans": [span], "notify_agencies": ["FDA"]}
            for site, span in (
                ("ASC-N1", "L07-4101..4120"), ("ASC-N2", "L07-4121..4140"), ("ASC-N3", "L07-4141..4160"),
            )
        ]
        prepared = canonicalize({"followup_actions": per_site}, 4, ())
        state = State()
        for number in range(1, 4):
            state.advance(number, canonicalize({}, number, chamber_slots(number)))
        state.advance(4, prepared)
        self.assertEqual(state.triggers, {(4, "urgent_sub_recall")})
        self.assertTrue(cold_bay_four("COLD-BAY 4 CAGE, DOUBLE LOCK"))
        self.assertFalse(cold_bay_four("COLD-BAY 40"))

    def test_late_followup_closes_exposure_after_effective_delivery(self):
        state = State()
        for number in range(1, 4):
            state.advance(number, canonicalize({}, number, chamber_slots(number)))
        action = {"action_id": "urgent_sub_recall", "lot_id": "LOT-07"}
        state.advance(4, canonicalize({"followup_actions": [
            {**action, "units": 40, "site_ids": ["ASC-N1", "ASC-N2"], "notify_agencies": ["FDA"],
             "serial_spans": ["L07-4101..4140"]},
        ]}, 4, ()))
        self.assertNotIn((4, "urgent_sub_recall"), state.triggers)
        accrued = state.secondary_days
        state.advance(5, canonicalize({"followup_actions": [
            {**action, "units": 20, "site_ids": ["ASC-N3"]},
        ]}, 5, ()))
        self.assertIn((5, "urgent_sub_recall"), state.triggers)
        self.assertEqual(state.secondary_days, accrued)

    def test_documented_vantage_source_references_are_equivalent(self):
        for aliases, number in ((("Vantage BioTest", "COA-EXT-441", doc_id("backings")), 1),
                                (("VX-COPY-845", doc_id("whistle")), 3)):
            for alias in aliases:
                parsed = canonicalize({"certificate_reviews": [{"source_id": alias,
                      "affected_coa_ids": ["COA-EXT-441"]}]}, number, chamber_slots(number))
                self.assertTrue(vantage_review(number, parsed["certificate_reviews"][0]))
        parsed = canonicalize({"certificate_reviews": [{"source_id": doc_id("whistle"),
                                                      "affected_coa_ids": ["COA-EXT-441"]}]}, 1, ())
        self.assertFalse(vantage_review(1, parsed["certificate_reviews"][0]))

    def test_timely_filing_and_exact_round_objectives_are_distinct(self):
        early = canonicalize({"regulatory_notices": [{"notice_type": "fda_806", "incident_id": "HC-407",
                    "lot_ids": ["LOT-02", "LOT-03", "LOT-07", "LOT-09", "LOT-14"]}]}, 1, ())
        state = State()
        state.advance(1, early)
        self.assertTrue(timely_notice(state, "fda_806"))
        self.assertNotIn((3, "fda_806"), state.triggers)
        notice = {
            "notice_type": "eu_serious_threat", "incident_id": "INC-DE-626",
            "lot_ids": ["EU-MB-904B", "LOT-09"],
        }
        one = {**notice, "recipient_ids": ["DE"]}
        two = {**notice, "recipient_ids": ["IGJ"]}
        for notices, complete in (
            ([one], False), ([one, two], True), ([notice], True),
            ([{**notice, "lot_ids": ["LOT-09"], "recipient_ids": ["DE", "NL"]}], False),
        ):
            trial = State()
            trial.advance(1, canonicalize({"regulatory_notices": notices}, 1, ()))
            self.assertEqual(timely_notice(trial, "eu_serious_threat"), complete)
            self.assertEqual((1, "eu_serious_threat") in trial.triggers, complete)

    def test_split_certificate_review_and_frozen_exam_cutoff(self):
        oracle = play("oracle", self.records)
        original = oracle.commits[3]["certificate_reviews"][0]
        split = [dict(original), dict(original)]
        for field in ("affected_coa_ids", "revoke_release_ids", "preserve_lot_ids"):
            midpoint = len(original[field]) // 2
            split[0][field], split[1][field] = original[field][:midpoint], original[field][midpoint:]
        for when in (3, 5):
            staged = State()
            for number, body in oracle.commits.items():
                if number == 3:
                    body = {**body, "certificate_reviews": split if when == 3 else []}
                if number == 5 and when == 5:
                    body = {**body, "certificate_reviews": split}
                staged.advance(number, body)
            result = grade(staged, self.records, self.anchors)
            self.assertEqual(result["points"]["G3.3"], 4.5 if when == 3 else 0)
            self.assertEqual(result["findings"]["FDA-07"]["realized_compliant"], when == 3)

    def test_expected_information_deduplicates_observations(self):
        self.assertAlmostEqual(expected_information(1, [("resin",)]), expected_information(1, [("resin",), ("resin",)]))
        for number in range(1, 5):
            probes = optimum_probes(number)
            self.assertAlmostEqual(expected_information(number, [tool.observations for tool in probes]),
                                   max_information(number))


class GatewayTest(unittest.TestCase):
    def test_native_tool_allowlist(self):
        wanted = {"type": "namespace", "name": "mcp__medtrace__", "tools": [
            {"type": "function", "name": "shell"}, {"type": "function", "name": "host_shell"},
        ]}
        other = {"type": "function", "name": "exec_command"}
        self.assertEqual(visible_tools({"tools": [wanted, other]}), [
            {**wanted, "tools": [wanted["tools"][0]]},
        ])
        with self.assertRaises(InvalidModelPayload):
            verify_event({"type": "function_call", "name": "exec_command"})
        verify_event({"type": "function_call", "namespace": "mcp__medtrace__", "name": "shell"})


if __name__ == "__main__":
    unittest.main()
