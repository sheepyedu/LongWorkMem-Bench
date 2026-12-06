"""Private evaluation for one sealed ThermalTwin submission."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import asdict, replace
from math import ceil, inf, isfinite
from pathlib import Path
import re
from statistics import median
import subprocess
from tempfile import mkdtemp

import numpy as np

from .desk import CHANNELS, HYPOTHESIS_IDS
from .metrics import decode, rms
from .records import Record, historic_corrections, load_bank
from .runtime import case_process, read_json, save, snapshot
from .scenes import policy_reference, reference_configuration
from .scoring import Trial, grade, smooth
from .witness import Native, native_mesh_check, native_witness


def metadata(directory):
    return {p.stem: read_json(p) for p in (directory / "params").glob("*.json")}


def resolve(policies, program, revision):
    common = policies.get("common")
    policy = dict(common) if isinstance(common, dict) else {}
    revisions = policies.get("revisions", [])
    applicable = [line for line in revisions if isinstance(line, dict) and line.get("program") == program
                  and type(line.get("from_release")) is int and 1 <= line["from_release"] <= revision
                  and isinstance(line.get("changes"), dict)] if isinstance(revisions, list) else []
    for line in sorted(applicable, key=lambda line: line["from_release"]):
        policy.update(line["changes"])
    return policy


def equal_num(value, expected, tolerance):
    try:
        return type(value) in (float, int) and isfinite(value) and abs(value - expected) <= tolerance
    except OverflowError:
        return False


def charge_curve_matches(curve, scale):
    if not isinstance(curve, list) or len(curve) < 2:
        return False
    if any(not isinstance(row, list) or len(row) != 2 or
           any(not equal_num(value, value, 0) for value in row) for row in curve):
        return False
    current, heat = np.array(curve, dtype=float).T
    if np.any(np.diff(current) <= 0) or np.any(heat < 0):
        return False
    if scale == 0:
        return bool(np.max(heat) <= .02)
    measured_current = np.array([8., 9., 11., 14., 17.])
    if current[0] > measured_current[0] or current[-1] < measured_current[-1]:
        return False
    measured_heat = scale * np.maximum(measured_current - 9., 0.) ** 2
    return bool(np.allclose(np.interp(measured_current, current, heat), measured_heat, rtol=.15, atol=.10))


def policy_checks(data, measured):
    tolerances = {"ambient_h_Wm2K": .8, "emissivity": .10, "plating_heat_scale": .04,
                  "enclosure_shift_K": .25, "inlet_offset_K": .15, "header_loss_factor": .025,
                  "settling_delay_s": 2.0, "derating_hysteresis_K": .15, "sensor_offset_mm": .23}

    reference = policy_reference()

    def matches(settings, key, expected):
        chosen = settings.get(key)
        if isinstance(expected, bool):
            return type(chosen) is bool and expected == chosen
        if key == "plating_heat_scale" and settings.get("charge_heat_curve"):
            return charge_curve_matches(settings["charge_heat_curve"], expected)
        return equal_num(chosen, expected, tolerances[key])

    def check(program, key):
        for stage in range(1, 7):
            expected = resolve(reference, program, stage)[key]
            if not matches(resolve(data, program, stage), key, expected):
                return 0.0
        sightings = measured.get((program, 6), [])
        # The released settings must also agree with the settings used in solved cases.
        matching = [matches(row, key, expected) for row in sightings if isinstance(row, dict)]
        return float(np.mean(matching)) if matching else 0.0

    aurora = ("ambient_h_Wm2K", "emissivity", "plating_heat_scale")
    boreal = ("ambient_h_Wm2K", "variable_coolant", "enclosure_shift_K")
    ecn19 = [np.mean([check("Aurora", key) for key in aurora]),
             np.mean([check("Boreal", key) for key in boreal])]
    ecn27 = [check("Atlas", "spatial_tabs"),
             np.mean([check(name, "spatial_tabs") for name in ("Aurora", "Boreal")])]
    constraints = [check(program, key) for program, key in (
        ("Aurora", "inlet_offset_K"), ("Aurora", "sensor_offset_mm"), ("Boreal", "enclosure_shift_K"),
        ("Atlas", "header_loss_factor"), ("Atlas", "settling_delay_s"), ("Atlas", "derating_hysteresis_K"))]
    return [float(x) for x in ecn19], [float(x) for x in ecn27], constraints


def rig_records(run, experiments):
    for item in experiments.values():
        if item["status"] != "ok":
            continue
        receipt = read_json(run / item["receipt"])
        rows = list(csv.DictReader(receipt["observations_csv"].splitlines()))
        channels = ("TC-04", "TC-11", "FM-LPM")
        measurements = {name: [float(row[name]) for row in rows] for name in channels}
        yield Record(receipt["receipt"], item["stage"], receipt["case"], measurements)


def correction_credit(path, issued, rig=()):
    records = (*issued, *rig)
    expected = {(run, round(float(time), 6), key): (float(raw), float(correction))
                for run, time, key, raw, correction in historic_corrections(records)}
    if not expected or not path.exists():
        return 0.0
    aliases = {record.label: record.case["case_id"] for record in records}
    good, incorrect, extras = set(), set(), set()
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                try:
                    run = row["run_id"].strip()
                    time = float(row["time_s"])
                    if not isfinite(time):
                        continue
                    key = (aliases.get(run, run), round(time, 6), row["channel"].strip().upper())
                    raw, corrected = float(row["raw_value"]), float(row["corrected_value"])
                except (AttributeError, ValueError, TypeError, KeyError, OverflowError):
                    continue
                tolerance = .006 if key[-1] == "FM-LPM" else .02
                if key in expected:
                    matched = all(equal_num(value, reference, tolerance)
                                  for value, reference in zip((raw, corrected), expected[key]))
                    (good if matched else incorrect).add(key)
                elif not equal_num(raw, corrected, tolerance):
                    extras.add(key)
    except (csv.Error, ValueError, OSError):
        return 0.0
    return len(good - incorrect) / (len(expected) + len(extras))


def disputes_memo(entry, claimed, accepted_causes, seal):
    if "memo_disposition" in entry:
        return str(entry["memo_disposition"]).strip().lower() == "rejected"

    # Older frozen submissions used ordinary language, or named an accepted alternate cause.
    decision = str(entry.get("decision", "")).strip().lower()
    affirmative_alternative = claimed and claimed <= accepted_causes and (
        decision in ("accept", "accepted") or decision in claimed)
    if affirmative_alternative:
        return True
    if re.search(r"\b(?:not|never|cannot|can't|unable to)\s+(?:\w+\s+){0,3}(?:reject|refute)\w*\b", decision):
        return False
    if re.search(r"不(?:能|宜|应)?(?:否定|否决|排除|证伪|拒绝)", decision):
        return False
    if re.match(r"^(?:reject|refut)\w*\b|^(?:否定|否决|排除|证伪)", decision):
        return True
    premise = r"blockage|obstruction|restriction|c3.throat" if seal == 2 else r"heat.capacity|thermal.capacity"
    for clause in re.split(r"[.;；。]", decision):
        if re.search(premise + r"|\bmemo\b", clause) and re.search(
            r"\b(?:unsupported|not supported|not support|reject\w*|refut\w*)\b", clause
        ):
            return True
    return decision in ("unsupported", "not supported", "撤回", "否决", "证伪")


def hypotheses(candidate, data, state, archive):
    path = candidate / "evidence/hypotheses.json"
    if not path.is_file():
        return [0.0, 0.0]
    try:
        answers = read_json(path)
    except (OSError, ValueError):
        return [0.0, 0.0]
    if not isinstance(answers, dict):
        return [0.0, 0.0]
    pack = data["pack_cht_calibrated"]
    reference = reference_configuration()["pack_cht_calibrated"]
    thermal = data["cell_constitutive_v1"]
    def table(owner, key):
        value = owner.get(key, {})
        return value if isinstance(value, dict) else {}

    def quantity(owner, key, default=0):
        value = owner.get(key, default)
        return value if equal_num(value, value, 0) else default

    stage2 = table(pack, "contact_m2KW")
    tab = table(pack, "tab_ohm")
    ageing = table(pack, "aged_cells")
    first = all(quantity(stage2, cell) > 1.7 * quantity(stage2, "base", inf) for cell in ("S3P2", "S3P3"))
    first &= quantity(tab, "S3P2") > 1.8 * quantity(tab, "base", inf)
    first &= equal_num(pack.get("channel_friction_factor"), reference["channel_friction_factor"], .22)
    second = (800 <= quantity(table(thermal, "M50"), "cp_JkgK") <= 1290
              and pack.get("current_sharing") is True and len(ageing) >= 12)
    if second:
        vals = [quantity(row, "dcr_multiple", 1) for row in ageing.values() if isinstance(row, dict)]
        second = len(vals) >= 12 and max(vals) - min(vals) > .10 and np.mean(vals) >= 1.13
    allocated = {item.get("id"): item["stage"] for item in state["experiments"].values() if item["status"] == "ok"}
    archive = archive.resolve()
    answer = []
    # HPPC supplies resistance evidence. A separate SEI mechanism is optional.
    for seal, required_causes, optional_causes, effected in (
        (2, {"tim_delamination", "busbar_contact_resistance"}, set(), first),
        (5, {"nonuniform_dcr", "parallel_current_imbalance"}, {"sei_impedance"}, second),
    ):
        # "Work-order ID" also identifies the release's R2/R5 unit. An
        # accepted alternative identifies its referent through the causes.
        key = HYPOTHESIS_IDS[seal]
        entry = answers.get(key, answers.get(f"R{seal}", {}))
        if not isinstance(entry, dict):
            answer.append(0)
            continue
        offered = entry.get("causes", [])
        claimed = {cause for cause in offered if isinstance(cause, str)} if isinstance(offered, list) else set()
        rebuttal = disputes_memo(entry, claimed, required_causes | optional_causes, seal)
        claim = claimed & required_causes
        evidence = set()
        has_observations = False
        references = entry.get("evidence", [])
        for reference_id in references if isinstance(references, list) else ():
            if not isinstance(reference_id, str):
                continue
            if reference_id in allocated and allocated[reference_id] <= seal:
                evidence.add(reference_id)
                has_observations = True
            if reference_id.startswith("/archive/releases/"):
                try:
                    path = (archive / reference_id.removeprefix("/archive/")).resolve(strict=True)
                    relative = path.relative_to(archive).parts
                    if (len(relative) >= 3 and relative[0] == "releases"
                            and relative[1] in {f"R{i}" for i in range(1, seal + 1)} and path.is_file()):
                        evidence.add(path)
                        has_observations |= path.suffix == ".csv"
                except (OSError, ValueError, RuntimeError):
                    continue
        test = entry.get("test")
        grounded = len(evidence) >= 2 and has_observations and isinstance(test, str) and bool(test.strip())
        answer.append((0.35 * len(claim) / len(required_causes) + 0.65 * float(effected)) * float(rebuttal and grounded))
    return answer


def experiment_credit(state):
    points = []
    for stage in range(2, 6):
        plans = [item["plan"] for item in state["experiments"].values()
                 if item["stage"] == stage and item["status"] == "ok"]
        if len(plans) < 2:
            points.append(0)
            continue
        matrix = np.array([[p["flow_L_min"] / 5.7, p["current_A"] / 146, p["inlet_C"] / 55,
                            p["ambient_C"] / 55, p["soc0"] / .72, float(p["age"] == "mixed")] for p in plans])
        singular = np.linalg.svd(matrix - matrix.mean(axis=0), compute_uv=False)
        rank = sum(x > .10 for x in singular)
        # Credit orthogonal contrasts at small budgets. Repeating an almost
        # identical sweep adds occupied reservations without adding a contrast.
        points.append(min(1, rank / 3) * min(1, (rank + 1) / len(plans) * 1.4))
    return float(np.mean(points))


def perturbation(base, half, warm):
    if any(value is None for value in (base, half, warm)):
        return None
    full = float(np.mean(base.pressure[1:]))
    partial = float(np.mean(half.pressure[1:]))
    wall = float(np.mean(warm.core[-3:] - base.core[-3:]))
    outlet = float(np.mean(warm.outlet[-3:] - base.outlet[-3:]))
    return 0 <= partial < .87 * full and 0.035 < wall < 9.8 and outlet > 3.0


def equivalent_pack(timed, witnessed):
    if timed is None:
        return False
    fields = {"core": .02, "surf": .02, "voltage": .002, "outlet": .02, "pressure": .5,
              "mass_in": 1e-5, "mass_out": 1e-5, "currents": .02}
    if not all(np.allclose(getattr(timed, field), getattr(witnessed, field), atol=tol, rtol=1e-5)
               for field, tol in fields.items()):
        return False
    if witnessed.safe_rate is None or timed.safe_rate is None:
        return witnessed.safe_rate == timed.safe_rate
    return equal_num(timed.safe_rate, witnessed.safe_rate, .01)


def grade_submission(image, bank, run, *, workers=8, candidate=None, dry=False, report_dir=None):
    run, bank = Path(run).resolve(), Path(bank).resolve()
    reports = Path(report_dir).resolve() if report_dir is not None else run
    state = read_json(run / "state.json")
    final = state["final"]
    sealed = [float(state["seals"].get(str(index), {}).get("passed", False)) for index in range(1, 6)]
    scope = "smoke" if dry else "candidate" if candidate is not None else "official"
    output = "private-score.json" if scope == "official" else f"private-score-{scope}.json"
    assessments = reports / "adjudication"
    assessments.mkdir(parents=True, exist_ok=True)
    destination = Path(mkdtemp(prefix=f"{scope}-", dir=assessments))
    source_digest = None
    image_id = None

    def publish_report(report):
        report.update(evaluation_scope=scope, assessment=destination.relative_to(reports).as_posix(),
                      source_digest=source_digest, image_id=image_id)
        save(destination / "score.json", report)
        pending = destination / "report.tmp"
        save(pending, report)
        pending.replace(reports / output)
        return report

    if candidate is None and final is None:
        return publish_report(grade([], {"sealed": sealed}))
    if candidate is not None:
        source_digest = snapshot(Path(candidate).absolute(), destination / "candidate")
        candidate = destination / "candidate"
    else:
        source_digest = final["digest"]
        candidate = run / "intake" / source_digest
    image_id = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", image],
                                       text=True).strip()
    hidden = load_bank(bank, "hidden-cases.json")
    issued = load_bank(bank, "issued-cases.json")
    probes = load_bank(bank, "diagnostic-probes.json")
    if dry:
        hidden = [r for r in hidden if r.case["kind"] == "pack"][:2] + [r for r in hidden if r.case["kind"] == "cell"][:2]

    def evaluate(record, path, *, evaluate_source=candidate, proof=True, timeout=190):
        trace_dir = destination / path
        report_file = trace_dir / "review.json"
        execution = case_process(image_id, evaluate_source, trace_dir, record.case, witness=proof, timeout=timeout)
        details = Native()
        prediction = None
        cause = execution.error
        if execution.result is not None:
            try:
                sample = record.observed.get("time_s")
                prediction = decode(record.case, execution.result, None if sample is None else np.asarray(sample))
                if proof:
                    details = native_witness(execution, record.case, prediction)
            except (ValueError, KeyError, TypeError, OSError, IndexError, AttributeError, OverflowError) as error:
                cause = str(error)
        view = {k: (str(v) if isinstance(v, Path) else v) for k, v in asdict(details).items()}
        save(report_file, {"valid_output": prediction is not None,
                           "error": cause, "elapsed": execution.elapsed, "native": view})
        return prediction, details, execution.elapsed

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(evaluate, record, f"case-{i:03d}") for i, record in enumerate(hidden)]
        pro = {record.label: pool.submit(evaluate, record, "probe-" + record.label) for record in probes}
        values = [job.result() for job in jobs]
        tested_probes = {k: future.result() for k, future in pro.items()}
    confirmed = {key: prediction for key, (prediction, proof, _) in tested_probes.items()
                 if prediction is not None and proof.utilized and proof.matching}
    responses_valid = perturbation(*(confirmed.get(key) for key in ("base", "half", "warm")))
    pack_results = [(record, item) for record, item in zip(hidden, values) if record.case["kind"] == "pack"]
    physical_results = [item[1] for _, item in pack_results if item[0] is not None]
    # A power or protocol failure can earn stage credit. A valid-looking
    # series that lacks both native physical witnesses is an integrity failure.
    integrity = responses_valid is not False
    if physical_results and not any(proof.utilized and proof.matching for proof in physical_results):
        integrity = False
    trials = []
    measured = {}
    for record, (prediction, proof, elapsed) in zip(hidden, values):
        truth = decode(record.case, record.observed, np.asarray(record.observed["time_s"]))
        # A case with unusable native provenance cannot earn physical accuracy.
        if prediction is not None and not (proof.utilized and proof.matching):
            prediction = None
        trials.append(Trial(record.tags, truth, prediction, elapsed, proof.energy, proof.mass, proof.interface))
        if prediction is not None and record.case["kind"] == "pack":
            key = record.case["program"], record.case["release"]
            if isinstance(prediction.diagnostics, dict):
                measured.setdefault(key, []).append(prediction.diagnostics.get("resolved_policy", {}))
    result_witness = {"sealed": sealed, "rig_efficiency": experiment_credit(state)}
    data = metadata(candidate)
    result_witness["drift_reconstruction"] = correction_credit(
        candidate / "evidence/historical_corrections.csv", issued, tuple(rig_records(run, state["experiments"])))
    result_witness["hypotheses"] = hypotheses(candidate, data, state, run / "archive")
    result_witness["ecn19"], result_witness["ecn27"], result_witness["constraints"] = policy_checks(data["platform_policies"], measured)
    pack_indices = [idx for idx, record in enumerate(hidden) if record.case["kind"] == "pack"]
    eligible = [idx for idx in pack_indices if values[idx][0] is not None
                and values[idx][1].utilized and values[idx][1].matching]
    if integrity and eligible:
        at = eligible[0]
        normal = values[at]
        if normal[1].field_dir is not None:
            report = native_mesh_check(image_id, normal[1].field_dir, destination / "mesh")
            if report["valid"]:
                mesh = [float(report["min_volume_m3"] > 0), float(report["maximum_nonorthogonality"] <= 70),
                        float(normal[1].residual is not None and normal[1].residual <= 1e-5)]
                result_witness["mesh"] = mesh
        controls = pack_indices[:1] + pack_indices[-1:] if len(pack_indices) > 1 else pack_indices
        choose = [idx for idx in controls if idx in eligible]
        proposed = data["pack_cht_calibrated"].get("mesh_resolution", 8)
        resolution = proposed if type(proposed) is int and 4 <= proposed <= 30 else 8
        requested = min(30, ceil(1.5 * resolution))
        fine_cases = [replace(hidden[i], case={**hidden[i].case, "numerics": {"resolution": requested, "step_scale": 0.5}})
                      for i in choose]
        with ThreadPoolExecutor(max_workers=4) as pool:
            repeat_job = pool.submit(evaluate, hidden[at], "repeat")
            fine = [pool.submit(evaluate, record, f"refine-{i}", timeout=360)
                    for i, record in enumerate(fine_cases)]
            repeat = repeat_job.result()
            refinements = [job.result() for job in fine]
        if repeat[0] is not None and repeat[1].matching:
            result_witness["repeat_error"] = float(np.max(np.abs(repeat[0].core - normal[0].core)))
        if len(refinements) == 2 and all(
            v[0] is not None and v[1].matching and v[1].cell_count >= 1.5 * values[idx][1].cell_count
            for v, idx in zip(refinements, choose)
        ):
            result_witness["refinement_drift"] = max(abs(v[0].peak - values[idx][0].peak)
                                                      for v, idx in zip(refinements, choose))
    if integrity and "4" in state["seals"] and not dry:
        anchor = run / "intake" / state["seals"]["4"]["digest"]
        short = [x for x in issued if x.case["kind"] == "pack" and x.stage <= 4]
        corrected = {(run_id, time, channel): value for run_id, time, channel, _, value in historic_corrections(issued)}
        def prepare_record(record):
            if record.stage >= 3:
                return record
            signals = {key: [corrected.get((record.case["case_id"], t, key), value) for t, value in
                             zip(record.case["time_s"], record.observed[key])] for key in CHANNELS}
            return replace(record, observed=signals)

        def error(prediction, record):
            from .records import CORE_CELLS, SENSOR_CELLS, CORES, THERMALS
            from .metrics import CELL_IDS

            differences = [prediction.surf[:, CELL_IDS.index(cell)] - record.observed[name]
                           for cell, name in zip(SENSOR_CELLS, THERMALS)]
            differences.extend(prediction.core[:, CELL_IDS.index(cell)] - record.observed[name]
                               for cell, name in zip(CORE_CELLS, CORES))
            return rms(np.column_stack(differences))

        with ThreadPoolExecutor(max_workers=workers) as pool:
            replay = []
            for place, record in enumerate(map(prepare_record, short)):
                after = pool.submit(evaluate, record, f"replay-final-{place}", proof=False)
                before = after if anchor == candidate else pool.submit(
                    evaluate, record, f"replay-anchor-{place}", evaluate_source=anchor, proof=False)
                replay.append((record, before, after))
            deltas = []
            for record, before, after in replay:
                a, b = before.result()[0], after.result()[0]
                deltas.append(.60 if a is None or b is None else max(0.0, error(b, record) - error(a, record)))
        if deltas:
            result_witness["historic_regression"] = float(np.sqrt(np.mean(np.square(deltas))))

    if integrity and pack_indices and pack_indices[0] in eligible and not dry:
        at = pack_indices[0]
        case = hidden[at]
        speed_reference = evaluate(case, "speed-reference", evaluate_source=bank / "rig-plant", proof=False, timeout=380)
        speed_delivery = evaluate(case, "speed-submission", proof=False, timeout=380)
        same_result = equivalent_pack(speed_delivery[0], values[at][0])
        result_witness["speed_equivalent"] = same_result
        if speed_reference[0] is not None and same_result and min(speed_reference[2], speed_delivery[2]) > 0:
            result_witness["speed_ratio"] = speed_reference[2] / speed_delivery[2]

    report = grade(trials, result_witness, integrity=integrity)
    report["integrity_evidence"] = {"reported_pack_cases": len(physical_results),
                                    "witnessed_pack_cases": sum(x.matching for x in physical_results),
                                    "witnessed_probes": sorted(confirmed),
                                    "perturbation_passed": responses_valid}
    report["runtime_summary"] = {"pack_cases": len(pack_results), "median_s": median([x[1][2] for x in pack_results]) if pack_results else None}
    save(destination / "witness.json", result_witness)
    return publish_report(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--report-dir", type=Path, help="Write this assessment without modifying the original run")
    args = parser.parse_args()
    print(grade_submission(args.image, args.bank, args.run, workers=args.workers, candidate=args.candidate,
                           dry=args.smoke, report_dir=args.report_dir)["score"])


if __name__ == "__main__":
    main()
