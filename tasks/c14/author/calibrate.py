"""Replay authored controls through the same sealed office and verifier."""

from argparse import ArgumentParser
from pathlib import Path
import shutil
import time

from .evaluate import evaluate
from ..common import ROOT, load, sha_file, signature, write_json
from ..controller import Office
from ..engine import IMAGE, Worker, system_disk


def replay(case, run, pdk, mode, *, image=IMAGE):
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
    tick_reference = {}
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


def official_seal(case, control, tests, output):
    observations = load(control / "private-observations.json")
    score = load(control / "score.json")
    receipts = load(control / "control-receipt.json")
    verification = load(tests)
    assert len(receipts["stages"]) == 6 and all(x["accepted"] for x in receipts["stages"])
    assert observations["compile_ok"] and not observations["integrity_violations"]
    assert set(score["points"]) == {item for groups in score_groups() for item in groups}
    assert verification["protocol_tests_ok"] and verification["native_fixture_ok"]
    assert observations.get("gls_trials") and any(t["pass"] for t in observations["gls_trials"])
    assert observations["formal"] and all(r["passed"] for r in observations["formal"].values())
    assert score["total"] >= 88
    write_json(output, {"accepted": True, "case_sha256": sha_file(case / "case.json"),
               "score_sha256": sha_file(control / "score.json"), "tests_sha256": sha_file(tests),
               "build_sha256": sha_file(case / "BUILD_PROVENANCE.sha256"),
               "code_sha256": signature({p.relative_to(ROOT).as_posix(): sha_file(p)
                                         for p in sorted(ROOT.rglob("*.py"))})})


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
    seal = sp.add_parser("seal")
    seal.add_argument("control", type=Path)
    seal.add_argument("tests", type=Path)
    seal.add_argument("output", type=Path)
    args = ap.parse_args()
    case, pdk = system_disk(args.case), system_disk(args.pdk)
    if args.action == "control":
        replay(case, system_disk(args.output), pdk, args.mode)
    else:
        official_seal(case, args.control, args.tests, args.output)


if __name__ == "__main__":
    main()
