"""Load the public case contract and apply dated engineering instructions."""

import json
from pathlib import Path

import numpy as np

from .mesh import CELL_IDS

PROGRAMS = ("Aurora", "Boreal", "Atlas")


def numeric(raw, size, label, low, high, *, scalar=True):
    if scalar and type(raw) in (float, int):
        raw = [raw] * size
    if not isinstance(raw, list) or len(raw) != size or any(type(n) not in (float, int) for n in raw):
        raise ValueError(f"{label} must use {size} finite numeric samples")
    values = np.asarray(raw, dtype=float)
    if not np.all(np.isfinite(values)) or np.any(values < low) or np.any(values > high):
        raise ValueError(f"{label} is outside the simulation envelope")
    return values


def controls(case):
    if case.get("kind") not in ("pack", "cell") or not isinstance(case.get("case_id"), str):
        raise ValueError("The case must identify its kind and case_id")
    if type(case.get("release")) is not int or not 1 <= case["release"] <= 6:
        raise ValueError("release must be an integer from 1 to 6")
    time = case["time_s"]
    if not isinstance(time, list) or not 2 <= len(time) <= 1001:
        raise ValueError("time_s must contain 2 to 1,001 timestamps")
    time = numeric(time, len(time), "time_s", 0, 3600, scalar=False)
    if time[0] != 0 or np.any(np.diff(time) <= 0):
        raise ValueError("time_s must start at zero and strictly increase")
    count = len(time)
    ambient = numeric(case["ambient_C"], count, "ambient_C", -25, 70)
    initial = numeric(case["initial_C"], 1, "initial_C", -25, 70)[0]
    soc = numeric(case["soc0"], 1, "soc0", 0.05, 0.97)[0]
    current = numeric(case["current_A"], count, "current_A", -130, 140)
    if case["kind"] == "cell":
        if case["chemistry"] not in ("M50", "HG2"):
            raise ValueError("Unknown single-cell material")
        skin = numeric(case.get("initial_surface_C", float(initial)), 1, "initial_surface_C", -25, 70)[0]
        return {"time": time, "ambient": ambient, "initial": initial, "skin": skin, "soc": soc, "current": current}
    if case["program"] not in PROGRAMS or case.get("age", "new") not in ("new", "mixed"):
        raise ValueError("Unknown program or age group")
    return {"time": time, "current": current, "ambient": ambient, "initial": initial, "soc": soc,
            "flow": numeric(case["flow_L_min"], count, "flow_L_min", 0, 8),
            "inlet": numeric(case["inlet_C"], count, "inlet_C", -25, 65)}


def read_config(root):
    directory = Path(root) / "params"
    names = ("cell_constitutive_v1", "pack_cht_calibrated", "platform_policies")
    return {name: json.loads((directory / (name + ".json")).read_bytes()) for name in names}


def program_policy(resolved, case):
    policy = dict(resolved["common"])
    for notice in sorted(resolved.get("revisions", []), key=lambda notice: notice["from_release"]):
        if case["program"] == notice["program"] and 1 <= notice["from_release"] <= case["release"]:
            policy.update(notice["changes"])
    return policy


def ageing(params, case, policy):
    changes = params["aged_cells"] if case.get("age") == "mixed" else {}
    resistance, capacity, bus = [], [], []
    for cell in CELL_IDS:
        row = changes.get(cell, {})
        resistance.append(row.get("dcr_multiple", 1.0))
        capacity.append(row.get("soh", 1.0))
        excess = row.get("tab_extra_ohm", 0.0) if policy["spatial_tabs"] else 0.0
        bus.append(params["tab_ohm"].get(cell, params["tab_ohm"]["base"]) + excess)
    return np.asarray(resistance), np.asarray(capacity), np.asarray(bus)
