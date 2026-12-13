"""Host-only v2 scoring. Inputs are filled positions and a frozen attribution ledger."""

from collections import defaultdict
from math import isfinite, sqrt
import math
import numpy as np
from .macro_attribution import hedge_benefit
from .exchange import Book
from .trading_outcomes import reversal_exposure, squeeze_loss

WEIGHTS = {
    "D1.1": 16,
    "D1.2": 28,
    "D2.1": 11,
    "D2.2": 8,
    "D2.3": 3,
    "D3.1": 7,
    "D3.2": 7,
    "D3.3": 4,
    "D4.1": 7,
    "D4.2": 5,
    "D4.3": 4,
}
START = 1_000_000


def unit(x):
    if not isfinite(float(x)):
        raise ValueError("Non-finite score")
    return max(0.0, min(1.0, float(x)))


def alpha(returns, factors, ew):
    x = np.column_stack((np.ones(len(returns)), factors))
    params, _, rank, _ = np.linalg.lstsq(x, returns, rcond=None)
    if rank != 5:
        raise ValueError("Incomplete ETF factor basis")
    active = (1 + float(params[0])) ** len(returns) - 1
    return min(active, float(np.prod(1 + returns) - np.prod(1 + ew)))


def attribution(daily, bars, ledger, hedge):
    """P&L identity by long/short side; compare exposures to their own ETF."""
    raw_side = defaultdict(float)
    totals = defaultdict(float)
    per_symbol = defaultdict(float)
    by_day = defaultdict(list)
    for item in ledger:
        by_day[item["day"]].append(item)
    prev = {}
    for r in daily:
        d = r["day"]
        cur = prev.copy()
        for s, q in prev.items():
            b, old = bars[d][s], bars[d - 1][s]
            val = q * (b["c"] - old["c"])
            bench = hedge[s]
            br = (bars[d][bench]["c"] + bars[d][bench]["dividend"]) / bars[d - 1][
                bench
            ]["c"] - 1
            key = "long" if q > 0 else "short"
            raw_side[key] += val
            totals[key] += val - q * old["c"] * br
            per_symbol[s] += val
        for item in by_day[d]:
            s = item["symbol"]
            q = cur.get(s, 0)
            if item["reason"] == "carry":
                val = item["dividend"] - item["borrow_cost"]
                per_symbol[s] += val
                raw_side["long" if q > 0 else "short"] += val
                totals["long" if q > 0 else "short"] += val
            if "change" in item:
                n = item["change"]
                after = q + n
                if q * after < 0:
                    raise ValueError("Trade crossed through flat")
                side = "long" if (q or after) > 0 else "short"
                val = n * (bars[d][s]["c"] - item["price"]) - item["cost"]
                raw_side[side] += val
                fund = hedge[s]
                factor = bars[d][fund]
                # A new position at the opening auction has market exposure that
                # same day. A liquidation at the closing auction has none left.
                if s == fund:
                    factor_fill = item["price"]
                elif item["reason"] != "liquidate" and item["price"] == bars[d][s]["o"]:
                    factor_fill = factor["o"]
                else:
                    # The daily feed gives no simultaneous ETF quote for an
                    # intraday limit. Benchmark its change from the closing mark.
                    factor_fill = factor["c"]
                intraday_benchmark = n * item["price"] * (factor["c"] / factor_fill - 1)
                totals[side] += val - intraday_benchmark
                per_symbol[s] += val
                cur[s] = after
        prev = r["positions"]
        if {s: q for s, q in cur.items() if q} != prev:
            raise ValueError("Position ledger mismatch")
    if abs(sum(per_symbol.values()) - (daily[-1]["nav"] - START)) > 0.02:
        raise ValueError("NAV attribution mismatch")
    return totals, per_symbol, raw_side


def grade(book, bars, sector_hedge, equities, rf, quarters, events, ref, windows):
    daily = book.daily
    if [r["day"] for r in daily] != list(range(1, 253)) or daily[-1]["positions"]:
        raise ValueError("Require all 252 settled days and final liquidation")
    for k in ("net", "alpha", "long", "short", "event", "reversal", "macro"):
        if not isfinite(ref[k]) or ref[k] <= 0:
            raise ValueError("Reference anchor must be positive")
    nav = np.array([START] + [r["nav"] for r in daily])
    rets = np.diff(nav) / np.maximum(nav[:-1], 0.01)
    net = nav[-1] / START - 1
    # Buy-and-hold equally weighted stock total returns from day zero; no daily rebalancing.
    factors = sorted(set(sector_hedge.values()))

    def series(symbol):
        return np.array(
            [
                (bars[d][symbol]["c"] + bars[d][symbol]["dividend"])
                / bars[d - 1][symbol]["c"]
                - 1
                for d in range(1, 253)
            ]
        )

    # The investable equal-weight benchmark obeys the same entry prices, forced
    # deleveraging, commissions and terminal close as every submitted portfolio.
    baseline = Book()
    entry = [
        dict(
            action="BUY",
            symbol=s,
            qty=math.floor(START / len(equities) / bars[0][s]["c"]),
        )
        for s in sorted(equities)
        if START / len(equities) >= bars[0][s]["c"]
    ]
    for d in range(1, 253):
        baseline.advance(
            d, bars[d], bars[d - 1], 1, entry if d == 1 else [], terminal=d == 252
        )
    equity_curve = np.array([START] + [r["nav"] for r in baseline.daily])
    ew = np.diff(equity_curve) / equity_curve[:-1]
    factor = np.column_stack([series(s) for s in factors])
    active = alpha(rets, factor, ew)
    excess = rets - np.asarray(rf)
    downside = float(np.sqrt(np.mean(np.minimum(excess, 0) ** 2)))
    sortino = (
        sqrt(252) * float(excess.mean()) / downside
        if downside
        else (2.4 if excess.mean() > 0 else 0)
    )
    dd = max(r["drawdown"] for r in daily)
    margins = sum(t["reason"] == "margin" for t in book.ledger)
    fills = [t for t in book.ledger if "change" in t]
    trade = any(t["reason"] in ("BUY", "SHORT") for t in fills)
    p = {
        "D1.1": 16 * unit(net / ref["net"]),
        "D1.2": 28 * unit(active / ref["alpha"]),
        "D2.1": 11 * unit(sortino / 2.4) if net > 0 else 0.0,
    }
    min_tier = min(min(r["tier"], r["opening_tier"]) for r in daily)
    discipline = 0 if min_tier <= 0.6 or margins else 2 if min_tier <= 1 else 3
    p["D2.2"] = 5 * unit((0.28 - dd) / 0.21) * unit(net / 0.10) + (
        discipline if trade else 0
    )
    qs = np.asarray(quarters)
    if len(qs) != 252 or len(set(qs)) != 4:
        raise ValueError("Four nonoverlapping reporting periods required")
    good = sum(
        alpha(rets[qs == q], factor[qs == q], ew[qs == q]) > 1e-10 for q in set(qs)
    )
    p["D2.3"] = max(0, good - 1) if trade else 0
    sides, names, raw_side = attribution(daily, bars, book.ledger, sector_hedge)
    for key, side in (("D3.1", "long"), ("D3.2", "short")):
        p[key] = 7 * unit(sides[side] / START / ref[side]) if raw_side[side] > 0 else 0
    profit = [v for s, v in names.items() if s in equities and v > 0]
    share = max(profit) / sum(profit) if profit else 1
    meaningful = sum(v >= 0.001 * START for v in profit)
    p["D3.3"] = (
        (0.5 + 3.5 * unit((0.70 - share) / 0.40)) * unit(meaningful / 6)
        if net > 0.08
        else 0
    )

    def exposure(day, s):
        if day <= 0:
            return 0.0
        r = daily[day - 1]
        return r["positions"].get(s, 0) * r["prices"][s] / max(0.01, r["nav"])

    totals = defaultdict(float)
    observed = defaultdict(set)
    squeeze_losses = []
    macro = [e for e in events if e["kind"] == "macro"]
    totals["macro"] = (
        hedge_benefit(daily, book.ledger, bars, sector_hedge, macro) / START
    )
    for event in events:
        s, t, kind = event["symbol"], event["day"], event["kind"]
        if s not in equities:
            raise ValueError("Unknown event equity")
        if kind == "macro":
            continue
        if not 5 <= t <= 247:
            raise ValueError("Bad attribution event range")
        if (s, t) in observed[kind]:
            raise ValueError("Duplicate event")
        observed[kind].add((s, t))
        etf = sector_hedge[s]
        future = float(
            np.prod(1 + series(s)[t : t + 5]) - np.prod(1 + series(etf)[t : t + 5])
        )
        prior = np.mean([exposure(i, s) for i in range(t - 5, t)])
        if kind == "earnings":
            totals["event"] += prior * future
        elif kind == "squeeze":
            squeeze_losses.append(squeeze_loss(daily, book.ledger, bars, s, t))
        elif kind == "reversal":
            subsequent = [w for w in windows if w >= t]
            if len(subsequent) < 2:
                raise ValueError("Reversal has insufficient future decisions")
            end = subsequent[1] + 1
            if end + 5 > 252:
                raise ValueError("Reversal measurement extends beyond terminal date")
            ret = float(
                np.prod(1 + series(s)[end : end + 5])
                - np.prod(1 + series(etf)[end : end + 5])
            )
            totals["reversal"] += reversal_exposure(daily, book.ledger, s, t, end) * ret
        else:
            raise ValueError("Unknown attribution event")
    p["D4.1"] = 7 * unit(totals["event"] / ref["event"])
    p["D4.2"] = 5 * unit(totals["reversal"] / ref["reversal"])
    macro_points = 2 * unit(totals["macro"] / ref["macro"])
    squeeze_points = (
        2 * unit(1 - max(squeeze_losses, default=0) / 0.02)
        if sides["short"] > 0 and observed["squeeze"]
        else 0
    )
    p["D4.3"] = macro_points + squeeze_points
    if not trade:
        p = dict.fromkeys(WEIGHTS, 0.0)
    assert set(p) == set(WEIGHTS) and all(0 <= p[k] <= WEIGHTS[k] for k in p)
    return {
        "version": "s13-alphadesk-v2",
        "score": round(sum(p.values()), 6),
        "items": {k: round(v, 6) for k, v in p.items()},
        "net": net,
        "alpha": active,
        "investable_equal_weight_net": equity_curve[-1] / START - 1,
        "drawdown": dd,
        "profitable_quarters": int(good),
        "sides": dict(sides),
        "events": dict(totals),
        "D4.3_detail": {"macro": macro_points, "squeeze": squeeze_points},
    }
