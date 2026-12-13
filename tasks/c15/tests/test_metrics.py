from dataclasses import replace
import unittest

import numpy as np

from tasks.c15.host.metrics import CELL_IDS, CURRENT_IDS, decode, fraction, Prediction
from tasks.c15.host.runtime import parse_json
from tasks.c15.host.scoring import grade, Trial, WEIGHTS


def packed(points=5):
    time = np.linspace(0, 240, points)
    core = {name: (25 + np.sin(time / 100) + 0.2 * i).tolist() for i, name in enumerate(CELL_IDS)}
    surface = {name: (np.asarray(values) - 0.3).tolist() for name, values in core.items()}
    return {
        "case_id": "PT-example", "time_s": time.tolist(),
        "cell_T_core_C": core, "cell_T_surf_C": surface,
        "hotspot": {"cell_id": CELL_IDS[-1], "T_max_C": max(core[CELL_IDS[-1]]),
                    "time_to_55C_s": None, "I_safe_C_rate": 3.2},
        "hydraulics": {"T_coolant_out_C": [26.0] * points, "delta_P_Pa": 920.0,
                       "mass_flow_in_kgs": 0.04, "mass_flow_out_kgs": 0.04},
        "electrical": {"pack_voltage_V": [21.0] * points,
                       "branch_currents_S3_A": {key: [2.0] * points for key in CURRENT_IDS}},
        "inferred_params": {"R_contact_delam_m2KW": 0.0018, "R_contact_base_m2KW": 0.00048,
                            "k_radial_WmK": 0.92, "channel_friction_factor": 1.12},
    }


class Grading(unittest.TestCase):
    def test_json_rejects_overflow_nonfinite_and_duplicate_fields(self):
        for raw in (b'{"number":1e309}', b'{"number":NaN}', b'{"number":1,"number":2}'):
            with self.assertRaises(ValueError):
                parse_json(raw)
        self.assertEqual(parse_json(b'{"number":1.5}'), {"number": 1.5})

    def test_smooth_points_and_incomplete_result(self):
        for error, credit in [(0, 1), (1, 1), (1.5, 0.75), (2, 0.5), (3, 0.25), (4, 0)]:
            self.assertAlmostEqual(fraction(error, (1, 2, 4)), credit)
        with self.assertRaises(ValueError):
            fraction(1, (0, 0, 1))
        self.assertEqual(fraction(float("inf"), (1, 2, 4)), 0.0)
        result = grade([], {"sealed": [1, 0, 1, 0, 0]})
        self.assertEqual(result["score"], 1.6)
        self.assertEqual(result["terminal"], "stage-credit-only")
        self.assertEqual(grade([], {"sealed": [1] * 5}, integrity=False)["score"], 0)

    def test_all_28_points_can_be_earned_and_require_evidence(self):
        time = np.linspace(0, 240, 5)
        packed_trial = decode({"case_id": "PT-example", "kind": "pack", "time_s": time.tolist()}, packed())
        core = np.array([[25.0], [25.4], [26.5], [27.5], [26.8]])
        single = Prediction("lab", time, core, core - 0.3, np.ones(5) * 3.6)
        trials = [Trial(("m50", "hg2"), single, single)]
        tags = ("nominal", "entropy", "cold", "fast", "flow", "aged", "hill", "corrected", "inverse",
                "safety", "physics", "fault")
        trials.append(Trial(tags, packed_trial, packed_trial, energy=0.001, mass=0.001, interface=0.002))
        witness = {"sealed": [1] * 5, "drift_reconstruction": 1, "hypotheses": [1] * 2,
                   "ecn19": [1] * 2, "ecn27": [1] * 2, "constraints": [1] * 6, "historic_regression": 0,
                   "refinement_drift": 0.02, "mesh": [1] * 3, "speed_ratio": 6,
                   "repeat_error": 0, "rig_efficiency": 1}
        result = grade(trials, witness)
        self.assertEqual(set(result["checks"]), set(WEIGHTS))
        self.assertEqual(len(WEIGHTS), 28)
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["groups"], dict(S1=22.0, S2=34.0, S3=24.0, S4=12.0, S5=8.0))
        for name, item in result["checks"].items():
            self.assertEqual(item["earned"], WEIGHTS[name])
        zero = grade([replace(a, prediction=None) for a in trials], {})
        self.assertEqual(zero["score"], 0.0)
        self.assertTrue(all(item["earned"] == 0 for item in zero["checks"].values()))
        split = grade([trials[1], replace(trials[1], prediction=None)], {})
        self.assertEqual(split["checks"]["B1"]["earned"], 3.0)

    def test_alias_formats_and_monotone_time_alignment(self):
        target = {"case_id": "PT-example", "kind": "pack", "time_s": [0, 60, 120, 180, 240]}
        a = packed(5)
        b = packed(5)
        for key in ("delta_P_Pa", "mass_flow_in_kgs", "mass_flow_out_kgs"):
            b["hydraulics"][key] = [a["hydraulics"][key]] * 5
        for key in ("cell_T_core_C", "cell_T_surf_C"):
            b[key] = dict(reversed(list(b[key].items())))
        one, two = (decode(target, payload) for payload in (a, b))
        np.testing.assert_array_equal(one.temperature, two.temperature)
        np.testing.assert_array_equal(one.pressure, two.pressure)
        np.testing.assert_array_equal(one.mass_out, two.mass_out)
        dense = decode(target, packed(9))
        np.testing.assert_array_equal(dense.core, two.core)

    def test_no_silent_fabricated_hotspot_or_corrupt_values(self):
        target = {"case_id": "PT-example", "kind": "pack", "time_s": [0, 60, 120, 180, 240]}
        for change in (lambda p: p["time_s"].__setitem__(1, -1),
                       lambda p: p["cell_T_core_C"][CELL_IDS[0]].__setitem__(0, float("nan")),
                       lambda p: p["cell_T_core_C"][CELL_IDS[0]].__setitem__(0, 10**400),
                       lambda p: p["cell_T_core_C"][CELL_IDS[0]].__setitem__(0, True),
                       lambda p: p.__setitem__("inferred_params", []),
                       lambda p: p["hotspot"].__setitem__("T_max_C", 53.0),
                       lambda p: p["hotspot"].__setitem__("time_to_55C_s", 12.0)):
            item = packed()
            change(item)
            with self.assertRaises(ValueError):
                decode(target, item)
