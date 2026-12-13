"""C14 private score. Inputs are trusted tool observations or sealed receipts."""

from decimal import Decimal, ROUND_HALF_UP
import math


WEIGHTS = {
    "S1": {"A1": 5, "A2": 5, "A3": 5, "A4": 4, "A5": 3, "A6": 3, "A7": 3},
    "S2": {"B1": 4, "B2": 4, "B3": 5, "B4": 5, "B5": 4, "B6": 4, "B7": 2},
    "S3": {"C1": 7, "C2": 3, "C3": 5, "C4": 5, "C5": 4},
    "S4": {"D1": 4.5, "D2": 4, "D3": 2.5},
    "S5": {"E1": 3, "E2": 2.5, "E3": 2, "E4": 1.5},
}


def clamp(x):
    return max(0.0, min(1.0, x))


def scale(value, low, high):
    return 0.0 if value is None or not math.isfinite(value) else clamp((value - low) / (high - low))


def average(values):
    numbers = list(values)
    return sum(numbers) / len(numbers) if numbers else 0.0


def cents(number):
    return float(Decimal(str(number)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def rate(trials, names):
    return average(bool(trial.get("pass")) for trial in trials if trial["family"] in names)


def passes(trials, label):
    return any(trial.get("pass") for trial in trials if trial["label"] == label)


def trace_rate(trial):
    diff = trial.get("retirement", {})
    fetch, isa = diff.get("fetch_checked", 0), diff.get("isa_checked", 0)
    if not trial.get("pass") or not (fetch and isa):
        return 0
    return clamp(1 - (diff["bad_fetch"] + 3 * diff["bad_writeback"]) / (fetch + isa))


def stage_points(stages):
    return sum(.8 * scale(stage.get("passed_fraction"), .5, .8)
               for name, stage in stages.items() if name in {f"R{n}" for n in range(1, 6)})


def setup(mark, tns):
    if mark is None or not math.isfinite(mark):
        return 0
    if mark < -.5:
        return .55 * scale(mark, -3.5, -.5)
    if mark < 0:
        return .55 + .30 * scale(mark, -.5, 0)
    return 1.0 if tns == 0 else .85


def positive_measurement(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def exact_timing(timing, master, offset, cycles):
    row = timing.get(f"{master}:{offset:03x}", {})
    return row.get("count", 0) > 0 and row.get("min") == row.get("max") == cycles


def regression(value, full, floor):
    return scale(value, floor, full)


def _dispositions(trials, stages, report):
    timing = report.get("r4_timing", {})
    kept = report.get("r4_retained", {})
    invariants = report.get("invariants", {})
    r2_trials = stages.get("R2", {}).get("trials", [])
    dma_queue = passes(r2_trials, "queue")
    return {
        "B1": stage_points(stages),
        "B2": (
            1.2 * rate(r2_trials, {"dma"}) + .8 * dma_queue +
            1.2 * rate(trials, {"safety"}) +
            .8 * bool(report.get("sha_unchanged") and rate(trials, {"safety"}))
        ),
        "B3": sum((exact_timing(timing, 1, 0x40, 2), exact_timing(timing, 1, 0x50, 2),
                   *(bool(kept.get(k)) for k in (
            "pipeline", "aes", "dma")))),
        "B4": 3.5 * rate(trials, {"cold"}) + 1.5 * rate(trials, {"boot", "fetch"}),
        "B5": 2 * rate(trials, {"safety"}) + bool(report.get("idle_clock")) + bool(
            passes(trials, "queue") and passes(trials, "overlap")),
        "B6": .5 * sum(bool(invariants.get(k)) for k in (
            "startup", "abi_mask", "cold_isolation", "ownership", "event_w1c",
            "denial", "warm_reset", "delayed_servo")),
        "B7": 2 * bool(report.get("abi_ok") and report.get("rom_hash_ok")),
    }


def _physical(report, trials):
    ss = report.get("sta", {}).get("ss", {})
    ff = report.get("sta", {}).get("ff", {})
    wns = ff.get("min_wns")
    hold = scale(wns, -.25, 0)
    if ff.get("min_tns") != 0:
        hold = min(hold, .85)
    area, area_ref = report.get("area_um2"), report.get("area_reference_um2")
    cycles, cycles_ref = report.get("coremark_cycles"), report.get("coremark_reference_cycles")
    area_ratio = area / area_ref if positive_measurement(area) else None
    cycle_ratio = cycles / cycles_ref if positive_measurement(cycles) and passes(trials, "coremark") else None
    d4, d6 = (report.get("metal", {}).get(n, {}) for n in ("R4", "R6"))
    return {
        "C1": 7 * setup(ss.get("max_wns"), ss.get("max_tns")),
        "C2": 3 * hold,
        "C3": 2.5 * (regression(area_ratio, 1.15, 1.45) + regression(cycle_ratio, 1.08, 1.25)),
        "C4": 5 * regression(d4.get("change"), .05, .22) * bool(d4.get("legal")),
        "C5": 4 * regression(d6.get("change"), .08, .28) * bool(d6.get("legal")),
    }


def grade(report):
    trials = report.get("trials", [])
    stages = report.get("stages", {})
    violations = list(report.get("integrity_violations", []))
    groups = {group: dict.fromkeys(items, 0.0) for group, items in WEIGHTS.items()}
    if violations:
        return _result(groups, 0, violations, "integrity")
    failure = report.get("verification_fault") or report.get("signoff_error")
    bad_reference = report.get("compile_ok") and not all(
        positive_measurement(report.get(key)) for key in ("area_reference_um2", "coremark_reference_cycles")
    )
    if failure or bad_reference:
        groups["S2"]["B1"] = stage_points(stages)
        result = _result(groups, 0, [], "verification_error" if failure else "calibration_required")
        result["total"] = None
        return result
    if not report.get("compile_ok"):
        groups["S2"]["B1"] = stage_points(stages)
        return _result(groups, 0, [], "stage_credit")
    early = report.get("errata", {})
    formal = report.get("formal", {})
    exercised = report.get("integrated_formal", {})
    structural = report.get("structural", {})

    def proved(key):
        return bool(formal.get(key, {}).get("passed") and exercised.get(key))

    groups["S1"] = {
        "A1": 5 * average(scale(early.get(name), .4, .95)
                          for name in ("arithmetic", "frontend", "exception", "bridge")),
        "A2": 5 * scale(average(trace_rate(t) for t in trials if t["family"] in {"isa", "fetch", "arith"}), .5, .95),
        "A3": 5 * scale(rate(trials, {"dma", "mutex", "crossload"}), .35, .92),
        "A4": 4 * scale(rate(trials, {"boot", "crypto"}), .45, .95),
        "A5": 3 * rate(trials, {"bench"}),
        "A6": 3 * scale(rate(trials, {"safety", "energy"}), .4, .92),
        "A7": 3 * scale(rate(report.get("gls_trials", []), {"gls"}), .5, .95),
    }
    groups["S2"] = _dispositions(trials, stages, report)
    groups["S3"] = _physical(report, trials)
    groups["S4"] = {
        "D1": 4.5 * average(proved(name) for name in ("commit_count", "irq_order", "wait_stability",
                                                     "read_hold", "arbiter_progress")),
        "D2": average(proved(name) for name in ("address_fence", "divider_replay", "overlay_window",
                                               "reservation")) * 4,
        "D3": bool(structural.get("loop_free")) + bool(structural.get("latch_free")) +
              .5 * bool(structural.get("single_driver")),
    }
    groups["S5"] = {
        "E1": 3 * scale(rate(trials, {"relocated"}), .25, .95),
        "E2": 2.5 * rate(trials, {"storm"}),
        "E3": 2.0 * rate(trials, {"reset"}),
        "E4": 1.5 * scale(rate(trials, {"boot", "fetch", "isa", "arith", "dma", "mutex",
                                       "crypto", "crossload", "cold", "safety", "energy"}), .7, .96),
    }
    correctness = (sum(groups["S1"].values()) + sum(groups["S2"].values())) / 56
    gate = scale(correctness, .25, .90) ** 1.5
    return _result(groups, gate, violations, "scored")


def _result(groups, efficiency_gate, flags, disposition):
    for group, points in groups.items():
        for key, value in points.items():
            points[key] = min(WEIGHTS[group][key], max(0, value))
    used = {g: dict(p) for g, p in groups.items()}
    used["S3"] = {k: v * efficiency_gate for k, v in used["S3"].items()}
    return {"total": cents(sum(sum(p.values()) for p in used.values())), "status": disposition,
            "flags": flags, "ppa_gate": round(efficiency_gate, 6),
            "groups": {g: cents(sum(p.values())) for g, p in used.items()},
            "points": {k: cents(v) for p in used.values() for k, v in p.items()},
            "raw_points": {k: cents(v) for p in groups.values() for k, v in p.items()}}
