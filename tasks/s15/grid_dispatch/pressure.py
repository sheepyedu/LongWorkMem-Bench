"""Versioned commercial schedules and operating bands for the pressure edition."""

from functools import lru_cache
import numpy as np

from .domain import FIRST, PHASE_HOURS, PHASES, WINDOWS, index

RESERVE_MIN = 4
RESERVE_MAX = 24
ENERGY_CAP_LIMIT_MW = 600
CONTRACT_ZONES = ("N", "C", "W", "S")


@lru_cache(maxsize=512)
def offer(case, start, zone):
    """Offers depend only on data released before the current commitment."""
    if start == WINDOWS[-1][0]:
        return {}
    area = CONTRACT_ZONES.index(zone)
    history = case.market[index(start - 16):index(start - 2), area, 1].reshape(-1, 24)
    gas = case.gas[start-FIRST]
    result = {}
    for phase, (lo, hi) in zip(PHASES, PHASE_HOURS):
        historical = float(np.nanmedian(history[:, lo:hi]))
        strike = round(max(30, min(96, 22 + .34 * historical + 2 * gas + (phase == "peak") * 7)), 2)
        premium = round(1.8 + (phase == "peak") * 2.5 + area * .35 + historical * .018, 2)
        result[phase] = {"strike_usd_mwh": strike, "premium_usd_mwh": premium,
                         "maximum_mw": ENERGY_CAP_LIMIT_MW,
                         "historical_rt_usd_mwh": round(historical, 2)}
    return result


def cap_settlement(quantity, strike, premium, purchases, cash):
    """Coverage is limited to purchases, and the premium applies to all booked MW."""
    unit_cost = cash / purchases if purchases > 1e-7 else 0.
    credit = min(quantity, max(0., purchases)) * max(0., unit_cost - strike)
    return credit - quantity * premium


def scheduled_traction_mw(day, hour):
    """Published four-hour portfolio nominations, on top of the source replay."""
    result = np.zeros(4)
    if 16 <= hour < 20:
        if any(a <= day <= b for a,b in ((48,53),(160,165),(212,218),(302,308),(346,352))):
            result[1], result[3] = 35., 50.
    return result
