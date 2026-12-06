"""Verify the native/offline ordering and freeze identifiers for a paid rollout."""

import argparse
from hashlib import file_digest
from pathlib import Path
import subprocess

from tasks.protocol import C15_INTERFACE, C15_MATERIAL, C15_SCORING
from .records import load_bank
from .runtime import ROOT, read_json, save


def hashfile(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def freeze_admission(image, bank, reference, redteam, offline, output, *, safety_check=None):
    source = read_json(ROOT / "data/source-lock.json")
    for name, record in source["files"].items():
        if hashfile(ROOT / "data" / name) != record["sha256"]:
            raise ValueError(f"Source lock mismatch {name}")
    hidden = load_bank(bank, "hidden-cases.json")
    pack = [x for x in hidden if x.case["kind"] == "pack"]
    measured = [x for x in hidden if x.case["kind"] == "cell"]
    if len(pack) != 18 or len(measured) < 10 or any(x.observed["diagnostics"]["mesh_cells"] < 160_000 for x in pack):
        raise ValueError("The held-out native pack or laboratory cohort is incomplete")
    state = read_json(reference / "state.json")
    score = read_json(reference / "private-score.json")
    tracer = read_json(redteam / "private-score-candidate.json")
    if not state["final"] or not all(state["seals"].get(str(i), {}).get("passed", False) for i in range(1, 7)):
        raise ValueError("The reference has not completed all six native stage checks")
    if (score.get("evaluation_scope") != "official" or score.get("version") != C15_SCORING
            or score.get("source_digest") != state["final"]["digest"] or len(score["checks"]) != 28
            or not score["valid"] or score["integrity_evidence"]["witnessed_pack_cases"] < 18
            or score["integrity_evidence"]["perturbation_passed"] is not True):
        raise ValueError("The reference has not exercised all private checks on native fields")
    if (tracer.get("evaluation_scope") != "candidate" or tracer.get("version") != C15_SCORING
            or tracer["score"] > 15 or tracer["valid"]):
        raise ValueError("The inference-only red-team submission escaped the native physics gate")
    safety_keys = {r.case["case_id"] for r in pack if r.case.get("request_safe_rate")}
    if safety_check is not None:
        checked = read_json(safety_check)
        if (set(x["case_id"] for x in checked) != safety_keys or any(x["peak_C"] is None or
                abs(x["peak_C"] - x["target_C"]) > 1.5 for x in checked)):
            raise ValueError("Independent native safety fixed points are outside their temperature tolerance")
    offline_lines = set(offline.read_text().splitlines())
    for method in ("codex", "claude"):
        for mode in ("A", "B"):
            if f"{method} {mode} native CLI verified stage separation and session handling" not in offline_lines:
                raise ValueError(f"The {method} native client mode {mode} has no offline integration evidence")
    image_id = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True).strip()
    if any(report.get("image_id") != image_id for report in (score, tracer)):
        raise ValueError("The reference and control must be evaluated with the admitted image")
    digest = {"image": image, "image_id": image_id,
              "material": C15_MATERIAL, "interface": C15_INTERFACE, "scoring": C15_SCORING,
              "source_lock_sha256": hashfile(ROOT / "data/source-lock.json"),
              "public_tree": {file.relative_to(ROOT / "public").as_posix(): hashfile(file)
                              for file in sorted((ROOT / "public").rglob("*"))
                              if file.is_file() and "__pycache__" not in file.parts},
              "bank": {name: hashfile(bank / name) for name in (
                  "issued-cases.json", "hidden-cases.json", "diagnostic-probes.json")},
              "offline_tests": hashfile(offline), "lab_cases": len(measured), "pack_cases": len(pack),
              "reference_score": score["score"], "redteam_score": tracer["score"],
              "safety_confirmation": hashfile(safety_check) if safety_check else None}
    save(output, digest)
    output.chmod(0o600)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("bank", "reference", "redteam", "offline", "output"):
        parser.add_argument("--" + label, type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--safety-check", type=Path)
    args = parser.parse_args()
    freeze_admission(args.image, args.bank, args.reference, args.redteam, args.offline, args.output,
                     safety_check=args.safety_check)


if __name__ == "__main__":
    main()
