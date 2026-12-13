"""Lossless hourly DC optimal power flow for the fictional four-bus system."""

from dataclasses import dataclass
from math import isfinite
from typing import Mapping

import numpy as np
from scipy.optimize import linprog

ZONES = ("North", "Metro", "Coastal", "West")


@dataclass(frozen=True)
class Unit:
    name: str
    zone: str
    mw: int
    offer: int


UNITS = (
    Unit("G-North-1", "North", 1480, 38),
    Unit("G-North-2", "North", 360, 40),
    Unit("G-Metro-3", "Metro", 320, 46),
    Unit("G-Metro-4", "Metro", 260, 52),
    Unit("G-Coastal-5", "Coastal", 240, 14),
    Unit("G-Coastal-6", "Coastal", 190, 41),
    Unit("G-West-1", "West", 180, 44),
    Unit("G-West-8", "West", 620, 34),
)

# Source, sink, MW per radian, static MW. N-M is the industrial load pocket.
LINES = (("North", "Metro", 6000, 1200), ("West", "North", 3400, 490),
         ("Coastal", "West", 2200, 350), ("North", "Coastal", 3000, 410))
HAZARDS = frozenset(("G-North-2", "G-Metro-4"))
UNIT_IDS = frozenset(u.name for u in UNITS)


def nm_rating(temp_c, effective, derate=0.22):
    if not isfinite(temp_c) or not 0 <= derate <= 1:
        raise ValueError("Invalid ambient temperature or derate")
    return 1200 * (1 - derate) if effective and (temp_c < -12 or temp_c > 38) else 1200


def availability(*, winter_event, repaired, ceiling):
    """Enforce actual outages even when the submitted schedule anticipates more MW."""
    if repaired is not None and repaired not in UNIT_IDS:
        raise ValueError("Unknown repair")
    if ceiling.keys() - UNIT_IDS:
        raise ValueError("Unknown scheduled unit")
    result = []
    for unit in UNITS:
        limit = ceiling.get(unit.name, unit.mw)
        if not isfinite(limit) or not 0 <= limit <= unit.mw:
            raise ValueError(f"Invalid release for {unit.name}")
        offline = winter_event and unit.name in HAZARDS and unit.name != repaired
        result.append(0 if offline else limit)
    return result


def _matrices():
    # Variables: eight dispatches, four unserved loads, four phase angles.
    generators = np.zeros((4, len(UNITS)))
    for i, unit in enumerate(UNITS):
        generators[ZONES.index(unit.zone), i] = 1
    incidence = np.zeros((4, len(LINES)))
    for i, (source, sink, _, _) in enumerate(LINES):
        incidence[ZONES.index(source), i] = 1
        incidence[ZONES.index(sink), i] = -1
    flows = np.diag([line[2] for line in LINES]) @ incidence.T
    nodal = np.hstack((generators, np.eye(4), -incidence @ flows))
    line_rows = np.pad(flows, ((0, 0), (len(UNITS) + 4, 0)))
    return nodal, np.vstack((line_rows, -line_rows)), flows


BALANCE, LINE_BOUNDS, FLOWS = _matrices()


@dataclass(frozen=True)
class Clearing:
    generation: dict[str, float]
    unmet: dict[str, float]
    lmp: dict[str, float]
    flow: dict[str, float]
    production_cost: float


def clear_hour(load: Mapping[str, float], *, temp_c: float, effective: bool,
               winter_event=False, repaired=None, ceiling=None, scarcity_price=3800.0,
               derate=0.22, gas_offer=None, fuel_index=1.):
    """Clear a one-hour interval. Battery withdrawals/injections enter net zone load."""
    if set(load) != set(ZONES):
        raise ValueError("A net load for each zone is required")
    demand = [load[z] for z in ZONES]
    if any(not isfinite(v) or v < 0 for v in demand):
        raise ValueError("Net load must be finite and nonnegative")
    if not isfinite(scarcity_price) or scarcity_price <= max(u.offer for u in UNITS):
        raise ValueError("Scarcity offer must exceed generation offers")
    limits = [nm_rating(temp_c, effective, derate), *[line[3] for line in LINES[1:]]]
    caps = availability(winter_event=winter_event, repaired=repaired, ceiling=ceiling or {})
    bounds = [(0, cap) for cap in caps + demand] + [(0, 0)] + [(None, None)] * 3
    if not isfinite(fuel_index) or not 0.1<=fuel_index<=4:
        raise ValueError("Fuel index is outside the cleared bid scale")
    offers = [u.offer*fuel_index for u in UNITS]
    if gas_offer is not None:
        if not isfinite(gas_offer) or not 0 <= gas_offer < scarcity_price:
            raise ValueError("Invalid delivered gas offer")
        for i, unit in enumerate(UNITS):
            if unit.zone == "North":
                offers[i] = gas_offer + (unit.offer-38)
    solved = linprog(offers + [scarcity_price] * 4 + [0] * 4, A_eq=BALANCE, b_eq=demand,
                     A_ub=LINE_BOUNDS, b_ub=limits * 2, bounds=bounds, method="highs-ds")
    if not solved.success:
        raise RuntimeError(solved.message)
    dispatch = solved.x[:len(UNITS)]
    flows = FLOWS @ solved.x[-4:]
    return Clearing(dict(zip((u.name for u in UNITS), dispatch)),
                    dict(zip(ZONES, solved.x[len(UNITS):-4])),
                    dict(zip(ZONES, solved.eqlin.marginals)),
                    dict(zip((f"{a}-{b}" for a, b, _, _ in LINES), flows)),
                    float(np.dot(dispatch, offers)))

