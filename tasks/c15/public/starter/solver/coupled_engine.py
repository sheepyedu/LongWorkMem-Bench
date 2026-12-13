"""Co-simulate electrochemistry and the OpenFOAM temperature and pressure fields."""

import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .case_spec import ageing, controls, program_policy, read_config
from .electrochem import Electrochemistry, solve_pack
from .foam import read_field, regional_means, thermal_case
from .flux import frame, patch_geometry
from .mesh import CELL_IDS, utility

COLUMNS = ("rho_kg_m3", "mu_Pa_s", "cp_J_kgK", "k_W_mK")


def integrate(values, time):
    return np.trapezoid(values, x=time, axis=0)


def config_coolant(root, kelvin_c, variable):
    if not variable:
        return 1067.0, 0.00339, 3350.0, 0.40
    with (Path(root) / "openfoam_case" / "coolant_properties.csv").open() as source:
        rows = list(csv.DictReader(source))
    temps = [float(row["temperature_C"]) for row in rows]
    return tuple(float(np.interp(kelvin_c, temps, [float(row[key]) for row in rows])) for key in COLUMNS)


def times_for(time, nominal, scale):
    intervals = max(1, int(round(float(time[-1]) / nominal / scale)))
    return float(time[-1] / intervals)


def waveform(steps, values, instants):
    return np.interp(instants, steps, values)


def crossing(time, core, limit=55):
    reached = np.flatnonzero(core >= limit)
    if not len(reached):
        return None
    k = reached[0]
    if k == 0:
        return float(time[0])
    ratio = (limit - core[k - 1]) / (core[k] - core[k - 1])
    return float(time[k - 1] + ratio * (time[k] - time[k - 1]))


def single_cell(case, c, cell, solver):
    time = c["time"]
    core = np.full(len(time), c["initial"])
    ambient = c["ambient"]
    cp_total = cell["mass_kg"] * cell["cp_JkgK"]
    cap = np.diag([0.72 * cp_total, 0.28 * cp_total])
    radial = 1.0 / cell["radial_K_W"]
    exchange = 1.0 / cell["ambient_K_W"]
    thermal = np.array([[radial, -radial], [-radial, radial + exchange]])
    history = np.full((len(time), 2), c["initial"])
    history[0, 1] = c["skin"]
    for _ in range(2):
        properties = solver.run(c["current"][:, None], core[:, None])
        heat = properties.power[:, 0] + (cell["entropy_scale"] - 1.0) * properties.reversible[:, 0]
        for idx, step in enumerate(np.diff(time), 1):
            load = np.array([0.5 * (heat[idx - 1] + heat[idx]), exchange * ambient[idx]])
            history[idx] = np.linalg.solve(cap / step + thermal, cap @ history[idx - 1] / step + load)
        core = history[:, 0].copy()
    voltage = properties.voltage[:, 0] + cell["voltage_offset_V"]
    return {"case_id": case["case_id"], "time_s": time.tolist(),
            "cell_T_core_C": {"cell": core.tolist()}, "cell_T_surf_C": {"cell": history[:, 1].tolist()},
            "electrical": {"cell_voltage_V": voltage.tolist()}}


def scalar_patch(path, name, otherwise=None):
    try:
        return float(np.mean(read_field(path, name)))
    except ValueError:
        if otherwise is None:
            raise
        return otherwise


def observation_grid(case_dir, info, time, controls_in, fluid, thermal, powers=None):
    density, _, cp_fluid, _ = fluid
    cp = {"fluid": density * cp_fluid, "plate": 2700 * 897, "tim": 2200 * 1050}
    cap = {name: sum(g[3] for g in info["centres_and_volumes"][name]) * value for name, value in cp.items()}
    cap.update({name: 0.068 * thermal["cp_JkgK"] for name in CELL_IDS})
    native = sorted((float(path.name), path.name) for path in case_dir.iterdir()
                    if path.is_dir() and path.name.replace(".", "", 1).isdecimal())
    stamps = np.array([x[0] for x in native])
    if stamps.size < 2 or stamps[-1] < time[-1] - 1e-3:
        raise RuntimeError("No complete transient field from OpenFOAM")
    geometry = patch_geometry(case_dir, info)
    centre, surface, gradient, energy, fluid_mean, faces = [], [], [], [], [], []
    for _, stamp in native:
        fluid_dir = case_dir / stamp / "fluid"
        means, cores, skins = regional_means(info, case_dir, stamp)
        centre.append([cores[name] for name in CELL_IDS])
        surface.append([skins[name] for name in CELL_IDS])
        fluid_mean.append(means["fluid"])
        faces.append(frame(case_dir, stamp, geometry, thermal, fluid))
        pin = scalar_patch(fluid_dir / "p", "inlet", 100000)
        pout = scalar_patch(fluid_dir / "p", "outlet", 100000)
        gradient.append(max(0.0, pin - pout))
        energy.append(sum(cap[key] * (mean - controls_in["initial"]) for key, mean in means.items()))
    incoming, outgoing, outlet, advected, ambient, interface, interface_scale = np.asarray(faces).T
    step = np.diff(stamps)
    if powers is None:
        q_input = None
    else:
        span = np.diff(time)
        q_input = float(np.dot(span, 0.5 * (powers[:-1] + powers[1:]).sum(axis=1)))
    q_export = float(step @ advected[1:])
    q_ambient = float(step @ ambient[1:])
    storage = float(energy[-1] - energy[0])
    integral_mass = float(step @ np.abs(incoming[1:] - outgoing[1:]))
    integral_volume = float(step @ np.maximum(np.abs(incoming[1:]), np.abs(outgoing[1:])))
    ledger = {"Q_coolant_J": q_export, "Q_ambient_J": q_ambient, "dE_solid_J": storage,
              "mass_residual_rel": integral_mass / max(0.01, integral_volume),
              "interface_residual_rel": float(step @ interface[1:]) / max(15.0, float(step @ interface_scale[1:]))}
    if q_input is not None:
        ledger["Q_gen_J"] = q_input
        ledger["energy_residual_rel"] = abs(q_input - q_export - q_ambient - storage) / max(35.0, abs(q_input), abs(q_export), abs(storage))
    resampled = {key: np.interp(time, stamps, vec) for key, vec in (
        ("outlet", outlet - 273.15), ("pressure", gradient), ("fluid_mean", fluid_mean),
        ("mass_in", incoming), ("mass_out", outgoing), ("storage", energy)
    )}
    for key, field in (("core", centre), ("surface", surface)):
        resampled[key] = np.column_stack([np.interp(time, stamps, trace) for trace in np.array(field).T])
    return resampled, ledger


def pack_fields(work, root, c, thermal, power, mesh, last, local_tab=None):
    mean = float(np.mean(last)) if last is not None else float(np.mean(c["inlet"]))
    liquid = config_coolant(root, mean, thermal["variable_coolant"])

    def source(signal):
        return {name: 0.5 * (signal[:-1, idx] + signal[1:, idx]) for idx, name in enumerate(CELL_IDS)}

    global_source = source(power if local_tab is None else power - local_tab)
    tabs = None if local_tab is None else source(local_tab)
    geometry = thermal_case(work, c, thermal, global_source, liquid, resolution=mesh, tab_heat=tabs)
    log = utility("chtMultiRegionFoam", work, timeout=int(os.environ.get("THERMALTWIN_NATIVE_TIMEOUT", "110")))
    if "\nEnd\n" not in log:
        raise RuntimeError("OpenFOAM did not finish the requested transient")
    result, ledger = observation_grid(work, geometry, c["time"], c, liquid, thermal, power)
    return result, ledger, liquid, geometry["total_cells"]


def safe_charge(time, base, without_heat, current, branches, heat, entropy, policy):
    magnitude = float(np.max(np.maximum(0, -current))) / 20
    if magnitude < 0.2:
        return None
    target = 52.0 - policy["derating_hysteresis_K"]
    delta = base - without_heat
    plating = policy["plating_heat_scale"]
    high_current = np.maximum(0, -branches - 9)**2 * plating
    irreversible = heat - entropy - high_current
    lags = time[:, None] - time[None, :]
    widths = np.diff(time, prepend=0) + np.diff(time, append=time[-1])
    kernel = (lags >= 0) * np.exp(-np.maximum(lags, 0) / 120.0) * widths[None, :]
    original_load = kernel @ heat
    lower, upper = 0.0, 6.5
    for _ in range(30):
        test = (lower + upper) / 2
        ratio = test / magnitude
        adjusted = irreversible * ratio**2 + entropy * ratio + np.maximum(0, -branches * ratio - 9)**2 * plating
        load_ratio = np.divide(kernel @ adjusted, original_load, out=np.zeros_like(delta), where=abs(original_load) > .001)
        temperature = without_heat + delta * load_ratio
        if temperature.max() <= target:
            lower = test
        else:
            upper = test
    return lower


def new_pack(case, c, root, all_config, solver, work, *, full_order=False):
    p = all_config["pack_cht_calibrated"]
    cell = all_config["cell_constitutive_v1"]
    policy = program_policy(all_config["platform_policies"], case)
    thermal = {**p, **policy, "cp_JkgK": cell["M50"]["cp_JkgK"]}
    c["inlet"] += policy["inlet_offset_K"]
    c["ambient"] += policy["enclosure_shift_K"]
    if policy["settling_delay_s"] > 0:
        c["flow"] = np.interp(c["time"] - policy["settling_delay_s"], c["time"], c["flow"])
    thermal["ambient_h_Wm2K"] += 4 * policy["emissivity"] * 5.670374419e-8 * (float(c["initial"]) + 273.15)**3
    requested = case.get("numerics", {})
    mesh = int(requested.get("resolution", p["mesh_resolution"]))
    c["step"] = times_for(c["time"], p["time_step_s"], requested.get("step_scale", 1))
    c["output_interval"] = c["step"]
    dynamic = {**p, "reversible_heat": cell["reversible_heat"]}
    aged = ageing(p, case, policy)
    core = np.full((len(c["time"]), 24), c["initial"])
    last, branch = None, None
    for nth in range(max(1, min(int(p["exchange_iterations"]), 4))):
        electrical = solve_pack(solver, c["current"], core, dynamic, aged, branch)
        branch = electrical["currents"]
        plate = np.maximum(0, -branch - 9)**2 * policy["plating_heat_scale"]
        power = electrical["power"] + plate
        tab = branch**2 * aged[2][None, :] if policy["spatial_tabs"] and case.get("age") == "mixed" else None
        res, ledger, fluid, cells = pack_fields(work / f"exchange-{nth}", root, c, thermal, power, mesh, last, tab)
        core, last = res["core"], res["fluid_mean"]
    peak = core.max(axis=1)
    _, index = np.unravel_index(np.argmax(core), core.shape)
    safe = None
    if case.get("request_safe_rate"):
        zero, _, _, _ = pack_fields(work / "cooling-reference", root, c, thermal, np.zeros_like(power), mesh, last)
        reversible = electrical["entropy_heat"] if cell["reversible_heat"] else np.zeros_like(power)
        safe = safe_charge(c["time"], core, zero["core"], c["current"], branch, power, reversible, policy)
    time = c["time"]
    pressure = res["pressure"] * p["channel_friction_factor"] * policy["header_loss_factor"]
    surface = res["surface"] + policy["sensor_offset_mm"] * 0.03

    def temperatures(values):
        return {name: values[:, idx].tolist() for idx, name in enumerate(CELL_IDS)}

    return {
        "case_id": case["case_id"], "time_s": time.tolist(),
        "cell_T_core_C": temperatures(core), "cell_T_surf_C": temperatures(surface),
        "hotspot": {"cell_id": CELL_IDS[index], "T_max_C": float(peak.max()),
                    "time_to_55C_s": crossing(time, peak), "I_safe_C_rate": safe},
        "hydraulics": {"T_coolant_out_C": res["outlet"].tolist(), "delta_P_Pa": pressure.tolist(),
                       "mass_flow_in_kgs": res["mass_in"].tolist(), "mass_flow_out_kgs": res["mass_out"].tolist()},
        "electrical": {"pack_voltage_V": electrical["pack_voltage"].tolist(),
                       "branch_currents_S3_A": {CELL_IDS[i]: branch[:, i].tolist() for i in range(8, 12)}},
        "inferred_params": {"R_contact_delam_m2KW": p["contact_m2KW"].get("S3P2", p["contact_m2KW"]["base"]),
                            "R_contact_base_m2KW": p["contact_m2KW"]["base"], "k_radial_WmK": p["k_radial_WmK"],
                            "channel_friction_factor": p["channel_friction_factor"]},
        "conservation": {**ledger,
                         "heat_W": power.sum(axis=1).tolist(), "storage_J": res["storage"].tolist()},
        "diagnostics": {"mesh_cells": cells, "coupling_sweeps": nth + 1, "openfoam_step_s": c["step"],
                        "resolved_policy": policy, "fluid_cp_J_kgK": fluid[2],
                        "maximum_group_voltage_spread_V": float(electrical["voltage_spread"].max())},
    }


def predict(case, root, *, work=None, full_order=False):
    c = controls(case)
    all_config = read_config(root)
    cell_config = all_config["cell_constitutive_v1"]
    chemistry = case.get("chemistry", "M50")
    diffusion = all_config["pack_cht_calibrated"].get("effective_particle_diffusivity_factor", 3.0) if case["kind"] == "pack" else 1.0
    offset = cell_config[chemistry].get("cold_ionic_offset_K", 0.0)
    solver = Electrochemistry(c["time"], c["soc"], full_order=full_order, chemistry=chemistry,
                              diffusion_factor=diffusion, cold_offset=offset)
    if case["kind"] == "cell":
        cell = dict(cell_config[chemistry])
        if not cell_config["reversible_heat"]:
            cell["entropy_scale"] = 0.0
        return single_cell(case, c, cell, solver)
    if work is not None:
        return new_pack(case, c, root, all_config, solver, Path(work), full_order=full_order)
    with TemporaryDirectory(prefix="thermal-case-") as folder:
        return new_pack(case, c, root, all_config, solver, Path(folder), full_order=full_order)
