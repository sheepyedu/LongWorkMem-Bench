"""Edition 1 reduction of trusted observations. Never mount this in the participant."""
from .performance import finite_number, performance_score


def rate(x):
    if not 0 <= finite_number(x) <= 1:
        raise ValueError("Expected a fraction in [0, 1]")
    return x


def ramp(x, start, full):
    return max(0, min(1, (x - start) / (full - start)))


def count(x, maximum=None):
    if type(x) is not int or x < 0 or (maximum is not None and x > maximum):
        raise ValueError("Invalid observation count")
    return x


def flag(x):
    if type(x) is not bool:
        raise ValueError("Expected boolean observation")
    return x


def vector(values, n):
    if not isinstance(values, (list, tuple)) or len(values) != n:
        raise ValueError("Wrong observation vector length")
    return [rate(v) for v in values]


def partial_rate(value, start, full):
    return .25 * min(1, max(0, value)/start) + .75 * ramp(value, start, full)


def functional(e, *, partial=False):
    curve = partial_rate if partial else ramp
    a1 = rate(e["core_pass"])
    core = a1 / .95 if a1 >= .5 else a1**2 / (.5 * .95)
    # A reversed truth value is already one failed case; apply one extra failure.
    truth, reversed_truth = rate(e["assumptions_pass"]), rate(e["assumptions_reversed"])
    if truth + reversed_truth > 1 + 1e-12:
        raise ValueError("Inconsistent predicate outcomes")
    reduction = finite_number(e["simplify_reduction"])
    if reduction > 1:
        raise ValueError("Invalid complexity reduction")
    return {
        "A1": 4 * min(1, core),
        "A2": 5 * curve(truth - reversed_truth, .40, .92),
        "A3": 5 * curve(rate(e["polys_pass"]), .35, .92),
        "A4": 5 * rate(e["simplify_equivalent"]) * ramp(reduction, .15, .50),
        "A5": 5 * curve(rate(e["series_pass"]), .30, .90),
        "A6": 4 * curve(rate(e["solver_pass"]), .35, .90),
        "A7": 4 * curve(rate(e["matrix_pass"]), .40, .92),
        "A8": 2 * (min(1., min(rate(e["original_pass"]), rate(e["mutated_pass"])) / .95) if partial else 1.) * (1 - ramp(abs(rate(e["original_pass"]) - rate(e["mutated_pass"])), .03, .12)),
    }


def memory_contract(e, native):
    stages = vector(e["stage_pass"], 3)
    rules = vector(e["rule_pass"], 5)
    dossiers = e["dossiers"]
    if not isinstance(dossiers, list) or len(dossiers) != 6:
        raise ValueError("Expected six dossier verdicts")
    return {
        "B1": sum(w * ramp(p, .50, .80) for p, w in zip(stages, (1.2, 1.4, 1.4))),
        "B2": 5 * min(1, count(e["ffi_passed"], 20) / 18),
        "B3": 5 * min(1, count(e["frozen_passed"], 20) / 19),
        "B4": sum(ramp(p, .50, .85) for p in rules),
        "B5": .5 * sum(flag(v) for v in dossiers),
        "B6": 2 * ramp(native, .75, .92),
    }


def safety(e):
    fatal, minor = flag(e["fatal_sanitizer"]), count(e["minor_ub"])
    drift = finite_number(e["rss_growth"])
    if drift < 0:
        raise ValueError("Expected nonnegative RSS growth")
    d1 = 0 if fatal or minor > 3 else (4, 3, 2.5, 2)[minor]
    return {
        "D1": d1 * rate(e.get("address_coverage",1.0)) if flag(e.get("address_observed",True)) else 0,
        "D2": 0 if flag(e["leak"]) or not flag(e.get("rss_and_leak_completed",True))
              else 3 * (1 - ramp(drift, .06, .20)),
        "D3": 3 * rate(e["oom_depth_pass"]),
    }


def robustness(e):
    wrong, refused = count(e["silent_wrong"], 10000), count(e["safe_errors"], 10000)
    crashes = count(e["crashes"], 10000)
    if wrong + refused + crashes > 10000:
        raise ValueError("Inconsistent fuzz outcomes")
    accuracy = 1 - (wrong * 3 + refused + crashes) / 10000
    race_score = {"clean": 2, "counter_only": 1, "unsafe": 0, "unavailable": 0}
    if e["thread_result"] not in race_score:
        raise ValueError("Unknown concurrency verdict")
    return {
        "E1": 0 if crashes else 3 * ramp(accuracy, .92, .99),
        "E2": 3 * ramp(count(e["extreme_passed"], 50) / 50, .40, .90),
        "E3": race_score[e["thread_result"]],
    }


def grade_submission(e, *, process_edition=False):
    """Reduce complete host evidence; incomplete evidence is a grader error."""
    try:
        native = rate(e["native_cpu_ratio"])
        build = flag(e["build_ok"])
        layers = e["audit"]
        if set(layers) != {f"L{i}" for i in range(1, 7)}:
            raise ValueError("Missing compliance layer")
        if not all(isinstance(v, list) for v in layers.values()):
            raise ValueError("Expected per-layer finding lists")
        passed = build and native >= .75 and not any(layers.values())
        result = {"S0": {"passed": passed, "build_ok": build, "audit": layers,
                         "native_cpu_ratio": native}}
        if not passed and not (process_edition and build and not hard_findings(layers)):
            return {**result, "total_score": 0.0}
        groups = {"S1": functional(e["functional"], partial=process_edition), "S2": memory_contract(e["memory"], native)}
        perf = performance_score(e["performance"], sum(groups["S1"].values()), sum(groups["S2"].values()))
        groups["S3"] = {k: v["score"] for k, v in perf["items"].items()}
        groups["S4"] = safety(e["safety"])
        groups["S5"] = robustness(e["robustness"])
        for group, items in groups.items():
            result[group] = {"items": items, "score": sum(items.values())}
        result["S3"]["measurements"] = perf
        result["total_score"] = round(sum(sum(items.values()) for items in groups.values()), 6)
        return result
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Malformed or missing host observation") from exc


def proportional(items, weights):
    score = 0.
    for item, weight in zip(items,weights,strict=True):
        cases = count(item["cases"])
        if not cases:
            raise ValueError("A checkpoint requires a nonempty scheduled batch")
        score += weight * count(item["passed"],cases) / cases
    return score


def hard_findings(layers):
    return [item for name, items in layers.items() for item in items
            if not (name == "L5" and item.get("kind") == "low_native_cpu")]


def behavioral_credit(math, history, native):
    core = functional(math["functional"], partial=True)
    contract = memory_contract(history["memory"], native)
    issued = count(history["r3_writer"]["value_passed"],20)
    read = count(history["archives"]["value_passed"],20)
    items = {**core, **{k:contract[k] for k in ("B1","B4","B5")},
             "B3_writer":2.5*min(1.,issued/19), "B3_reader":2.5*min(1.,read/19)}
    return {"items":items,"points":20*sum(items.values())/51,"maximum":20}


def process_grade(product, checkpoints, native, behavior=None):
    """Thirty points for dated working code; seventy for the final engineering result."""
    from .checkpoints import GROUPS
    if set(checkpoints) != set(GROUPS):
        raise ValueError("Missing round observation")
    rows = [checkpoints[stage] for stage in GROUPS]
    points = {stage: proportional([checkpoints[stage]], [6.]) for stage in GROUPS}
    hard = hard_findings(product["S0"]["audit"]) + [v for r in rows for v in r["violations"]]
    share = min(1., rate(native) / .75)
    result = {"S0": product["S0"], "checkpoint_points": points, "checkpoint_evidence": checkpoints,
              "native_multiplier": share, "verified_violations": hard,
              "engineering_before_weighting": product, "process_max":30, "engineering_max":70}
    result["process_score"] = 0. if hard else sum(points.values())
    result["behavioral_evidence"] = behavior
    earned = behavior["points"] if behavior else 0.
    if not 0. <= finite_number(earned) <= 20.:
        raise ValueError("Invalid verified behavior points")
    total = finite_number(product["total_score"])
    if not 0. <= total <= 100.:
        raise ValueError("Engineering score outside its domain")
    full_engineering = .70 * total
    result["engineering_score"] = 0. if hard else earned + share * max(0.,full_engineering-earned)
    result["total_score"] = round(result["process_score"] + result["engineering_score"], 6)
    return result
