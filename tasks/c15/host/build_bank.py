"""Freeze hidden native truth and the released, noisy rig observations."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
import shutil

from .metrics import decode
from .rates import apply_brackets, scan
from .records import Record, lab_records, observation
from .runtime import case_process, material_candidate, read_json, save
from .scenes import STARTER, hidden_pack, issued_cases, opaque, pack_case, reference_configuration


def freeze(image, out, workers=10, recover=False):
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    pack = hidden_pack()
    base = pack_case("probe-control", "Aurora", 29, 22, 3.8, 45, "pulse", 144, soc=.44)
    half = {**base, "case_id": opaque("hydraulic-check-sibling"), "flow_L_min": [1.9] * len(base["time_s"])}
    warm = {**base, "case_id": opaque("thermal-check-sibling"), "inlet_C": 32.0}
    probe_cases = [(1, n, c, ("probe",)) for n, c in (("base", base), ("half", half), ("warm", warm))]
    private = [(6, f"pack-{index:02d}", scene.case, scene.tags) for index, scene in enumerate(pack, 1)]
    issued = [(stage, label, case, ()) for stage, label, case in issued_cases()]
    candidate = out / "plant"
    if not candidate.exists():
        material_candidate(STARTER, candidate, reference_configuration(18, 6, exchange=2))
    stage_plant = out / "rig-plant"
    if not stage_plant.exists():
        material_candidate(STARTER, stage_plant, reference_configuration(10, 6, exchange=2))
    fault_plant = out / "fault-refinement-plant"
    if recover and not fault_plant.exists():
        material_candidate(STARTER, fault_plant, reference_configuration(18, 3, exchange=2))
    pressure_plant = out / "fault-projection-plant"
    if recover and not pressure_plant.exists():
        config = reference_configuration(18, 6, exchange=2)
        config["pack_cht_calibrated"].update(momentum_relaxation=.32, momentum_predictor=False,
                                            pressure_correctors=3, thermal_outer_correctors=6)
        material_candidate(STARTER, pressure_plant, config)

    def run(item, reference, issued=False):
        stage, label, case, tags = item
        completed = out / "native" / case["case_id"] / "output" / "prediction.json"
        if completed.exists():
            result = read_json(completed)
        else:
            work = out / "native" / case["case_id"]
            if work.exists():
                shutil.rmtree(work)
            refined = recover and "fault" in tags and min(case["flow_L_min"]) == 0
            projected = recover and "fault" in tags and max(case["flow_L_min"]) >= 6
            point = fault_plant if refined else pressure_plant if projected else reference
            stats = case_process(image, point, work, case, plant=True, timeout=1350, witness=False)
            if not stats.result:
                raise RuntimeError(f"{label}: {stats.error}. See {stats.folder / 'runtime.log'}")
            save(work / "duration.json", stats.elapsed)
            if refined:
                save(work / "numerics-selection.json", {"time_step_s": 3, "reason": "PIMPLE stability at a flow restart"})
            if projected:
                save(work / "numerics-selection.json", {"time_step_s": 6, "reason": "Under-relaxed pressure projection"})
            result = stats.result
        decode(case, result)
        measured = observation(case, result, historical=stage <= 2) if issued else result
        print(label, case["case_id"], "issued" if issued else ("diag", result["diagnostics"]["mesh_cells"],
              round(result["conservation"]["energy_residual_rel"], 6)), flush=True)
        return Record(label, stage, case, measured, tags)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        hidden_jobs = [pool.submit(run, item, candidate) for item in private]
        published = [pool.submit(run, item, stage_plant, True) for item in issued]
        probes = [pool.submit(run, item, stage_plant) for item in probe_cases]
        pack_records = [future.result() for future in hidden_jobs]
        issued_records = [future.result() for future in published]
        check_records = [future.result() for future in probes]
    rate_file = out / "safe-rates-sweep.json"
    safety = [r.case for r in pack_records if r.case.get("request_safe_rate")]
    if not rate_file.exists():
        save(rate_file, scan(image, stage_plant, out / "rate-runs", safety, workers))
    pack_records = apply_brackets(pack_records, read_json(rate_file))
    save(out / "hidden-cases.json", [asdict(record) for record in (*lab_records(True), *pack_records)])
    save(out / "issued-cases.json", [asdict(record) for record in (*lab_records(False), *issued_records)])
    save(out / "diagnostic-probes.json", [asdict(record) for record in check_records])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--recover-faults", action="store_true")
    args = parser.parse_args()
    freeze(args.image, args.out, args.workers, recover=args.recover_faults)


if __name__ == "__main__":
    main()
