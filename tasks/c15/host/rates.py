"""Independently bracket safe charging current with native coupled simulations."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import numpy as np

from .runtime import case_process, read_json, save
from .scenes import policy_reference

RATES = (1.75, 2.15, 2.4, 2.65, 2.9)


def scan(image, plant, directory, cases, workers):
    jobs = [(case, rate) for case in cases for rate in RATES]

    def prove(job):
        case, rate = job
        normal = np.asarray(case["current_A"])
        scaling = (rate * 20) / float(-normal.min())
        command = {**case, "current_A": (normal * scaling).tolist(), "request_safe_rate": False}
        path = directory / f"{case['case_id']}-{rate:.3f}"
        output = path / "output/prediction.json"
        if output.is_file():
            outcome = read_json(output)
        else:
            result = case_process(image, plant, path, command, plant=True, witness=False, timeout=540)
            if result.result is None:
                raise RuntimeError(f"Independent charge rate {rate} did not run for {case['case_id']}: {result.error}")
            outcome = result.result
        value = outcome["hotspot"]["T_max_C"]
        print(case["case_id"], rate, value, flush=True)
        return {"case_id": case["case_id"], "rate": rate, "peak": value}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(prove, jobs))


def apply_brackets(records, observations):
    by_case = {}
    for row in observations:
        if row.get("peak") is not None:
            by_case.setdefault(row["case_id"], []).append((row["rate"], row["peak"]))
    modified = []
    for record in records:
        if not record.case.get("request_safe_rate"):
            modified.append(record)
            continue
        key = record.case["case_id"]
        band = 52.0
        for rule in policy_reference()["revisions"]:
            if rule["program"] == record.case["program"] and record.case["release"] >= rule["from_release"]:
                band = min(band, 52.0 - rule["changes"].get("derating_hysteresis_K", 0.0))
        rows = sorted(by_case[key])
        low = next(((a, b) for a, b in zip(rows, rows[1:]) if a[1] <= band < b[1]), None)
        if not low:
            raise ValueError(f"Direct runs do not bracket the thermal target for {key}")
        (a, t_a), (b, t_b) = low
        root = a + (b - a) * (band - t_a) / (t_b - t_a)
        gold = dict(record.observed)
        gold["hotspot"] = {**gold["hotspot"], "I_safe_C_rate": root}
        gold["diagnostics"] = {**gold.get("diagnostics", {}), "charge_rate_bracket": [a, b],
                               "charge_rate_temperature_bracket_C": [t_a, t_b]}
        modified.append(replace(record, observed=gold))
    return modified
