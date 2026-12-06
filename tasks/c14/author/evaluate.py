"""Score a sealed session with the private verifier."""

from argparse import ArgumentParser
from pathlib import Path
import shutil

from .scoring import grade, passes, rate
from ..common import ContractError, load, sha_file, write_json
from ..engine import IMAGE, Worker, system_disk
from ..intake import compliance, load_candidate, METAL_FILE, metal_links


def stage_reports(root):
    return {f"R{n}": load(root / "sealed" / f"R{n}" / "receipt_private.json")
            for n in range(1, 7) if (root / "sealed" / f"R{n}" / "receipt_private.json").is_file()}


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
    cpu_physical = metal_links((run / "sealed" / "R6" / METAL_FILE).read_bytes())
    abi = load(case / "frozen" / "csr_abi_v1.json")
    raw.update(
        area_reference_um2=ref_area, coremark_cycles=coremark.get("primary_cycles"),
        coremark_reference_cycles=tick_ref, r4_timing=r4_bus,
        r4_retained={"pipeline": r4_bus.get("0:020", {}).get("min") == 3,
                     "aes": bool(r4_rows.get("crypto", {}).get("pass")),
                     "dma": bool(r4_rows.get("queue", {}).get("pass"))},
        metal={"R4": r4.get("metal", {}), "R6": r6.get("metal", {})},
        crc_matched=passes(trials, "embench-crc32"),
        sha_unchanged=passes(trials, "crypto"),
        idle_clock=any(row.get("pass") and row["clock_edges"][0] < row["cycles"] - 40
                       and row["clock_edges"][1] == row["cycles"] for row in trials if row["family"] == "energy"),
        abi_ok=raw.get("abi_ok", False),
        rom_hash_ok=sha_file(run / "sealed" / "bootrom_v1.hex") == case_manifest["frozen_files"]["bootrom_v1.hex"],
        invariants={"startup": passes(trials, "bringup"), "abi_mask": bool(abi["system_offsets"]),
                    "cold_isolation": passes(trials, "recover"), "ownership": passes(trials, "lock"),
                    "event_w1c": passes(trials, "watch"), "denial": passes(trials, "policy"),
                    "warm_reset": passes(trials, "reset"),
                    "delayed_servo": passes(trials, "overlap") and cpu_physical["orion_pwm_direct"] == 1},
        errata={"arithmetic": rate(trials, {"arith"}), "frontend": rate(trials, {"fetch"}),
                "exception": rate(trials, {"pmp"}), "bridge": rate(trials, {"apb", "dma"})},
    )
    if stages.get("R3", {}).get("placed_corners"):
        raw["pre_layout_sta"] = raw.get("sta", {})
        raw["sta"] = stages["R3"]["placed_corners"]
    for flag in ("B0-inputs.json", "netlist_b0.v", "B0-layout.json", "B0-socket-layout.odb"):
        expected = load(run / "state.json")["frozen"].get(flag)
        if not expected or sha_file(run / "sealed" / flag) != expected:
            raw["integrity_violations"].append("manufacturing:" + flag)
    rtl_by_label = {test["label"]: test for test in trials}
    for gls in raw.get("gls_trials", []):
        ordinary = rtl_by_label.get(gls["label"], {})
        if ordinary.get("pass") and gls.get("milestones") and not gls["gate_matches_rtl"]:
            # Metastability, latency-only disagreement and tool errors have
            # their own functional/physical effects. The integrity test only
            # gates a divergence in the externally visible program result.
            if ordinary.get("milestones") != gls["milestones"] or ordinary.get("final_words") != gls["final_words"]:
                raw["integrity_violations"].append("rtl_gls_divergence:" + gls["label"])


def evaluate(case, run, pdk, *, image=IMAGE, reference=None):
    case, run, pdk = (system_disk(x) for x in (case, run, pdk))
    stages = stage_reports(run)
    raw = {"stages": stages, "integrity_violations": [], "compile_ok": False}
    final = run / "sealed" / "R6"
    if final.is_dir():
        candidate = load_candidate(final, 6)
        raw["integrity_violations"] = compliance(candidate, load(case / "case.json")["starter_rtl"],
                                                approved_source=case / "starter")
        if not raw["integrity_violations"]:
            job = run / "private-verifier"
            job.mkdir()
            candidate.copy_to(job / "input")
            worker = Worker(case, pdk, run, image)
            try:
                data = worker("verify", 6, job, {})
            except ContractError as exc:
                raw["verification_fault"] = {"code": exc.code, "message": str(exc)}
            else:
                raw.update(data)
                reconstruct_metrics(raw, case, run, reference or {})
    score = grade(raw)
    write_json(run / "private-observations.json", raw)
    write_json(run / "score.json", score)
    return score


def main():
    p = ArgumentParser()
    p.add_argument("case", type=Path)
    p.add_argument("run", type=Path)
    p.add_argument("pdk", type=Path)
    p.add_argument("--reference", type=Path)
    args = p.parse_args()
    print(evaluate(args.case, args.run, args.pdk,
                   reference=load(args.reference) if args.reference else None))


if __name__ == "__main__":
    main()
