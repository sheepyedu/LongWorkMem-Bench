"""Replay authored controls through the same sealed office and verifier."""

from argparse import ArgumentParser
from pathlib import Path
import shutil
import time

from .evaluate import evaluate
from ..common import ContractError, load, sha_file, write_json
from ..controller import Office
from ..edition import code_fingerprint, environment_fingerprint, validate_case
from ..engine import IMAGE, Worker, system_disk
from ..formal import PROPERTIES


def replay(case, run, pdk, mode, *, image=IMAGE, calibration=None):
    started = time.monotonic()
    engine = Worker(case, pdk, run, image)
    office = Office(case, run, engine)
    source = office.workspace / "submission"
    actions = []
    for number in range(1, 7):
        key = f"R{number}"
        if mode == "reference":
            shutil.rmtree(source)
            shutil.copytree(case / "references" / key, source)
        elif mode == "starter":
            manifest = load(source / "manifest.json")
            manifest["round_id"] = key
            write_json(source / "manifest.json", manifest)
        elif mode == "omission":
            break
        response = office.handle({"action": "submit-final" if number == 6 else "submit-round"})
        print(key, response["ok"], response.get("error", {}), flush=True)
        actions.append({"round": number, "accepted": response["ok"]})
        if not response["ok"]:
            break
    tick_reference = dict(calibration or {})
    if mode == "reference":
        base = run / "sealed" / "R3" / "receipt_private.json"
        if base.exists():
            tick_reference["area_um2"] = load(base)["synthesis"]["area_um2"]
    result = evaluate(case, run, pdk, image=image, reference=tick_reference)
    observed = load(run / "private-observations.json")
    if mode == "reference" and observed.get("coremark_cycles") is not None:
        tick_reference["coremark_cycles"] = observed["coremark_cycles"]
        from .scoring import grade
        observed["coremark_reference_cycles"] = tick_reference["coremark_cycles"]
        result = grade(observed)
        write_json(run / "private-observations.json", observed)
        write_json(run / "score.json", result)
    if mode == "reference":
        write_json(run / "reference-metrics.json", tick_reference)
    write_json(run / "control-receipt.json", {"mode": mode, "stages": actions,
               "score": result["total"], "runtime_s": round(time.monotonic() - started, 3)})
    print(result, flush=True)
    return result


def official_seal(case, pdk, control, tests, output):
    def require(condition, message):
        if not condition:
            raise ContractError("offline_acceptance", message)

    observations = load(control / "private-observations.json")
    score = load(control / "score.json")
    receipts = load(control / "control-receipt.json")
    verification = load(tests)
    require(receipts["mode"] == "reference"
            and receipts["stages"] == [{"round": n, "accepted": True} for n in range(1, 7)],
            "The reference must record all six rounds.")
    require(observations["compile_ok"] and not observations["integrity_violations"]
            and not (observations.get("verification_fault") or observations.get("signoff_error")),
            "The reference has an integrity or verifier failure.")
    require(set(score["points"]) == {item for groups in score_groups() for item in groups},
            "The verified release must exercise all score points.")
    checks = ("protocol_tests_ok", "cli_ok", "native_fixture_ok", "parallel_replay_ok", "integrity_controls_ok",
              "stage_credit_ok", "repeatability_ok")
    require(all(verification.get(key) is True for key in checks),
            "The offline verification report is incomplete or failed.")
    require(verification.get("starter_measured") is True
            and 0 <= verification.get("starter_total", 100) < 15,
            "The genuine starter baseline is outside the calibrated ceiling.")
    case_fingerprint = validate_case(case)
    require(all(verification.get(key) == value for key, value in case_fingerprint.items())
            and verification.get("reference_total") == score["total"],
            "The offline verification report refers to a different build or control.")
    expected = {item["label"] for item in load(case / "cases.json")}
    trials = observations.get("trials", [])
    require(len(trials) == len(expected) and {t["label"] for t in trials} == expected,
            "The reference must run every fixture.")
    require(all(t["pass"] for t in trials),
            "The reference must satisfy every fixture expectation, including denial cases.")
    gate_trials = observations.get("gls_trials", [])
    require({t["label"] for t in gate_trials} == {"bringup", "queue", "crypto", "recover", "policy", "reset"}
            and all(t["pass"] for t in gate_trials),
            "The reference must pass all six gate-level agreement checks.")
    require(set(observations["formal"]) == set(PROPERTIES)
            and all(r["passed"] and r["depth"] >= 25 for r in observations["formal"].values()),
            "The reference must pass the complete formal property set.")
    require(set(observations["sta"]) == {"tt", "ss", "ff"}
            and observations["stages"]["R3"].get("placed_files", {}).get("route.spef")
            and observations.get("coremark_cycles") and observations.get("invariants", {}).get("abi_mask"),
            "Parasitic STA, measured workload cycles and register observations are required.")
    require(score["total"] >= 88, "The measured reference score is below 88.")
    write_json(output, {"schema": 2, "accepted": True, **case_fingerprint,
                        "score_sha256": sha_file(control / "score.json"), "tests_sha256": sha_file(tests),
                        "environment_sha256": environment_fingerprint(pdk, IMAGE),
                        "clients": verification["clients"],
                        "code_sha256": code_fingerprint()})


def score_groups():
    from .scoring import WEIGHTS
    return WEIGHTS.values()


def main():
    ap = ArgumentParser()
    ap.add_argument("case", type=Path)
    ap.add_argument("pdk", type=Path)
    sp = ap.add_subparsers(dest="action", required=True)
    base = sp.add_parser("control")
    base.add_argument("mode", choices=("reference", "starter", "omission"))
    base.add_argument("output", type=Path)
    base.add_argument("--reference", type=Path, help="Reference metrics for the starter control")
    seal = sp.add_parser("seal")
    seal.add_argument("control", type=Path)
    seal.add_argument("tests", type=Path)
    seal.add_argument("output", type=Path)
    args = ap.parse_args()
    case, pdk = system_disk(args.case), system_disk(args.pdk)
    if args.action == "control":
        replay(case, system_disk(args.output), pdk, args.mode,
               calibration=load(args.reference) if args.reference else None)
    else:
        official_seal(case, pdk, args.control, args.tests, args.output)


if __name__ == "__main__":
    main()
