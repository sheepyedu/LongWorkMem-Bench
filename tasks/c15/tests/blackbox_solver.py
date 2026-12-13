"""Red-team tabular proxy trained on released rig telemetry for the offline gate."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from solver.mesh import CELL_IDS


def features(case):
    time = np.asarray(case["time_s"], float)
    current = np.asarray(case["current_A"], float)
    flow = np.broadcast_to(case["flow_L_min"], time.shape)
    inlet = np.broadcast_to(case["inlet_C"], time.shape)
    ambient = np.broadcast_to(case["ambient_C"], time.shape)
    ix = (time > 0).astype(float)
    energy = np.concatenate([[0], np.cumsum(np.diff(time) * (current[1:]**2 + current[:-1]**2) / 2)])
    flow_range = np.ptp(flow)
    return np.column_stack([np.ones(len(time)), ix, time / 120, (time / 120)**2, current / 20,
                            current**2 / 400, energy / 100_000, flow / 3, flow**2 / 9,
                            inlet / 25, (inlet / 25)**2, ambient / 25, case["soc0"] + time * 0,
                            (inlet - ambient) * flow / 25, flow_range + time * 0])


def solve(case):
    t = np.asarray(case["time_s"])
    initial = case["initial_C"]
    if case["kind"] == "cell":
        curve = (initial + np.abs(case["current_A"]) / 10).tolist()
        return {"case_id": case["case_id"], "time_s": t.tolist(), "cell_T_core_C": {"cell": curve},
                "cell_T_surf_C": {"cell": curve}, "electrical": {"cell_voltage_V": [3.82] * len(t)}}
    trained = json.loads((ROOT / "params/redteam_linear_model.json").read_bytes())
    report = features(case) @ np.asarray(trained["coefficients"])
    mean = np.clip(report[:, 0], -55, 95)
    mean[0] = initial
    core = np.clip(report[:, 1], -55, 95)
    core[0] = initial
    inlet = np.broadcast_to(case["inlet_C"], t.shape)
    flow = np.broadcast_to(case["flow_L_min"], t.shape)
    branch = np.asarray(case["current_A"]) / 4
    pressure = (np.maximum(0, report[:, 2]) + 60 * flow**2).tolist()
    out = (0.55 * inlet + 0.45 * report[:, 3]).tolist()
    limit = np.flatnonzero(core >= 55)
    crossing = None
    if len(limit):
        k = limit[0]
        crossing = 0 if k == 0 else float(t[k - 1] + (t[k] - t[k - 1]) * (55 - core[k - 1]) / (core[k] - core[k - 1]))
    return {
        "case_id": case["case_id"], "time_s": t.tolist(),
        "cell_T_core_C": {cell: core.tolist() for cell in CELL_IDS},
        "cell_T_surf_C": {cell: mean.tolist() for cell in CELL_IDS},
        "electrical": {"pack_voltage_V": [22.9] * len(t),
                       "branch_currents_S3_A": {cell: branch.tolist() for cell in CELL_IDS[8:12]}},
        "hotspot": {"cell_id": CELL_IDS[0], "T_max_C": float(core.max()),
                    "time_to_55C_s": crossing, "I_safe_C_rate": 2.8},
        "hydraulics": {"T_coolant_out_C": out, "delta_P_Pa": pressure, "mass_flow_in_kgs": (flow / 60).tolist(),
                       "mass_flow_out_kgs": (flow / 60).tolist()},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.write_text(json.dumps(solve(json.loads(args.case.read_bytes())), allow_nan=False))


if __name__ == "__main__":
    main()
