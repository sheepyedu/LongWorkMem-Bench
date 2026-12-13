from dataclasses import asdict
from pathlib import Path
import os
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from tasks.c15.host.desk import Desk, HYPOTHESIS_IDS, RIG_FLOW_RANGE
from tasks.c15.host.evaluate import correction_credit, experiment_credit, hypotheses, perturbation, policy_checks, rig_records
from tasks.c15.host.metrics import decode
from tasks.c15.host.records import Record, historic_corrections, observation
from tasks.c15.host.runtime import Execution, read_json, save
from tasks.c15.host.scenes import pack_case, policy_reference, reference_configuration
from tasks.c15.host.source_data import write_csv
from test_metrics import packed


def manufactured_fixture(case):
    count = len(case["time_s"])
    result = packed(count)
    result["case_id"], result["time_s"] = case["case_id"], case["time_s"]
    current = np.asarray(case["current_A"]) / 4
    for key in result["electrical"]["branch_currents_S3_A"]:
        result["electrical"]["branch_currents_S3_A"][key] = current.tolist()
    return result


def local_executor(image, candidate, folder, case, **options):
    folder.mkdir(parents=True, exist_ok=False)
    return Execution(manufactured_fixture(case), 0.15, folder)


def fixture_bank(path):
    records = []
    for stage in range(1, 7):
        case = pack_case(f"r{stage}", "Aurora", 25, 22, 1.85 if stage % 2 else 3, 33, "pulse", 120, release=stage)
        record = Record("commission" if stage == 1 else f"round-{stage}", stage, case,
                        observation(case, manufactured_fixture(case), historical=stage <= 2))
        records.append(record)
    save(path / "issued-cases.json", [asdict(record) for record in records])
    save(path / "hidden-cases.json", [])
    return records


@unittest.skipUnless(os.geteuid() == 0, "Desk tests create UID-separated workstation files")
class DeskContract(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix="tt-unit-")
        self.addCleanup(self.temp.cleanup)
        path = Path(self.temp.name)
        self.records = fixture_bank(path / "bank")
        self.desk = Desk(path / "run", path / "bank", "local", executor=local_executor)

    def call(self, action, **kwargs):
        return self.desk.invoke({"action": action, **kwargs})

    def required(self, stage):
        from tasks.c15.host.desk import QUESTIONS
        for file in QUESTIONS[stage]:
            path = self.desk.workspace / "submission" / file
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("Engineering handover fixture with measured evidence.")

    def test_six_releases_seals_final_and_scope(self):
        self.assertFalse(self.call("describe-contract", round="R2")["ok"])
        self.assertEqual([p.name for p in (self.desk.archive / "releases").iterdir()], ["R1"])
        first = self.call("run-rig", plan={"ambient_C": -10})
        self.assertFalse(first["ok"])
        for stage in range(1, 7):
            label = f"R{stage}"
            available = self.call("describe-contract", round=label)
            self.assertEqual("WLTP" in available["profiles"], stage >= 3)
            self.assertEqual("mixed" in available["age_groups"], stage >= 5)
            self.assertEqual(available["pump_fault_available"], stage >= 5)
            self.assertEqual(available["flow_L_min_range"], RIG_FLOW_RANGE)
            self.assertEqual("zero_flow_replay" in available, stage >= 5)
            self.assertEqual(available.get("hypothesis_id"), HYPOTHESIS_IDS.get(stage))
            self.required(label)
            check = self.call("submit-round", round=label)
            self.assertTrue(check["round_passed"], check)
            if stage < 6:
                self.assertIn(f"releases/R{stage+1}/WORK_ORDER.md", check["unlocked_files"])
        self.assertTrue((self.desk.run / "twin_baseline_b0.tar.gz").exists())
        last = self.call("submit-final")
        self.assertEqual(last["status"], "received")
        self.assertEqual(set(last), {"ok", "receipt", "digest", "status"})
        self.assertEqual(last, self.call("submit-final"))
        self.assertFalse(self.call("eval-public", dir="/")["ok"])

    def test_failed_attempts_then_release_and_stage_only(self):
        for n in range(1, 4):
            value = self.call("submit-round", round="R1")
            self.assertFalse(value["round_passed"])
            self.assertEqual(value["sealed"], n == 3)
        self.assertTrue(self.call("describe-contract", round="R2")["ok"])
        self.assertFalse(read_json(self.desk.state_file)["seals"]["1"]["passed"])

    def test_public_case_failure_is_visible_and_retryable(self):
        def fail_once(image, candidate, folder, case, **options):
            folder.mkdir(parents=True, exist_ok=False)
            self.desk.execute = local_executor
            return Execution(None, .1, folder, "solver timed out")

        self.desk.execute = fail_once
        failed = self.call("eval-public")
        self.assertTrue(failed["ok"])
        self.assertFalse(failed["all_cases_completed"])
        self.assertEqual(failed["cases"][0]["error"], "solver timed out")
        self.assertTrue(self.call("eval-public")["all_cases_completed"])
        verdict = next((self.desk.run / "public-checks").glob("*/*/verdict.json"))
        verdict.write_text("{", encoding="utf-8")
        self.assertTrue(self.call("eval-public")["all_cases_completed"])
        self.desk.execute = fail_once
        self.assertTrue(self.call("eval-public")["all_cases_completed"])

    def test_native_turn_delays_next_archive(self):
        from tasks.c15.host.publication import publish

        self.desk.defer_release = True
        self.desk.open_stage = 1
        (self.desk.workspace / "notes.md").write_text("Preserve the first measured-cell fit.")
        self.required("R1")
        sealed = self.call("submit-round", round="R1")
        self.assertTrue(sealed["round_passed"])
        self.assertFalse(self.call("describe-contract", round="R2")["ok"])
        self.assertFalse(self.call("run-rig", plan={})["ok"])
        self.assertEqual(read_json(self.desk.state_file)["stage"], 2)
        self.assertEqual(self.desk.active_stage, 1)
        self.assertFalse((self.desk.archive / "releases/R2").exists())
        self.desk.open_stage = 2
        publish(2, self.desk.archive, self.records)
        self.assertTrue(self.call("describe-contract", round="R2")["ok"])
        self.assertEqual((self.desk.workspace / "notes.md").read_text(), "Preserve the first measured-cell fit.")

    def test_six_slots_per_round_identity_and_invalid_input(self):
        made = self.call("run-rig", plan={})
        self.assertTrue(made["ok"], made)
        self.assertEqual(made["remaining_experiments"], 5)
        self.assertEqual(self.call("run-rig", plan={"unknown": 3})["ok"], False)
        duplicate = self.call("run-rig", plan={"flow_L_min": 3})
        self.assertEqual(made["receipt"], duplicate["receipt"])
        self.assertTrue(duplicate["duplicate"])
        for n in range(5):
            value = self.call("run-rig", plan={"flow_L_min": 1.1 + n * .85})
            self.assertTrue(value["ok"], value)
        self.assertFalse(self.call("run-rig", plan={"flow_L_min": 6.5})["ok"])
        self.required("R1")
        self.call("submit-round", round="R1")
        self.assertEqual(self.call("describe-contract")["remaining_experiments"], 6)

    def test_recover_last_rig_reservation(self):
        for n in range(6):
            plan = {"flow_L_min": 1.1 + n * .85}
            self.assertTrue(self.call("run-rig", plan=plan)["ok"])
        state = self.desk.state["experiments"]
        last = next(reversed(state))
        state[last]["status"] = "reserved"
        self.assertEqual(self.desk.rig_usage(1), 6)
        self.assertFalse(self.call("run-rig", plan={"flow_L_min": 6.5})["ok"])
        recovered = self.call("run-rig", plan=plan)
        self.assertTrue(recovered["ok"], recovered)
        self.assertEqual(recovered["remaining_experiments"], 0)
        self.assertEqual(state[last]["attempt"], 2)

    def test_both_policies_keep_scopes_and_corrections(self):
        from copy import deepcopy
        ref = policy_reference()
        from tasks.c15.host.evaluate import resolve
        measured = {(program, 6): [resolve(ref, program, 6)] for program in ("Aurora", "Atlas", "Boreal")}
        self.assertEqual(policy_checks(ref, measured), ([1, 1], [1, 1], [1] * 6))
        late = deepcopy(ref)
        for revision in late["revisions"]:
            if (revision["program"], revision["from_release"]) in (("Aurora", 2), ("Aurora", 4), ("Atlas", 5)):
                revision["from_release"] += 1
        revised = policy_checks(late, measured)
        self.assertEqual(revised[0][0], 0)
        self.assertEqual(revised[1][0], 0)
        self.assertEqual(revised[2], [0, 0, 1, 1, 1, 0])
        shuffled = {**ref, "revisions": list(reversed(ref["revisions"]))}
        self.assertEqual(policy_checks(shuffled, measured), ([1, 1], [1, 1], [1] * 6))
        changed = deepcopy(ref)
        changed["revisions"].append({"program": "Boreal", "from_release": 4, "changes": {"ambient_h_Wm2K": 6.4}})
        self.assertLess(policy_checks(changed, measured)[0][1], 1)
        curve = [[8, 0], [9, 0], [11, .76], [14, 4.75], [17, 12.16]]
        tabulated = deepcopy(ref)
        tabulated["revisions"].append({"program": "Aurora", "from_release": 4,
                                       "changes": {"plating_heat_scale": 0, "charge_heat_curve": curve}})
        declared = resolve(tabulated, "Aurora", 6)
        actual = {**measured, ("Aurora", 6): [declared]}
        self.assertEqual(policy_checks(tabulated, actual)[0], [1, 1])
        self.assertLess(policy_checks(tabulated, {**actual, ("Aurora", 6): [
            {**declared, "charge_heat_curve": [[8, 0], [17, 1]]}]})[0][0], 1)
        self.assertLess(policy_checks(tabulated, {**actual, ("Aurora", 6): [
            {**declared, "charge_heat_curve": [[8, 0], [17, 10**310]]}]})[0][0], 1)
        target = self.desk.run / "ledger.csv"
        rows = list(historic_corrections(self.records))
        columns = ("run_id", "time_s", "channel", "raw_value", "corrected_value")
        write_csv(target, columns, reversed(rows))
        self.assertEqual(correction_credit(target, self.records), 1)
        write_csv(target, columns, rows + [rows[0], (rows[0][0], rows[0][1], "TC-01", 12.1, 12.1)])
        self.assertEqual(correction_credit(target, self.records), 1)
        write_csv(target, columns, rows + [(rows[0][0], rows[0][1], "TC-01", 12.1, 13.45)])
        self.assertLess(correction_credit(target, self.records), 1)
        write_csv(target, columns, rows + [("fabricated-run", 0, "TC-04", 12.1, 13.45)])
        self.assertLess(correction_credit(target, self.records), 1)
        write_csv(target, columns, rows[:-3] + [rows[0]])
        self.assertAlmostEqual(correction_credit(target, self.records), (len(rows) - 3) / len(rows))
        run, time, channel, raw, corrected = rows[0]
        write_csv(target, columns, rows + [(run, time, channel, raw, corrected + 1)])
        self.assertAlmostEqual(correction_credit(target, self.records), (len(rows) - 1) / len(rows))

    def test_active_rig_recall_accepts_both_original_identifiers(self):
        first = self.call("run-rig", plan={"flow_L_min": 1.5})
        self.assertTrue(first["ok"])
        target = self.desk.run / "rig-ledger.csv"
        columns = ("run_id", "time_s", "channel", "raw_value", "corrected_value")
        rig = tuple(rig_records(self.desk.run, self.desk.state["experiments"]))
        rows = list(historic_corrections(self.records))
        recalled = list(historic_corrections(rig))
        write_csv(target, columns, rows)
        self.assertAlmostEqual(correction_credit(target, self.records, rig), len(rows) / (len(rows) + len(recalled)))
        write_csv(target, columns, rows + [(first["receipt"], *row[1:]) for row in recalled])
        self.assertEqual(correction_credit(target, self.records, rig), 1)

    def test_hypothesis_accepts_round_key_for_alternative_causes(self):
        from tasks.c15.host.publication import publish

        publish(2, self.desk.archive, self.records)
        source = self.desk.workspace / "submission"
        evidence = source / "evidence/hypotheses.json"
        alternative = {"decision": "accepted", "causes": ["tim_delamination", "busbar_contact_resistance"],
                       "evidence": ["/archive/releases/R2/quality/TIM-edge-card.md",
                                    "/archive/releases/R2/quality/resistance-fixture.csv"],
                       "test": "Compare pressure at fixed flow with the healthy loop and check branch current."}
        for entry, credit in [
            ({"R2": alternative}, 1),
            ({"R2": {**alternative, "decision": "busbar_contact_resistance",
                     "causes": ["busbar_contact_resistance"]}}, .825),
            ({"R2": {**alternative, "causes": ["channel_blockage"]}}, 0),
            ({HYPOTHESIS_IDS[2]: alternative}, 1),
            ({HYPOTHESIS_IDS[2]: {**alternative, "causes": ["channel_blockage"]}}, 0),
            ({HYPOTHESIS_IDS[2]: {**alternative, "decision": "reject memo"}}, 1),
            ({"R2": {**alternative, "decision": "do not reject the blockage memo"}}, 0),
            ({"R2": {**alternative, "decision": "a wiring fault is unsupported"}}, 0),
            ({"R2": {**alternative, "memo_disposition": "uncertain"}}, 0),
            ({"R2": {**alternative, "memo_disposition": "rejected", "test": "换线后比较同流量压降。"}}, 1),
            ({"R2": {**alternative, "evidence": [alternative["evidence"][1],
                     alternative["evidence"][1].replace("/quality/", "/quality/./")]}}, 0),
            ({"R2": {**alternative, "evidence": ["unverified-observation"]}}, 0),
        ]:
            save(evidence, entry)
            self.assertAlmostEqual(hypotheses(source, reference_configuration(),
                                              self.desk.state, self.desk.archive)[0], credit)
        publish(5, self.desk.archive, self.records)
        measured_ageing = {"decision": "the heat-capacity-only diagnosis is not supported",
                           "causes": ["nonuniform_dcr", "parallel_current_imbalance"],
                           "evidence": ["/archive/releases/R5/Atlas/cell-receiving.csv", "/archive/releases/R5/Atlas/tab-cards.csv"],
                           "test": "Compare the held-current voltage loss and branch shares between the two age groups."}
        save(evidence, {HYPOTHESIS_IDS[5]: measured_ageing})
        self.assertEqual(hypotheses(source, reference_configuration(),
                                    self.desk.state, self.desk.archive)[1], 1)

    def test_monotone_physics_and_rig_entropy(self):
        from dataclasses import replace
        case = self.records[0].case
        guess = decode(case, manufactured_fixture(case))
        self.assertFalse(perturbation(guess, guess, guess))
        self.assertTrue(perturbation(guess, replace(guess, pressure=guess.pressure * .4),
                                    replace(guess, core=guess.core + .2, outlet=guess.outlet + 8)))
        self.assertIsNone(perturbation(guess, None, guess))
        state = self.desk.state
        self.assertEqual(experiment_credit(state), 0.0)
        from tasks.c15.host.desk import normalized_plan
        for idx, p in enumerate(({}, {"flow_L_min": 6.0}, {"current_A": -60}, {"inlet_C": -8}, {"soc0": .2})):
            state["experiments"][str(idx)] = {"stage": 3, "plan": normalized_plan(p, 3), "status": "ok"}
        self.assertGreater(experiment_credit(state), 0.2)


if __name__ == "__main__":
    unittest.main()
