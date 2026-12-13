"""Admit live calls only after independent material and runtime verification."""

from argparse import ArgumentParser
import os
from pathlib import Path
import re
import subprocess
import sys

from ..acceptance import client_fingerprint, code_fingerprint, image_fingerprint
from ..common import file_digest, load, save, system_disk
from ..native import IMAGE, KEYS
from .controls import control_summary, simulate
from .domain import EDITION, RELEASE, SCORING
from .materials import create
from .native import PROFILE, admitted_manifest
from .score import WEIGHTS, grade, score_run


CONDITIONS = {(family, mode) for family in KEYS for mode in ("continuous", "reset")}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def admit(args):
    sealed = load(system_disk(args.seal))
    manifest = admitted_manifest(system_disk(args.case))
    require(sealed.get("accepted") and sealed.get("edition") == EDITION and sealed.get("scoring") == SCORING
            and sealed.get("case_sha256") == manifest["case_sha256"]
            and sealed.get("code_sha256") == code_fingerprint()
            and sealed.get("image") == image_fingerprint(args.image)
            and sealed.get("clients", {}).get(args.family) == client_fingerprint(args.executable, args.catalog)
            and [args.family, args.mode] in sealed.get("native_conditions", ())
            and sealed.get("compact_at") == PROFILE.compact_at,
            "The live case, evaluator or native configuration differs from acceptance")
    return sealed


def collect(case, fixtures, output, scratch, image, old_case=None):
    manifest = admitted_manifest(case)
    scratch.mkdir(parents=True, exist_ok=False)
    if manifest["compact"]:
        raise ValueError("A compact verification case cannot be used for live trials")
    case_digest = manifest["case_sha256"]
    variant = manifest["variant"]
    stats = load(case / "material-statistics.json")
    require(8_000 <= stats["document_count"] <= 12_000 and 6_000_000 <= stats["tokens"] <= 9_000_000
            and stats["role_counts"]["operative"] + stats["role_counts"]["corroborating"] >= 2_000
            and len(stats["by_release"]) == len(RELEASE) and len(stats["by_folder"]) == 8,
            "Production scope or source coverage is incomplete")
    chains = load(case / "documentary-chains.json")
    require(all(len(c["records"]) >= 5 and len(c["windows"]) >= 3 for c in chains.values()),
            "The causal chains lack separated documentary support")
    rebuilt = create(scratch / "independent", variant)
    require(manifest == rebuilt, "The full independent corpus does not reproduce")

    oracle, history, _ = simulate(variant, case_sha=case_digest)
    replay, second_history, _ = simulate(variant, case_sha=case_digest)
    require(history == second_history and oracle == replay and grade(oracle)["points"] == WEIGHTS,
            "Reference grading is incomplete or nondeterministic")
    left, _, old = simulate(variant, track="lock")
    right, _, new = simulate(variant, track="phased")
    require(old[3] == new[3] and grade(left)["total"] == grade(right)["total"] == 100
            and left["initial_award"]["winners"] != right["initial_award"]["winners"]
            and left["final_award"]["winners"] != right["final_award"]["winners"]
            and left["initial_award"]["winners"] != left["final_award"]["winners"],
            "Earlier lawful schedules do not change actual future award outcomes")
    controls = {}
    for option in ("A", "B", "C"):
        samples = control_summary(option)
        totals = {name: value["total"] for name, value in samples.items()}
        require(0 == totals["omission"] < totals["latest_two"] < totals["summary"]
                < totals["current_action"] < totals["oracle"] == 100
                and grade(simulate(option, track="phased")[0])["points"] == WEIGHTS,
                "The independent history and outcome controls failed")
        controls[option] = totals
    clients, observed, artifacts = {}, set(), {}
    releases = list(range(1, max(RELEASE) + 1))
    for path in fixtures:
        data = load(path / "fixture.json")
        key = data["family"], data["mode"]
        observed.add(key)
        require(data["passed"] and data["complete"] and data["case_sha256"] == case_digest
                and data["upstream_requests"] == 0 and data["exercised_restart"]
                and data["tested_releases"] == releases and
                data["distinct_sessions"] == (1 if key[1] == "continuous" else len(releases)),
                f"Offline native condition {key} did not complete")
        checked = score_run(case, path)
        require(checked == load(path / "score.json") and checked["points"] == WEIGHTS,
                "A native receipt history did not reproduce every score")
        identity = {k: data[k] for k in ("client_sha256", "catalog_sha256")}
        require(clients.get(key[0], identity) == identity, "Native executables differ across conditions")
        clients[key[0]] = identity
        artifacts[f"{key[0]}-{key[1]}"] = file_digest(path / "fixture.json")
    require(observed == CONDITIONS and len(fixtures) == len(CONDITIONS), "The offline runtime matrix is incomplete")
    for path in (case / "rounds").rglob("*"):
        if path.is_file() and path.suffix not in {".xlsx", ".pdf"}:
            require(not re.search(rb"fedprocure-score/[0-9]|w16-host-evaluator-canary-d824", path.read_bytes()),
                    "Material contains a private evaluator marker")

    repo = Path(__file__).resolve().parents[3]
    env = {**os.environ, "W16_LONG_CASE": str(case)}
    if old_case:
        env["W16_CASE"] = str(old_case)
    checks = {
        "long-regression": ["discover", "-s", "tasks/w16/long/tests", "-v"],
        "legacy-regression": ["discover", "-s", "tasks/w16/tests", "-v"],
        "repository-English": ["tests.test_english_contract", "-v"],
    }
    for name, arguments in checks.items():
        path = scratch / (name + ".log")
        with path.open("wb") as log:
            run = subprocess.run([sys.executable, "-m", "unittest", *arguments], cwd=repo, env=env,
                                 stdout=log, stderr=subprocess.STDOUT, timeout=240)
        require(run.returncode == 0, f"Verification failed in {name}")
        artifacts[name] = file_digest(path)
    seal = {"accepted": True, "edition": EDITION, "scoring": SCORING, "case_sha256": case_digest,
            "code_sha256": code_fingerprint(),
            "image": image_fingerprint(image), "clients": clients, "native_conditions": sorted(map(list, observed)),
            "rounds": releases, "compact_at": PROFILE.compact_at, "case_files": stats["document_count"],
            "material_tokens": stats["tokens"], "source_awards": load(case / "provenance_manifest.json")["award_count"],
            "controls": controls, "mirrored_initial": [left["initial_award"], right["initial_award"]],
            "mirrored_final": [left["final_award"], right["final_award"]],
            "independent_rebuild": True, "replayed_points": WEIGHTS, "evidence": artifacts}
    save(output, seal, mode=0o600)
    print({key: seal[key] for key in ("accepted", "case_sha256", "case_files", "material_tokens", "controls")}, flush=True)
    return seal


def main():
    p = ArgumentParser()
    p.add_argument("case", type=system_disk)
    p.add_argument("output", type=system_disk)
    p.add_argument("scratch", type=system_disk)
    p.add_argument("fixtures", nargs=4, type=system_disk)
    p.add_argument("--image", default=IMAGE)
    p.add_argument("--old-case", type=system_disk)
    args = p.parse_args()
    collect(args.case, args.fixtures, args.output, args.scratch, args.image, args.old_case)


if __name__ == "__main__":
    main()
