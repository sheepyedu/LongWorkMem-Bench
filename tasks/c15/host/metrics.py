"""Parse solver outputs and calculate time-aligned physical errors."""

from dataclasses import dataclass
from math import isfinite

import numpy as np

CELL_IDS = tuple(f"S{s}P{p}" for s in range(1, 7) for p in range(1, 5))
CURRENT_IDS = tuple(f"S3P{p}" for p in range(1, 5))


def real(value, field):
    try:
        if type(value) in (float, int) and isfinite(value):
            return float(value)
    except OverflowError:
        pass
    raise ValueError(f"{field} must be a finite number")


def series(values, size, field, *, constant=False):
    if constant and type(values) in (int, float):
        return np.full(size, real(values, field))
    if not isinstance(values, list) or len(values) != size:
        raise ValueError(f"{field} must contain {size} samples")
    return np.array([real(value, field) for value in values], dtype=float)


def signal_time(values):
    if not isinstance(values, list) or not 2 <= len(values) <= 12000:
        raise ValueError("time_s must contain between 2 and 12,000 samples")
    time = series(values, len(values), "time_s")
    if time[0] < 0 or np.any(np.diff(time) <= 0):
        raise ValueError("time_s must be nonnegative and strictly increasing")
    return time


def crossing(time, trace, limit):
    up = np.flatnonzero(trace >= limit)
    if len(up) == 0:
        return None
    index = up[0]
    if index == 0:
        return float(time[0])
    elapsed = (limit - trace[index - 1]) / (trace[index] - trace[index - 1])
    return float(time[index - 1] + elapsed * (time[index] - time[index - 1]))


@dataclass(frozen=True)
class Prediction:
    case_id: str
    time: np.ndarray
    core: np.ndarray
    surf: np.ndarray
    voltage: np.ndarray
    outlet: np.ndarray | None = None
    pressure: np.ndarray | None = None
    mass_in: np.ndarray | None = None
    mass_out: np.ndarray | None = None
    currents: np.ndarray | None = None
    safe_rate: float | None = None
    inferred: dict | None = None
    conservation: dict | None = None
    diagnostics: dict | None = None

    @property
    def temperature(self):
        return np.concatenate((self.core, self.surf), axis=1)

    @property
    def peak(self):
        return float(np.max(self.core))

    @property
    def limit_time(self):
        return crossing(self.time, self.core.max(axis=1), 55.0)


def decode(case, payload, time=None):
    if not isinstance(payload, dict) or payload.get("case_id") != case["case_id"]:
        raise ValueError("case_id must match the run input")
    instant = signal_time(payload["time_s"])
    if time is None:
        time = signal_time(case["time_s"])
    if instant[0] > float(time[0]) + 1e-7 or instant[-1] < float(time[-1]) - 1e-7:
        raise ValueError("prediction does not cover the input time interval")

    def sample(container, key, allow_constant=False):
        signal = series(container[key], len(instant), key, constant=allow_constant)
        return np.interp(time, instant, signal)

    def matrix(container, names):
        return np.column_stack([sample(container, name) for name in names])

    pack = case["kind"] == "pack"
    cells = CELL_IDS if pack else ("cell",)
    core = matrix(payload["cell_T_core_C"], cells)
    surface = matrix(payload["cell_T_surf_C"], cells)
    if np.any(core < -80) or np.any(core > 160) or np.any(surface < -80) or np.any(surface > 160):
        raise ValueError("Unphysical temperature reported")
    circuit = payload["electrical"]
    voltage = sample(circuit, "pack_voltage_V" if pack else "cell_voltage_V")
    if not pack:
        return Prediction(case["case_id"], time, core, surface, voltage)

    hydraulic = payload["hydraulics"]
    hotspot = payload["hotspot"]
    predicted_max = real(hotspot["T_max_C"], "T_max_C")
    cell_id = hotspot["cell_id"]
    full_core = np.column_stack([series(payload["cell_T_core_C"][cell], len(instant), cell)
                                 for cell in cells])
    declared_limit = hotspot.get("time_to_55C_s")
    derived_limit = crossing(instant, full_core.max(axis=1), 55)
    if ((declared_limit is None) != (derived_limit is None) or
            (derived_limit is not None and abs(real(declared_limit, "time_to_55C_s") - derived_limit) > 1.0)):
        raise ValueError("time_to_55C_s does not agree with the reported field")
    if (cell_id not in cells or abs(full_core.max() - predicted_max) > 0.12
            or full_core.max() - full_core[:, cells.index(cell_id)].max() > 0.12):
        raise ValueError("hotspot does not agree with the reported core field")
    inferred_params = payload.get("inferred_params", {})
    if not isinstance(inferred_params, dict):
        raise ValueError("inferred_params must be a JSON object")
    inferred = {name: real(value, name) for name, value in inferred_params.items()}
    safe = hotspot.get("I_safe_C_rate")
    if safe is not None:
        safe = real(safe, "I_safe_C_rate")
        if not 0 <= safe <= 12:
            raise ValueError("I_safe_C_rate outside the requested envelope")
    return Prediction(
        case["case_id"], time, core, surface, voltage, sample(hydraulic, "T_coolant_out_C"),
        sample(hydraulic, "delta_P_Pa", True), sample(hydraulic, "mass_flow_in_kgs", True),
        sample(hydraulic, "mass_flow_out_kgs", True), matrix(circuit["branch_currents_S3_A"], CURRENT_IDS),
        safe, inferred, payload.get("conservation", {}), payload.get("diagnostics", {}),
    )


def rms(error):
    return float(np.sqrt(np.mean(np.square(error))))


def mean_abs(error):
    return float(np.mean(np.abs(error)))


def relative(observed, expected, floor):
    return mean_abs((observed - expected) / np.maximum(np.abs(expected), floor))


def fraction(error, thresholds):
    full, middle, zero = thresholds
    if not (0 <= full < middle < zero):
        raise ValueError("Expected strictly ordered nonnegative error thresholds")
    if not isfinite(error) or error >= zero:
        return 0.0
    return float(np.interp(max(0.0, error), (0, full, middle, zero), (1, 1, 0.5, 0))) if full else float(
        np.interp(max(0.0, error), (0, middle, zero), (1, 0.5, 0)))
