"""Frozen virtual rig processes and explicit scope records used by the grader."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import csv
import json

import numpy as np

from .metrics import CELL_IDS

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "public" / "starter"
DATA = ROOT / "data"
SENSOR_CELLS = ("S1P1", "S1P4", "S2P2", "S3P2", "S3P3", "S2P4",
                "S4P1", "S4P3", "S5P1", "S5P3", "S6P2", "S6P4")
CORE_CELLS = ("S3P2", "S5P3")


@dataclass(frozen=True)
class Scenario:
    case: dict
    tags: tuple


def opaque(label):
    return "PT-" + sha256(("C15/20261206/" + label).encode()).hexdigest()[:12].upper()


def policy_reference():
    return {
        "common": {
            "ambient_h_Wm2K": 2.0, "emissivity": 0.0, "plating_heat_scale": 0.0,
            "variable_coolant": False, "spatial_tabs": False, "enclosure_shift_K": 0.0,
            "inlet_offset_K": 0.0, "header_loss_factor": 1.0, "settling_delay_s": 0.0,
            "derating_hysteresis_K": 0.0, "sensor_offset_mm": 0.0,
        },
        "revisions": [
            {"program": "Aurora", "from_release": 2, "changes": {"inlet_offset_K": 0.85, "sensor_offset_mm": 1.40}},
            {"program": "Boreal", "from_release": 3, "changes": {
                "ambient_h_Wm2K": 0.55, "variable_coolant": True, "enclosure_shift_K": -1.15}},
            {"program": "Atlas", "from_release": 3, "changes": {
                "variable_coolant": True, "header_loss_factor": 1.075, "settling_delay_s": 12.0}},
            {"program": "Aurora", "from_release": 3, "changes": {"variable_coolant": True}},
            {"program": "Aurora", "from_release": 4, "changes": {
                "ambient_h_Wm2K": 6.4, "emissivity": 0.72, "plating_heat_scale": 0.19}},
            {"program": "Atlas", "from_release": 5, "changes": {"spatial_tabs": True, "derating_hysteresis_K": 0.90}},
        ],
    }


def reference_configuration(resolution=10, step=8.0, *, exchange=2):
    from copy import deepcopy

    source = STARTER / "params"
    stock = {p.stem: json.loads(p.read_bytes()) for p in source.glob("*.json")}
    chemistry = deepcopy(stock["cell_constitutive_v1"])
    chemistry["reversible_heat"] = True
    chemistry["M50"].update(cp_JkgK=1035, radial_K_W=1.94, ambient_K_W=21.4)
    chemistry["HG2"].update(cp_JkgK=1010, radial_K_W=1.79, ambient_K_W=18.4, voltage_offset_V=0.038,
                            cold_ionic_offset_K=8.0)
    contact = {"base": 0.00047, "S3P2": 0.00184, "S3P3": 0.00172, "S5P1": 0.00065}
    tabs = {"base": 0.00048, "S3P2": 0.00295, "S3P3": 0.00152, "S2P1": 0.00073, "S4P4": 0.00081}
    # Age fractions are the simulated pack's assigned groups. The measured
    # electrode pulse and ageing specimens that bound them stay separately labelled.
    severity = {
        name: {"dcr_multiple": round(1.10 + 0.28 * (((i * 7 + 1) % 13) / 12), 4),
               "soh": round(0.81 + 0.12 * (((i * 7 + 1) % 13) / 12), 4),
               "tab_extra_ohm": round(0.00018 * (i % 5 + 1), 5)}
        for i, name in enumerate(CELL_IDS)
    }
    severity["S3P2"] = {"dcr_multiple": 1.38, "soh": 0.81, "tab_extra_ohm": 0.00255}
    severity["S3P3"] = {"dcr_multiple": 1.32, "soh": 0.825, "tab_extra_ohm": 0.00165}
    pack = {**stock["pack_cht_calibrated"], "resistance_ohm": 0.026,
            "resistance_temp_K": 1920.0, "k_radial_WmK": 0.89, "k_axial_WmK": 27.3,
            "tim_k_WmK": 1.88, "contact_m2KW": contact, "tab_ohm": tabs,
            "channel_friction_factor": 1.12, "current_sharing": True, "coupled_interface": True,
            "mesh_resolution": resolution, "exchange_iterations": exchange, "time_step_s": step,
            "thermal_outer_correctors": 9, "effective_particle_diffusivity_factor": 5.0,
            "aged_cells": severity}
    return {"cell_constitutive_v1": chemistry, "pack_cht_calibrated": pack,
            "platform_policies": policy_reference()}


def actual_drive(name, count, source="measured"):
    file = DATA / source / (name + ".csv")
    with file.open() as src:
        rec = list(csv.DictReader(src))
    time = np.array([float(r["time_s"]) for r in rec])
    phase = np.linspace(time[0], time[0] + min(time[-1] - time[0], 240), count)
    current = np.interp(phase, time, [float(r["current_A"]) for r in rec])
    return current / max(0.1, np.abs(current).max())


def drive(profile, time):
    t = np.asarray(time) / time[-1]
    pulses = {
        "pulse": ([0, .15, .16, .32, .48, .65, .66, .80, .81, 1], [0, 0, 1, .81, .21, .4, -.6, -.6, 0, 0]),
        "charge": ([0, .06, .16, .72, .91, 1], [.42, 1, 1, .93, .87, .84]),
        "hill": ([0, .13, .23, .41, .53, .55, .70, .73, 1], [.15, .5, 1, .89, .72, -.79, -.7, 0, 0]),
        "restart": ([0, .10, .11, .47, .48, .73, .74, 1], [0, 0, 1, 1, -.56, -.56, .3, .3]),
    }
    if profile in pulses:
        return np.interp(t, *pulses[profile])
    if profile in ("US06", "LA92", "UDDS"):
        return actual_drive("hg2-25-" + profile.lower(), len(time))
    if profile == "WLTP":
        return actual_drive("wltp-experiment4", len(time), "profiles")
    raise ValueError("Unknown drive schedule")


def pack_case(label, program, ambient, inlet, flow, amps, profile, duration=240, *,
              release=6, age="new", soc=0.58, fault=False, request_safe=False, initial=None):
    samples = np.linspace(0, duration, int(duration // 12) + 1)
    current = drive(profile, samples) * amps
    rate = np.full(len(samples), float(flow))
    if fault:
        fraction = samples / samples[-1]
        rate[(fraction >= .48) & (fraction < .73)] *= 0.50
    return {
        "kind": "pack", "case_id": opaque(label), "program": program, "release": release, "age": age,
        "time_s": samples.tolist(), "flow_L_min": rate.tolist(), "current_A": current.tolist(),
        "inlet_C": float(inlet), "ambient_C": float(ambient), "initial_C": float(ambient if initial is None else initial),
        "soc0": soc, "request_safe_rate": request_safe,
    }


def hidden_pack():
    specs = [
        ("nom-a", ("nominal", "inverse"), ("Aurora", 25, 24, 3.60, 32, "pulse")),
        ("nom-b", ("nominal", "entropy"), ("Boreal", 24, 20, 2.70, 27, "pulse")),
        ("nom-c", ("nominal", "corrected"), ("Atlas", 29, 25, 3.20, 36, "UDDS")),
        ("cold-a", ("cold",), ("Boreal", -10, -9, 3.25, 33, "US06")),
        ("cold-b", ("cold",), ("Boreal", 0, -1, 2.90, 37, "LA92")),
        ("cold-c", ("cold", "corrected"), ("Boreal", -6, -8, 5.15, 29, "US06")),
        ("fast-a", ("fast", "safety", "inverse"), ("Aurora", 40, 33, 2.20, -70, "charge")),
        ("fast-b", ("fast", "safety"), ("Aurora", 42, 36, 1.75, -65, "charge")),
        ("fast-c", ("fast",), ("Aurora", 40, 38, 4.05, -69, "charge")),
        ("flow-a", ("flow", "corrected"), ("Aurora", 28, 20, 1.20, 40, "pulse")),
        ("flow-b", ("flow",), ("Boreal", 10, 8, 6.50, 36, "pulse")),
        ("aged-a", ("aged", "safety"), ("Atlas", 40, 32, 2.65, -62, "charge")),
        ("aged-b", ("aged",), ("Atlas", 33, 24, 2.25, 52, "hill")),
        ("aged-c", ("aged", "inverse"), ("Atlas", 24, 20, 3.42, 52, "US06")),
        ("hill-a", ("hill", "fault"), ("Atlas", 31, 24, 3.75, 69, "hill")),
        ("hill-b", ("hill", "fault"), ("Atlas", 39, 32, 3.25, 63, "restart")),
        ("hill-c", ("hill", "fault"), ("Atlas", 36, 28, 6.30, 54, "hill")),
        ("entropy-d", ("entropy", "inverse"), ("Aurora", 32, 26, 2.05, 36, "pulse")),
    ]
    results = []
    for label, tags, args in specs:
        old = "aged" in tags or "hill" in tags
        charge = "fast" in tags or "safety" in tags
        duration = 360 if "hill" in tags else 300 if charge else 240
        spec = pack_case(label, *args, duration, age="mixed" if old else "new",
                         soc=0.23 if charge else 0.29 if "entropy" in tags else 0.62,
                         fault=old, request_safe="safety" in tags, initial=args[1] + (5 if charge else 0))
        if label == "hill-b":
            times = np.array(spec["time_s"])
            rates = np.array(spec["flow_L_min"])
            rates[(times >= 156) & (times < 216)] = 0.0
            spec["flow_L_min"] = rates.tolist()
        results.append(Scenario(spec, ("physics", *tags)))
    return results


def issued_cases():
    manifest = [
        (1, "commission", "Aurora", 24, 22, 2.15, 25, "pulse", {}),
        (1, "sensor-align", "Atlas", 23, 21, 1.70, 21, "pulse", {}),
        (2, "contact-a", "Aurora", 25, 23, 1.65, 36, "pulse", {}),
        (2, "contact-b", "Boreal", 25, 22, 3.23, 32, "pulse", {}),
        (2, "contact-c", "Atlas", 31, 25, 1.85, 39, "UDDS", {}),
        (3, "cold-commission", "Boreal", -10, -8, 3.15, 32, "US06", {}),
        (3, "hysteresis-b0", "Boreal", 0, -1, 2.80, 35, "LA92", {}),
        (3, "warm-b0", "Aurora", 40, 30, 3.45, -53, "charge", {"soc": .22}),
        (3, "wltp-warm", "Atlas", 38, 29, 3.15, 39, "WLTP", {}),
        (4, "cross-aurora", "Aurora", 40, 33, 2.65, -54, "charge", {"soc": .2}),
        (4, "cross-boreal", "Boreal", 0, -1, 2.65, 42, "pulse", {}),
        (5, "tabs-verify", "Atlas", 33, 26, 3.80, 52, "hill", {"age": "mixed", "fault": True}),
        (5, "tabs-recovery", "Atlas", 40, 33, 3.25, 56, "restart", {"age": "mixed", "fault": True}),
        (6, "readiness", "Aurora", 35, 24, 2.70, 41, "pulse", {}),
    ]
    return [(r, label, pack_case(label, program, ambient, inlet, flow, amps, profile, release=r, **extra))
            for r, label, program, ambient, inlet, flow, amps, profile, extra in manifest]
