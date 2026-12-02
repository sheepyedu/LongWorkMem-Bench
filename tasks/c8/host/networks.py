"""Fixed synthetic utility districts with independently sampled equipment inventories."""

from dataclasses import dataclass
from hashlib import sha256

import numpy as np
import pandapipes as pipes
import pandapower as power
from pandapipes.std_types.std_type_class import PumpStdType


DISTRICTS = {
    "alpha": (32, 12), "beta": (35, 14), "gamma": (36, 15),
    "delta": (39, 16), "epsilon": (42, 18),
}


def stream(zone, name):
    tag = f"sectortwin/1/17217/{zone}/{name}"
    return np.random.default_rng(int.from_bytes(sha256(tag.encode()).digest()[:8], "big"))


@dataclass
class Electric:
    net: object
    buildings: np.ndarray
    nameplate_mw: np.ndarray
    heat_pump: int
    pump: int
    solar: int
    battery: int
    ties: tuple
    cold_resistance: np.ndarray


def electric(zone):
    count, _ = DISTRICTS[zone]
    rng = stream(zone, "substation")
    net = power.create_empty_network(sn_mva=10, f_hz=50, add_stdtypes=False)
    for i in range(count):
        power.create_bus(net, vn_kv=110 if i == 0 else 20, name=f"BUS_N{i:02}")
    power.create_ext_grid(net, 0, vm_pu=1.018)
    power.create_transformer_from_parameters(net, 0, 1, 10, 110, 20, 0.55, 8.1,
        11, 0.11, tap_side="hv", tap_neutral=0, tap_min=-5, tap_max=5,
        tap_step_percent=1.0, tap_pos=0, tap_changer_type="Ratio", oltc=True)
    branches = []
    for end in range(2, count):
        start = 1 if end < 6 else end - 4
        branches.append((start, end))
    tails = rng.permutation(np.arange(count-6, count))
    branches.extend((int(tails[i]), int(tails[i+1])) for i in (0, 2, 4))
    branches.extend([(6, count-3), (9, count-5)])
    for i, (a, b) in enumerate(branches):
        power.create_line_from_parameters(net, a, b, float(rng.uniform(0.45, 1.65)),
            float(rng.uniform(0.24, 0.45)) * (1.55 if i == 6 else 1),
            float(rng.uniform(0.13, 0.22)), float(rng.uniform(85, 140)),
            float(rng.uniform(0.12, 0.22))*(.74 if i==6 else 1.), name=f"LN_{i:02}")
    ties = tuple(net.line.index[-3:])
    power.create_switch(net, branches[-1][0], ties[-1], et="l", closed=zone in ("beta", "epsilon"))
    power.create_switch(net, branches[-2][0], ties[-2], et="l", closed=zone != "delta")
    buildings = []
    load = rng.uniform(0.09, 0.2, count-2)
    for bus, mw in zip(range(2, count), load):
        buildings.append(power.create_load(net, bus, p_mw=mw, q_mvar=mw*0.26))
    hp = power.create_load(net, count-2, p_mw=0.25, q_mvar=0.04, name="compressor")
    pump = power.create_load(net, 11, p_mw=0.006, q_mvar=0.001)
    sun = power.create_sgen(net, count-5, p_mw=0.4, q_mvar=0, name="roof plant")
    battery = power.create_sgen(net, 8, p_mw=0, q_mvar=0)
    power.create_gen(net, count-3, p_mw=0.7, vm_pu=1.002, min_q_mvar=-0.5,
                     max_q_mvar=0.5, name="cogenerator")
    return Electric(net, np.array(buildings), load, hp, pump, sun, battery, ties,
                    net.line.r_ohm_per_km.to_numpy(copy=True))


@dataclass
class Heat:
    net: object
    half: int
    exchangers: tuple
    bypass: int
    pump_curve: PumpStdType


def heat(zone):
    _, half = DISTRICTS[zone]
    rng = stream(zone, "district heat")
    net = pipes.create_empty_network(fluid="water", add_stdtypes=False)
    for i in range(2 * half):
        pipes.create_junction(net, pn_bar=5, tfluid_k=343 if i < half else 324,
                              name=f"JUNC_H{i:02}")
    # The two distribution rings close through six customer substations and the plant.
    for offset in (0, half):
        for i in range(half):
            scale = 4.8 if i == 3 or (zone == "epsilon" and i % 3 == 0) else 1
            pipes.create_pipe_from_parameters(net, offset+i, offset+(i+1) % half,
                length_km=float(rng.uniform(0.10, 0.25)), inner_diameter_mm=135,
                k_mm=0.14*scale, u_w_per_m2k=float(rng.uniform(0.55, 1.1)), sections=3,
                text_k=282, name=f"PIPE_E{offset+i:02}")
    pipes.create_pipe_from_parameters(net, 2, half-3, length_km=0.35,
        inner_diameter_mm=95, k_mm=0.20, sections=2, u_w_per_m2k=0.8, text_k=282)
    exchangers = tuple(np.linspace(1, half-2, 6, dtype=int).tolist())
    for i in exchangers:
        pipes.create_heat_consumer(net, i, half+i, controlled_mdot_kg_per_s=2.2,
                                   qext_w=150000)
    bypass = pipes.create_valve(net, half-2, half*2-2, et="ju", inner_diameter_mm=25,
        loss_coefficient=45, opened=True)
    coeff = np.array([-0.000045, -0.0022, 1.65])
    curve = PumpStdType("station duty", coeff)
    pipes.create_circ_pump_const_pressure(net, half, 0, p_flow_bar=5.4, plift_bar=1.45,
                                          t_flow_k=344, type="pt")
    # Orient the surveyed pipes along commissioned flow. Reversing the drawing
    # arrow changes only its sign convention, never the ends or the impedance.
    pipes.pipeflow(net, mode="hydraulics", friction_model="nikuradse", use_numba=False,
                   max_iter_hyd=80)
    reversed_flow = net.res_pipe.mdot_from_kg_per_s < 0
    net.pipe.loc[reversed_flow, ["from_junction","to_junction"]] = net.pipe.loc[
        reversed_flow, ["to_junction","from_junction"]].to_numpy()
    return Heat(net, half, exchangers, bypass, curve)
