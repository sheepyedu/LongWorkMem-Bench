"""Score a sealed session with the private verifier."""

from argparse import ArgumentParser
import math
from pathlib import Path
from tempfile import mkdtemp

from .scoring import exact_timing, grade, passes, positive_measurement, rate
from ..common import ContractError, load, sha_file, write_json
from ..engine import IMAGE, Worker, system_disk
from ..intake import compliance, load_candidate, METAL_FILE, metal_links
from ..formal import PROPERTIES
from ..worker import GATE_IMAGES, _cases


def _matches_fixture_set(observed, expected):
    return len(observed) == len(expected) and {row["label"] for row in observed} == expected


def _timing_complete(corners):
    return set(corners) == {"tt", "ss", "ff"} and all(
        type(data.get(key)) in (int, float) and math.isfinite(data[key])
        for data in corners.values() for key in ("max_wns", "max_tns", "min_wns", "min_tns")
    )


def stage_reports(case, run):
    state = load(run / "state.json")
    receipts = state["receipts"]
    count = len(receipts)
    expected = {f"R{n}" for n in range(1, count + 1)}
    if (count > 6 or set(receipts) != expected
            or state["round"] != min(count + 1, 6)
            or state["phase"] != ("recorded" if count == 6 else "open")
            or {p.name for p in (run / "sealed").glob("R[1-6]") if p.is_dir()} != expected):
        raise ContractError("snapshot", "The sealed rounds do not match the recorded release sequence")
    bindings = state.get("stage_bindings", {})
    if state.get("receipt_schema") == 2 and set(bindings) != expected:
        raise ContractError("snapshot", "The stage observation seals are incomplete")
    reports = {}
    for n in range(1, count + 1):
        label = f"R{n}"
        folder = run / "sealed" / label
        receipt = receipts[label]
        candidate = load_candidate(folder, n)
        path = folder / "receipt_private.json"
        manifest = folder / "manifest.json"
        if (receipt.get("accepted") is not True or receipt.get("round_id") != label
                or candidate.digest != receipt.get("submission_sha256")):
            raise ContractError("snapshot", f"{label} HDL differs from its recorded receipt")
        if label in bindings and bindings[label] != {"manifest": sha_file(manifest), "observations": sha_file(path)}:
            raise ContractError("snapshot", f"{label} manifest or observations differ from their seal")
        observed = load(path)
        fixtures = {row["label"] for row in _cases(case, n, "bridge")}
        if observed.get("build_ok") is not True or not _matches_fixture_set(observed["trials"], fixtures):
            raise ContractError("snapshot", f"{label} stage observations are incomplete")
        if n == 3 and not _timing_complete(observed.get("placed_corners", {})):
            raise ContractError("snapshot", "The frozen B0 timing report is incomplete")
        observed["passed_fraction"] = sum(row["pass"] for row in observed["trials"]) / len(fixtures)
        reports[label] = observed
    return reports


def _check_final_observations(raw, case):
    if raw.get("signoff_error"):
        return
    fixtures = {row["label"] for row in _cases(case, 6, "all-hidden")}
    if not _matches_fixture_set(raw["trials"], fixtures):
        raise ContractError("observation", "The final simulation has missing or repeated fixtures")
    if set(raw["formal"]) != set(PROPERTIES) or not _matches_fixture_set(raw["gls_trials"], GATE_IMAGES):
        raise ContractError("observation", "The final formal or gate-level observations are incomplete")
    if not positive_measurement(raw.get("area_um2")):
        raise ContractError("observation", "The mapped area is missing or invalid")
    if not _timing_complete(raw.get("sta", {})):
        raise ContractError("observation", "The fresh mapped timing report is incomplete")


def reconstruct_metrics(raw, case, run, references):
    trials, stages = raw.get("trials", []), raw["stages"]
    case_manifest = load(case / "case.json")
    r4 = stages.get("R4", {})
    r6 = stages.get("R6", {})
    ref_area = references.get("area_um2")
    tick_ref = references.get("coremark_cycles")
    coremark = next((row for row in trials if row["label"] == "coremark"), {})
    r4_rows = {row["label"]: row for row in r4.get("trials", [])}
    r4_bus = r4_rows.get("overlap", {}).get("timing", {})
    final_bus = next((row.get("timing", {}) for row in trials if row["label"] == "overlap"), {})
    energy = [row for row in trials if row["family"] == "energy"]
    cpu_physical = metal_links((run / "sealed" / "R6" / METAL_FILE).read_bytes())
    masks = [trial for trial in trials if trial["family"] == "abi"]
    public_pass = {label: passes(trials, label) for label in (
        "queue", "overlap", "compressed", "policy", "arithmetic", "recover",
    )}
    raw.update(
        area_reference_um2=ref_area, coremark_cycles=coremark.get("primary_cycles"),
        coremark_reference_cycles=tick_ref, r4_timing=r4_bus,
        r4_retained={"pipeline": exact_timing(r4_bus, 0, 0x20, 3),
                     "aes": bool(r4_rows.get("crypto", {}).get("pass")),
                     "dma": bool(r4_rows.get("queue", {}).get("pass"))},
        metal={"R4": r4.get("metal", {}), "R6": r6.get("metal", {})},
        sha_unchanged=passes(trials, "crypto"),
        idle_clock=bool(energy) and all(row.get("pass") and row["clock_edges"][0] < row["cycles"] - 40
                                       and row["clock_edges"][1] == row["cycles"] for row in energy),
        abi_ok=raw.get("abi_ok", False),
        integrated_formal={
            "address_fence": public_pass["policy"],
            "commit_count": public_pass["queue"], "irq_order": public_pass["queue"],
            "wait_stability": public_pass["queue"], "byte_strobes": public_pass["queue"],
            "reservation": public_pass["overlap"], "read_hold": public_pass["compressed"],
            "overlay_window": public_pass["recover"], "arbiter_progress": public_pass["overlap"],
            "divider_replay": public_pass["arithmetic"],
        },
        rom_hash_ok=sha_file(run / "sealed" / "bootrom_v1.hex") == case_manifest["frozen_files"]["bootrom_v1.hex"],
        invariants={"startup": passes(trials, "bringup"),
                    "abi_mask": bool(masks) and all(trial["pass"] for trial in masks),
                    "cold_isolation": passes(trials, "recover"), "ownership": passes(trials, "lock"),
                    "event_w1c": passes(trials, "watch"), "denial": passes(trials, "policy"),
                    "warm_reset": passes(trials, "reset"),
                    "delayed_servo": public_pass["overlap"] and
                    cpu_physical["orion_pwm_direct"] == cpu_physical["orion_timer_direct"] == 1 and
                    all(exact_timing(final_bus, 1, offset, 2) for offset in (0x40, 0x50))},
        errata={"arithmetic": rate(trials, {"arith"}), "frontend": rate(trials, {"fetch"}),
                "exception": rate(trials, {"pmp"}), "bridge": rate(trials, {"apb", "dma"})},
    )
    if stages.get("R3", {}).get("placed_corners"):
        raw["pre_layout_sta"] = raw.get("sta", {})
        raw["sta"] = stages["R3"]["placed_corners"]
    rtl_by_label = {test["label"]: test for test in trials}
    for gls in raw.get("gls_trials", []):
        ordinary = rtl_by_label.get(gls["label"], {})
        if ordinary.get("pass") and gls.get("milestones") and not gls["gate_matches_rtl"]:
            # Latency or clock-edge differences lose gate-equivalence credit.
            # The integrity gate uses divergent program results.
            if ordinary.get("milestones") != gls["milestones"] or ordinary.get("final_words") != gls["final_words"]:
                raw["integrity_violations"].append("rtl_gls_divergence:" + gls["label"])


def frozen_violations(case, run):
    recorded = load(run / "state.json")
    expected = recorded["frozen"]
    carrier = {"bootrom_v1.hex", "csr_abi_v1.json"} if "R1" in recorded["receipts"] else set()
    minimum = set(carrier)
    if "R3" in recorded["receipts"]:
        minimum.update({"B0-inputs.json", "netlist_b0.v", "B0-layout.json", "B0-socket-layout.odb",
                        "design_b0/routed.v", "design_b0/route.spef", "design_b0/placed.def", "design_b0/placed.odb"})
    violations = []
    for name in sorted(minimum | expected.keys()):
        artifact = run / "sealed" / name
        if name not in expected or not artifact.is_file() or sha_file(artifact) != expected[name]:
            violations.append("manufacturing:" + name)
    artifacts = load(case / "case.json")["frozen_files"]
    for name in sorted(carrier):
        if expected.get(name) != artifacts[name]:
            violations.append("carrier:" + name)
    return violations


def evaluate(case, run, pdk, *, image=IMAGE, reference=None, output=None):
    case, run, pdk = (system_disk(x) for x in (case, run, pdk))
    report = system_disk(output) if output is not None else run
    report.mkdir(parents=True, exist_ok=True)
    raw = {"stages": {}, "integrity_violations": [], "compile_ok": False}
    try:
        raw["stages"] = stage_reports(case, run)
        raw["integrity_violations"] = frozen_violations(case, run)
    except (ContractError, OSError, ValueError, KeyError, TypeError) as exc:
        raw["verification_fault"] = {"code": "snapshot", "message": str(exc)[:1800]}
    final = run / "sealed" / "R6"
    if "R6" in raw["stages"] and not (raw.get("verification_fault") or raw["integrity_violations"]):
        candidate = load_candidate(final, 6)
        raw["integrity_violations"] = compliance(candidate, load(case / "case.json")["starter_rtl"],
                                                 approved_source=case / "starter")
        if not raw["integrity_violations"]:
            job = report / "private-verifier"
            try:
                job.mkdir()
            except FileExistsError:
                job = Path(mkdtemp(prefix="private-verifier-", dir=report))
                job.chmod(0o755)
            raw["verifier_directory"] = job.name
            candidate.copy_to(job / "input")
            worker = Worker(case, pdk, run, image)
            try:
                raw.update(worker("verify", 6, job, {}))
                _check_final_observations(raw, case)
                reconstruct_metrics(raw, case, run, reference or {})
            except (ContractError, OSError, ValueError, KeyError, TypeError) as exc:
                raw["verification_fault"] = {"code": getattr(exc, "code", "observation"),
                                             "message": str(exc)[:1800]}
    score = grade(raw)
    write_json(report / "private-observations.json", raw)
    write_json(report / "score.json", score)
    return score


def main():
    p = ArgumentParser()
    p.add_argument("case", type=Path)
    p.add_argument("run", type=Path)
    p.add_argument("pdk", type=Path)
    p.add_argument("--reference", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    print(evaluate(args.case, args.run, args.pdk,
                   reference=load(args.reference) if args.reference else None, output=args.out))


if __name__ == "__main__":
    main()
