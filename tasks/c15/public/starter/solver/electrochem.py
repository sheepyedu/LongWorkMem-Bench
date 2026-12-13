"""PyBaMM voltage and heat with equal potential across the four parallel cells."""

from dataclasses import dataclass
import os

import numpy as np

os.environ.setdefault("PYBAMM_DISABLE_TELEMETRY", "true")


@dataclass
class ElectricalResult:
    voltage: np.ndarray
    power: np.ndarray
    reversible: np.ndarray


def profile(time, name):
    import pybamm

    amplitudes = [pybamm.InputParameter(f"{name}_{idx}") for idx in range(len(time))]
    value = amplitudes[0]
    for idx, (start, stop) in enumerate(zip(time, time[1:])):
        ramp = pybamm.minimum(1, pybamm.maximum(0, (pybamm.t - start) / (stop - start)))
        value += (amplitudes[idx + 1] - amplitudes[idx]) * ramp
    return value


class Electrochemistry:
    def __init__(self, time, initial_soc, *, full_order=False, chemistry="M50", threads=4,
                 diffusion_factor=1.0, cold_offset=0.0):
        import pybamm

        self.time = np.asarray(time, dtype=float)
        options = {"thermal": "isothermal", "calculate heat source for isothermal models": "true"}
        model_type = pybamm.lithium_ion.DFN if full_order else pybamm.lithium_ion.SPMe
        raw = model_type(options=options)
        # The bench imposes virtual current profiles over a bounded SOC band.
        # Return the whole simulated trace, including voltage overshoot.
        raw.events = [event for event in raw.events if "voltage" not in event.name.lower()]
        values = pybamm.ParameterValues("ORegan2022")
        values.set_initial_state(initial_soc, options=raw.options)
        if diffusion_factor != 1.0:
            for electrode in ("Negative", "Positive"):
                key = f"{electrode} particle diffusivity [m2.s-1]"
                function = values[key]
                values.update({key: lambda sto, temp, native=function: diffusion_factor * native(sto, temp)})
        values.update({
            "Current function [A]": profile(self.time, "applied_A"),
            "Ambient temperature [K]": profile(self.time, "core_K"),
            "Initial temperature [K]": 298.15,
        })
        self.capacity_scale = 5.0 / 3.0 if chemistry == "HG2" else 1.0
        self.cold_offset = cold_offset
        solver_options = {"num_threads": threads, "num_solvers": threads}
        self.solver = pybamm.IDAKLUSolver(atol=1e-6, rtol=1e-5, options=solver_options)
        simulation = pybamm.Simulation(raw, parameter_values=values, solver=self.solver,
                                      var_pts={"x_n": 9, "x_s": 5, "x_p": 9, "r_n": 12, "r_p": 12})
        simulation.build()
        self.model = simulation.built_model

    def run(self, currents, temperatures):
        currents, temperatures = np.asarray(currents, dtype=float), np.asarray(temperatures, dtype=float)
        if currents.shape != temperatures.shape or currents.ndim != 2 or currents.shape[0] != len(self.time):
            raise ValueError("Expected matched current and core temperature histories")
        effective = temperatures + self.cold_offset * np.clip((20.0 - temperatures) / 30.0, 0.0, 1.2)
        cases = [{**{f"applied_A_{k}": value * self.capacity_scale for k, value in enumerate(i)},
                  **{f"core_K_{k}": value + 273.15 for k, value in enumerate(t)}}
                 for i, t in zip(currents.T, effective.T)]
        result = self.solver.solve(self.model, t_eval=self.time, t_interp=self.time, inputs=cases)
        answers = [result] if len(cases) == 1 and not isinstance(result, list) else result

        def trace(answer, variable):
            if answer.t[-1] < self.time[-1] - 1e-6:
                raise RuntimeError(f"PyBaMM ended at {answer.t[-1]:.4g} s")
            return np.interp(self.time, answer.t, np.asarray(answer[variable].entries).reshape(-1))

        return ElectricalResult(
            np.column_stack([trace(item, "Terminal voltage [V]") for item in answers]),
            np.column_stack([trace(item, "Total heating [W]") for item in answers]) / self.capacity_scale,
            np.column_stack([trace(item, "Reversible heating [W]") for item in answers]) / self.capacity_scale,
        )


def share_current(pack_current, open_potential, resistance):
    """Solve one terminal voltage per series group using Kirchhoff's law."""
    shaped = open_potential.reshape(-1, 6, 4)
    conductance = 1.0 / resistance.reshape(-1, 6, 4)
    voltage = ((shaped * conductance).sum(axis=2) - np.asarray(pack_current)[:, None]) / conductance.sum(axis=2)
    branch = (shaped - voltage[:, :, None]) * conductance
    return branch.reshape(-1, 24), voltage.sum(axis=1)


def effective_resistance(temperatures, material, ageing, bus):
    reference = material["resistance_ohm"]
    gradient = material["resistance_temp_K"]
    return reference * ageing[None, :] * np.exp(gradient * (1 / (temperatures + 273.15) - 1 / 298.15)) + bus


def solve_pack(chemistry, currents, temperature, material, age, last=None):
    """Exchange temperature and power over the waveform, retaining branch state."""
    factor, capacity, bus = age
    resistance = effective_resistance(temperature, material, factor, bus)
    total = np.asarray(currents)
    nominal = np.broadcast_to(total[:, None] / 4, temperature.shape).copy()
    branch = nominal if last is None else last.copy()
    for _ in range(2 if material["current_sharing"] else 1):
        response = chemistry.run(branch / capacity[None, :], temperature)
        estimate = response.voltage + branch * (resistance - bus[None, :])
        if not material["current_sharing"]:
            break
        target, _ = share_current(total, estimate, resistance)
        difference = (target - nominal).reshape(-1, 6, 4)
        scale = np.minimum(1.0, 3.2 / np.maximum(3.2, np.abs(difference).max(axis=2)))
        target = nominal + (difference * scale[:, :, None]).reshape(-1, 24)
        # Relax the electrical fixed point before feeding it back into the
        # differential states. The projection preserves group current sums.
        branch = 0.65 * target + 0.35 * branch
    response = chemistry.run(branch / capacity[None, :], temperature)
    film = material["resistance_ohm"] * np.maximum(0, factor - 1.0)
    voltage = response.voltage - branch * (bus + film)[None, :]
    electrical = voltage.reshape(-1, 6, 4).mean(axis=2).sum(axis=1)
    heat = response.power + branch**2 * (bus + film)[None, :]
    if not material["reversible_heat"]:
        heat -= response.reversible
    return {"currents": branch, "pack_voltage": electrical, "power": heat,
            "entropy_heat": response.reversible, "voltage_spread": np.ptp(voltage.reshape(-1, 6, 4), axis=2)}
