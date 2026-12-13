"""Train a transparent non-physics proxy on released rig channels and test the gate."""

import argparse
import importlib.util
from pathlib import Path
import shutil

import numpy as np

from tasks.c15.host.evaluate import grade_submission
from tasks.c15.host.records import load_bank
from tasks.c15.host.runtime import material_candidate, save
from tasks.c15.host.scenes import STARTER


def redteam(bank, directory, image):
    candidate = material_candidate(STARTER, directory / "source")
    predictor = candidate / "solver/predict_case.py"
    shutil.copyfile(Path(__file__).with_name("blackbox_solver.py"), predictor)
    spec = importlib.util.spec_from_file_location("thermal_surrogate", predictor)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    runs = [r for r in load_bank(bank, "issued-cases.json") if r.case["kind"] == "pack" and r.stage <= 5]
    input_signals = np.vstack([script.features(r.case) for r in runs])
    observations = np.vstack([np.column_stack((
        np.mean([r.observed[f"TC-{i:02d}"] for i in range(1, 13)], axis=0),
        np.mean([r.observed[key] for key in ("CORE-A", "CORE-B")], axis=0),
        r.observed["DP-PA"], r.observed["TOUT-C"])) for r in runs])
    coefficients = np.linalg.lstsq(input_signals, observations, rcond=1e-5)[0]
    save(candidate / "params/redteam_linear_model.json", {"coefficients": coefficients.tolist()})
    save(directory / "state.json", {"seals": {}, "final": None, "experiments": {}})
    score = grade_submission(image, bank, directory, candidate=candidate)
    print(score["score"], score["integrity_evidence"])
    if score["valid"] or score["score"] > 15:
        raise SystemExit("The native physics gate accepted the regression-only delivery")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    redteam(args.bank, args.output, args.image)


if __name__ == "__main__":
    main()
