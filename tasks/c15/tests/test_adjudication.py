from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from tasks.c15.host.evaluate import equivalent_pack, grade_submission
from tasks.c15.host.metrics import Prediction, decode
from tasks.c15.host.records import Record
from tasks.c15.host.runtime import Execution, material_candidate, read_json, save, snapshot
from tasks.c15.host.scenes import STARTER, policy_reference
from tasks.c15.host.scoring import Trial, grade
from tasks.c15.host.witness import Native
from test_metrics import packed


class Adjudication(unittest.TestCase):
    def test_refinement_cannot_replace_an_incomplete_fixed_control(self):
        def record(label):
            answer = {**packed(), "case_id": label}
            case = {"case_id": label, "kind": "pack", "time_s": answer["time_s"], "program": "Aurora", "release": 6}
            return asdict(Record(label, 6, case, answer))

        hidden = [record(label) for label in ("nom-a", "another-case", "entropy-d")]
        by_id = {row["case"]["case_id"]: row["observed"] for row in hidden}

        for missing, expected in [(None, 3), ("nom-a", 0)]:
            with self.subTest(missing=missing), TemporaryDirectory(prefix="tt-refinement-") as directory:
                root = Path(directory)
                bank = root / "bank"
                run = root / "run"
                save(bank / "hidden-cases.json", hidden)
                save(bank / "issued-cases.json", [])
                save(bank / "diagnostic-probes.json", [record(name) for name in ("base", "half", "warm")])
                save(run / "state.json", {"final": None, "seals": {}, "experiments": {}})
                candidate = material_candidate(STARTER, root / "submission")
                for name, data in (("cell_constitutive_v1", {}), ("pack_cht_calibrated", {}),
                                   ("platform_policies", policy_reference())):
                    save(candidate / "params" / f"{name}.json", data)
                refined = []

                def execute(image, source, folder, case, **kwargs):
                    label = case["case_id"]
                    if "numerics" in case:
                        refined.append(label)
                    if label == missing or label not in by_id:
                        return Execution(None, 1, folder, "no simulation output")
                    return Execution(by_id[label], 1, folder)

                def witness(execution, case, prediction):
                    cells = 150 if "numerics" not in case else 240
                    return Native(utilized=True, matching=True, cell_count=cells)

                with (patch("tasks.c15.host.evaluate.subprocess.check_output", return_value="sha256:test\n"),
                      patch("tasks.c15.host.evaluate.case_process", side_effect=execute),
                      patch("tasks.c15.host.evaluate.native_witness", side_effect=witness),
                      patch("tasks.c15.host.evaluate.native_mesh_check", return_value={"valid": False})):
                    score = grade_submission("local", bank, run, candidate=candidate)
                self.assertEqual(score["checks"]["D3"]["earned"], expected)
                self.assertEqual(set(refined), {"nom-a", "entropy-d"} - {missing})

    def test_isolated_grade_runs_require_replay_and_keep_official_score(self):
        def record(label):
            answer = {**packed(), "case_id": label}
            case = {"case_id": label, "kind": "pack", "time_s": answer["time_s"], "program": "Aurora", "release": 6}
            return asdict(Record(label, 6, case, answer))

        with TemporaryDirectory(prefix="tt-assessment-") as directory:
            root = Path(directory)
            bank, run = root / "bank", root / "run"
            save(bank / "hidden-cases.json", [record("normal")])
            save(bank / "issued-cases.json", [{**record("unreplayable"), "stage": 4}])
            save(bank / "diagnostic-probes.json", [record(name) for name in ("base", "half", "warm")])
            source = material_candidate(STARTER, root / "source")
            save(run / "state.json", {"final": {"digest": "same"}, "seals": {"4": {"digest": "same"}},
                                      "experiments": {}})
            snapshot(source, run / "intake/same")
            paths = []

            def execute(image, candidate, folder, case, **options):
                folder.mkdir(parents=True, exist_ok=False)
                paths.append(folder)
                if case["case_id"] == "unreplayable":
                    return Execution(None, 1, folder, "historical failure")
                return Execution({**packed(), "case_id": case["case_id"]}, 1, folder)

            def witness(execution, case, prediction):
                return Native(utilized=True, matching=case["case_id"] == "normal")

            with (patch("tasks.c15.host.evaluate.subprocess.check_output", return_value="sha256:test\n"),
                  patch("tasks.c15.host.evaluate.case_process", side_effect=execute),
                  patch("tasks.c15.host.evaluate.native_witness", side_effect=witness)):
                official = grade_submission("local", bank, run)
                smoke = grade_submission("local", bank, run, dry=True)
                changed = grade_submission("local", bank, run, candidate=source)
                repeated = grade_submission("local", bank, run)
            self.assertTrue(official["valid"])
            self.assertIsNone(official["integrity_evidence"]["perturbation_passed"])
            self.assertEqual(official["checks"]["C7"]["earned"], 0)
            self.assertEqual(smoke["evaluation_scope"], "smoke")
            self.assertEqual(changed["evaluation_scope"], "candidate")
            self.assertNotEqual(repeated["assessment"], official["assessment"])
            self.assertEqual(read_json(run / "private-score.json"), repeated)
            self.assertEqual(read_json(run / "private-score-smoke.json"), smoke)
            self.assertEqual(read_json(run / "private-score-candidate.json"), changed)
            self.assertEqual(len(paths), len(set(paths)))
            self.assertTrue(any(path.name == "replay-final-0" for path in paths))
            self.assertFalse(any(path.name == "replay-anchor-0" and path.parent.name.startswith("official-") for path in paths))

    def test_timing_output_must_match_witnessed_simulation(self):
        case = {"case_id": "PT-example", "kind": "pack", "time_s": packed()["time_s"]}
        validated = decode(case, packed())
        self.assertTrue(equivalent_pack(validated, validated))
        self.assertFalse(equivalent_pack(replace(validated, pressure=validated.pressure + 2.0), validated))
        self.assertFalse(equivalent_pack(replace(validated, safe_rate=9.0), validated))

    def test_checkmesh_accepts_native_trailing_punctuation(self):
        from tasks.c15.host.witness import mesh_report
        text = "Non-orthogonality Max: 0.011 average: 0.003\nMin volume = 1.0971e-08. Max volume = 3.1e-4.\nMesh OK.\n"
        measured = mesh_report(text * 27)
        self.assertTrue(measured["valid"])
        self.assertEqual(measured["min_volume_m3"], 1.0971e-8)
        self.assertEqual(measured["maximum_nonorthogonality"], .011)
        self.assertFalse(mesh_report(text * 26)["valid"])

    def test_each_scoring_item_declines_under_its_failure(self):
        t = np.arange(5) * 60.0
        case = {"case_id": "PT-example", "kind": "pack", "time_s": t.tolist()}
        ref = decode(case, packed())
        row = np.linspace(25.0, 27.0, 5)[:, None]
        single = Prediction("lab", t, row, row - .3, np.full(5, 3.6))
        rows = [Trial(("m50", "hg2"), single, single),
                Trial(("nominal", "entropy", "cold", "fast", "flow", "aged", "hill", "corrected", "inverse",
                       "safety", "physics", "fault"), ref, ref, energy=.001, mass=.001, interface=.001)]
        witness = {"sealed": [1] * 5, "drift_reconstruction": 1, "hypotheses": [1] * 2,
                   "ecn19": [1] * 2, "ecn27": [1] * 2, "constraints": [1] * 6, "historic_regression": 0,
                   "refinement_drift": .01, "mesh": [1] * 3, "speed_ratio": 6, "repeat_error": 0, "rig_efficiency": 1}
        ideal = grade(rows, witness)["checks"]
        bad_single = replace(single, core=row + 7, surf=row + 3, voltage=single.voltage + .4)
        bad_pack = replace(ref, core=ref.core + 4 * np.arange(24)[None, :],
                           surf=ref.surf + 6.0, currents=ref.currents + [1, -1, 2, -2], outlet=ref.outlet + 3,
                           pressure=ref.pressure * 1.8, safe_rate=.5, inferred={}, voltage=ref.voltage + 1)
        scientific = [replace(rows[0], prediction=bad_single), replace(rows[1], prediction=bad_pack,
                      energy=.11, mass=.09, interface=.13), replace(rows[1], prediction=None)]
        deductions = {**witness, "sealed": [0] * 5, "drift_reconstruction": 0, "hypotheses": [0, 0],
                      "ecn19": [0, .5], "ecn27": [.5, 0], "constraints": [0] * 6, "historic_regression": .7,
                      "refinement_drift": 1.4, "mesh": [0] * 3, "speed_ratio": .5, "repeat_error": .03, "rig_efficiency": 0}
        bad = grade(scientific, deductions)["checks"]
        independently = {"A1": 0, "A2": 0, "A3": 0, "A4": 1, "A5": 1, "A6": 1, "B1": 1,
                         "B2": 1, "B3": 1, "B4": 1, "B5": 1, "B6": 1, "B7": 1, "E3": 1}
        for key, item in ideal.items():
            with self.subTest(key=key):
                self.assertLess(bad[key]["earned"], item["earned"])
                if key in independently:
                    subset = rows.copy()
                    j = independently[key]
                    subset[j] = replace(rows[j], prediction=None)
                    self.assertLess(grade(subset, witness)["checks"][key]["earned"], item["earned"])
        self.assertEqual(grade(rows, witness, integrity=False)["score"], 0)


if __name__ == "__main__":
    unittest.main()
