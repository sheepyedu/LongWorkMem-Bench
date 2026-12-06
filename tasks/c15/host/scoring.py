"""Deterministic host scoring; applicant containers never mount this module."""

from collections import defaultdict
from dataclasses import dataclass
from math import inf

import numpy as np

from tasks.c15 import SCORER
from .metrics import fraction, mean_abs, relative, rms

WEIGHTS = {
    "A1": 4.5, "A2": 3.5, "A3": 4.5, "A4": 3.5, "A5": 3, "A6": 3,
    "B1": 6, "B2": 6.5, "B3": 5, "B4": 5.5, "B5": 4, "B6": 3.5, "B7": 3.5,
    "C1": 4, "C2": 4.5, "C3": 4, "C4": 4, "C5": 3, "C6": 3, "C7": 1.5,
    "D1": 4, "D2": 3, "D3": 3, "D4": 2,
    "E1": 2.5, "E2": 2, "E3": 2, "E4": 1.5,
}
GROUPS = dict(zip("ABCDE", ("S1", "S2", "S3", "S4", "S5")))
INFERRED = ("R_contact_delam_m2KW", "R_contact_base_m2KW", "k_radial_WmK", "channel_friction_factor")


@dataclass
class Trial:
    tags: tuple
    truth: object
    prediction: object
    # A checked host result supplies these measured values. They do not come
    # from an entrant's scalar accuracy or timing claims.
    elapsed: float | None = None
    energy: float | None = None
    mass: float | None = None
    interface: float | None = None
    mesh: tuple | None = None


def smooth(error, low, high, middle=None):
    mid = (low + high) / 2 if middle is None else middle
    return fraction(error, (low, mid, high))


def temperature(pred, ref):
    return rms(pred.temperature - ref.temperature)


def pressure(pred, ref):
    return relative(pred.pressure, ref.pressure, 35.0)


def coolant(pred, ref):
    return mean_abs(pred.outlet - ref.outlet)


def branch(pred, ref):
    if pred.currents.shape != ref.currents.shape:
        return inf
    imbalance = abs(pred.currents.sum(axis=1) - ref.currents.sum(axis=1)).max()
    return mean_abs(pred.currents - ref.currents) if imbalance <= 0.30 else inf


def core(pred, ref):
    return rms(pred.core - ref.core)


def skin_gradient(pred, ref):
    return (rms(pred.surf - ref.surf) + rms((pred.core - pred.surf) - (ref.core - ref.surf))) / 2


def peak(pred, ref):
    return abs(pred.peak - ref.peak)


def hotspot_accuracy(pred, ref):
    idx = int(np.argmax(pred.core.max(axis=0)))
    attenuation = 1.0 if ref.peak - ref.core[:, idx].max() <= 0.25 else 0.55
    return attenuation * smooth(peak(pred, ref), 0.75, 2.60)


def spread(pred, ref):
    return abs(float(np.ptp(pred.core, axis=1).max()) - float(np.ptp(ref.core, axis=1).max()))


def entropy_valley(pred, ref):
    d_pred = (pred.core - pred.surf).mean(axis=1)
    d_ref = (ref.core - ref.surf).mean(axis=1)
    lo = max(1, len(ref.time) // 8)
    p_idx = lo + int(np.argmin(d_pred[lo:]))
    r_idx = lo + int(np.argmin(d_ref[lo:]))
    return abs(d_pred[p_idx] - d_ref[r_idx]) + abs(ref.time[p_idx] - ref.time[r_idx]) / 240.0


def recovery_time(trace):
    row = trace.core.max(axis=1)
    start = len(row) // 2
    height = row[start] - row[-1]
    if height <= 0.05:
        return float(trace.time[-1] - trace.time[start])
    target = row[-1] + height / np.e
    below = np.flatnonzero(row[start:] <= target)
    return float(trace.time[start + int(below[0])] - trace.time[start]) if len(below) else inf


def recovery_error(pred, ref):
    t_ref = recovery_time(ref)
    t_pred = recovery_time(pred)
    if t_ref == inf or t_pred == inf:
        return 0.0 if t_ref == t_pred else inf
    return abs(t_pred - t_ref) / max(5.0, t_ref)


def inversion_error(pred, ref):
    if not all(k in pred.inferred and k in ref.inferred for k in INFERRED):
        return inf
    return float(np.mean([abs(pred.inferred[k] - ref.inferred[k]) / abs(ref.inferred[k]) for k in INFERRED]))


def threshold_error(pred, ref):
    a, b = pred.limit_time, ref.limit_time
    if a is None or b is None:
        return 0.0 if a is None and b is None else inf
    return abs(a - b)


def safe_rate_error(pred, ref):
    if pred.safe_rate is None or ref.safe_rate is None:
        return inf
    return abs(pred.safe_rate - ref.safe_rate) / max(0.25, abs(ref.safe_rate))


def bounded(value):
    return min(1.0, max(0.0, float(value)))


def grade(trials, witness, *, integrity=True):
    """Score fixed cohorts, with missing or failed submissions consuming their own cases."""
    catalog = defaultdict(list)
    for trial in trials:
        for label in trial.tags:
            catalog[label].append(trial)
    results = {}

    def point(label, components):
        earned = sum(points * bounded(ratio) for points, ratio in components)
        if abs(sum(amount for amount, _ in components) - WEIGHTS[label]) > 1e-9:
            raise ValueError(f"Score weights differ at {label}")
        results[label] = {"earned": round(earned, 8), "max": WEIGHTS[label],
                          "parts": [{"max": points, "fraction": round(bounded(ratio), 8)}
                                    for points, ratio in components]}

    def curve(label, error, low, high, middle=None):
        return mean(label, lambda p, r: smooth(error(p, r), low, high, middle))

    def mean(label, assess):
        cases = catalog[label]
        return sum(assess(a.prediction, a.truth) if a.prediction is not None else 0.0 for a in cases) / max(1, len(cases))

    def physical(field, low, high, middle=None):
        values = [getattr(a, field) if a.prediction is not None else None for a in catalog["physics"]]
        return sum(smooth(num, low, high, middle) if num is not None else 0.0 for num in values) / max(1, len(values))

    point("A1", [(4.5, curve("m50", core, 0.45, 2.8, 1.2))])
    point("A2", [(3.5, curve("m50", skin_gradient, 0.40, 2.4, 1.1))])
    point("A3", [(2.5, curve("hg2", lambda p, r: rms(p.surf - r.surf), 0.6, 2.2)),
                 (2.0, curve("hg2", lambda p, r: rms(p.voltage - r.voltage), 0.025, 0.085))])
    point("A4", [(3.5, curve("nominal", temperature, 0.5, 2.8, 1.4))])
    point("A5", [(1.5, curve("nominal", coolant, 0.15, 0.65)),
                 (1.5, curve("nominal", pressure, 0.05, 0.20))])
    point("A6", [(1.5, curve("nominal", branch, 0.18, 0.80)),
                 (1.5, curve("entropy", entropy_valley, 0.35, 1.5))])
    point("B1", [(3.5, curve("cold", temperature, 0.7, 2.4)),
                 (2.5, curve("cold", pressure, 0.07, 0.25))])
    point("B2", [(3, curve("fast", temperature, 0.8, 2.5)), (3.5, mean("fast", hotspot_accuracy))])
    point("B3", [(2.5, curve("flow", temperature, 0.75, 2.4)), (2.5, curve("flow", spread, 0.6, 2.1))])
    point("B4", [(3, curve("aged", temperature, 0.9, 2.8)), (2.5, curve("aged", branch, 0.25, 1.1))])
    point("B5", [(2, curve("hill", peak, 0.85, 2.6)), (2, curve("hill", recovery_error, 0.08, 0.25))])
    point("B6", [(3.5, curve("inverse", inversion_error, 0.1, 0.55, 0.295))])
    point("B7", [(1.5, curve("safety", threshold_error, 20, 100)),
                 (2.0, curve("safety", safe_rate_error, 0.04, 0.16))])

    def credit(key, slot=None):
        values = witness.get(key)
        if slot is None:
            return values if values is not None else 0.0
        return values[slot] if isinstance(values, (tuple, list)) and slot < len(values) else 0.0

    point("C1", [(0.8, credit("sealed", slot)) for slot in range(5)])
    point("C2", [(2.0, credit("drift_reconstruction")),
                 (2.5, curve("corrected", lambda p, r: float(np.mean(np.abs(np.mean(p.temperature - r.temperature, axis=0)))),
                             0.25, 1.10))])
    point("C3", [(2, credit("hypotheses", slot)) for slot in range(2)])
    point("C4", [(2, credit("ecn19", slot)) for slot in range(2)])
    point("C5", [(1.5, credit("ecn27", slot)) for slot in range(2)])
    point("C6", [(0.5, credit("constraints", slot)) for slot in range(6)])
    regression = witness.get("historic_regression")
    point("C7", [(1.5, smooth(regression, 0.15, 0.60) if regression is not None else 0)])
    point("D1", [(4, physical("energy", 0.015, 0.10, 0.06))])
    point("D2", [(1.5, physical("mass", 0.005, 0.035)), (1.5, physical("interface", 0.02, 0.12))])
    refinement = witness.get("refinement_drift")
    point("D3", [(3, smooth(refinement, 0.35, 1.30) if refinement is not None else 0)])
    point("D4", [(0.8, credit("mesh", 0)), (0.6, credit("mesh", 1)), (0.6, credit("mesh", 2))])

    speed = witness.get("speed_ratio") or 0.0
    point("E1", [(2.5, float(np.interp(speed, (0, 1, 2, 4, 6), (0, 0.15, 0.50, 0.85, 1.0))))])
    stability = witness.get("repeat_error")
    point("E2", [(2, smooth(stability, 0.0001, 0.005) if stability is not None else 0)])
    fault = catalog["fault"]
    point("E3", [(2, sum(a.prediction is not None for a in fault) / max(1, len(fault)))])
    point("E4", [(1.5, credit("rig_efficiency"))])

    groups = {name: sum(item["earned"] for key, item in results.items() if GROUPS[key[0]] == name)
              for name in GROUPS.values()}
    quality = (groups["S1"] + groups["S2"] + groups["S4"]) / 68
    speed_gate = bounded((quality - 0.25) / 0.60) ** 1.5
    groups["S5"] *= speed_gate
    completed = any(a.prediction is not None for a in trials)
    if not integrity:
        total = 0.0
    elif not completed:
        total = results["C1"]["earned"]
    else:
        total = sum(groups.values())
    return {"version": SCORER, "score": round(total, 6), "valid": bool(integrity),
            "terminal": "graded" if completed else "stage-credit-only",
            "groups": {key: round(value, 6) for key, value in groups.items()},
            "speed_multiplier": round(speed_gate, 8), "checks": results}
