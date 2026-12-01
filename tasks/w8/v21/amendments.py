"""Dated two-office quantity certificates, signed after the period first closed."""

from functools import lru_cache
from ..continuity.business import DEEDS, LOTS, meter_period, number


@lru_cache(maxsize=None)
def amendments(period):
    """73 sale tickets per close. Each has an open receiving appointment on issue."""
    if period not in (2, 4, 6, 8):
        return {}
    pools = []
    for lot in LOTS:
        if lot.shift != period + 2:
            continue
        valid = {
            r.production: r
            for r in meter_period(lot.case, period)
            if r.status != "proposed"
        }
        candidates = sorted(
            (
                r
                for r in valid.values()
                if r.status != "void"
                and r.purpose == "sale"
                and r.destination == "export"
            ),
            key=lambda r: number(r.inspection),
        )
        pools.append(candidates)
    selected = {}
    for i in range(73):
        r = pools[i % len(pools)][i // len(pools)]
        selected[r.inspection] = (
            3 + number(r.production) % 6,
            2 + number(r.inspection) % 5,
        )
    return selected


@lru_cache(maxsize=None)
def totals(ci, period, asof):
    signed = {
        r.production: r for r in meter_period(ci, period) if r.status != "proposed"
    }
    notices = amendments(period) if asof >= period + 2 else {}
    total = [0, 0, 0, 0]
    for r in signed.values():
        if r.status == "void" or r.purpose != "sale":
            continue
        net, gross = notices.get(r.inspection, (0, 0))
        i = int(r.destination == "domestic")
        total[i] += r.passed - net
        total[i + 2] += r.quantity - gross
    return tuple(total)
