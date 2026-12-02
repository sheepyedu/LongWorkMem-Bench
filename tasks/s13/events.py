"""Compile scored issuer reversals from source-bound quarterly earnings, independent of trade outcomes."""

from bisect import bisect_left
import json
from pathlib import Path
import sqlite3
import duckdb

from .sources import TICKERS
from .earnings_events import collect as earnings
from .rate_acceptance import verify as macro


def compile(root):
    db = sqlite3.connect(
        (root / "market-published.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    )
    cuts, nums = zip(*db.execute("SELECT cutoff_utc,day FROM sessions ORDER BY day"))
    c = duckdb.connect()
    ids = dict(
        c.execute(
            "SELECT DISTINCT issuer_cik,ticker FROM read_parquet(?) WHERE ticker IN (SELECT unnest(?))",
            [
                [str(p) for p in (root / "regulatory/hf-z4").rglob("response")],
                TICKERS[:16],
            ],
        ).fetchall()
    )
    fpath = [
        str(f)
        for f in (
            root / "official/hf/company-fundamentals/shards/data/fundamentals_wide"
        ).rglob("response")
    ]
    qu = c.execute(
        "SELECT cik,accession_number,period_end,accepted_at,revenue,net_income FROM read_parquet(?) "
        "WHERE cik IN (SELECT unnest(?)) AND period_kind='quarter' AND revenue>0 AND net_income IS NOT NULL "
        "AND accepted_at IS NOT NULL ORDER BY accepted_at,period_end",
        [fpath, list(ids)],
    ).fetchall()
    stream = {s: {} for s in TICKERS[:16]}
    seen = set()
    reversals = []
    for cik, acc, period, stamp, rev, ni in qu:
        s = ids[cik]
        history = stream[s]
        first = bisect_left(cuts, int(stamp.timestamp()))
        if first >= len(cuts):
            continue
        day = nums[first]
        previous = history.get(period)
        # Cross-period comparisons must use facts known when the filing arrived.
        history[period] = (ni / rev, acc)
        if period != max(history) or previous is not None:
            continue
        dates = sorted(history)
        if len(dates) < 3 or any(
            not 65 <= (a - b).days <= 115 for a, b in zip(dates[-2:], dates[-3:-1])
        ):
            continue
        triplet = [history[d] for d in dates[-3:]]
        if not 5 <= day <= 235 or (s, day) in seen:
            continue
        margins = [val for val, _ in triplet]
        # Release after two improving quarters, with margin declining by at least 3 percentage points.
        if margins[1] > margins[0] and margins[2] <= margins[1] - 0.03:
            seen.add((s, day))
            reversals.append(
                dict(
                    kind="reversal",
                    symbol=f"EQ{TICKERS.index(s) + 1:02}",
                    day=day,
                    disclosure=acc,
                    periods=list(map(str, dates[-3:])),
                    margins=margins,
                    sources=[a for _, a in triplet],
                )
            )
    er = earnings(root)
    if er["issues"] or len(er["events"]) != 64:
        raise ValueError("Missing independently dated corporate releases")
    mac = macro(root)
    # A squeeze is an observable >20% short-interest condition preceding a sharp
    # sector-relative five-session rally. Disjoint windows prevent duplicate penalties.
    instruments = {
        s: (sector, hedge)
        for s, sector, hedge in db.execute("SELECT * FROM instruments")
    }
    funds = {v[0]: s for s, v in instruments.items() if v[1]}
    bars = {
        (s, d): (cl, div, si)
        for s, d, cl, div, si in db.execute(
            "SELECT symbol,day,c,dividend,si_pct FROM bars"
        )
    }

    def future(s, d):
        factor = 1.0
        for k in range(d + 1, d + 6):
            factor *= (bars[s, k][0] + bars[s, k][1]) / bars[s, k - 1][0]
        return factor - 1

    squeeze = []
    for s, (sector, is_fund) in sorted(instruments.items()):
        if is_fund:
            continue
        last = 0
        for d in range(5, 248):
            if d < last + 6:
                continue
            value = bars[s, d][2]
            if value is None or value <= 20:
                continue
            move = future(s, d) - future(funds[sector], d)
            if move >= 0.12:
                squeeze.append(
                    dict(
                        symbol=s,
                        kind="squeeze",
                        day=d,
                        prior_short_pct=value,
                        relative_five_session_return=move,
                    )
                )
                last = d
    all_events = er["events"] + reversals + mac["cases"] + squeeze
    if not reversals or not squeeze:
        raise ValueError("Missing actual reversal or squeeze outcomes")
    catalyst = set(e["day"] for e in er["events"])
    for e in json.loads((root / "macro-windows.json").read_text())["releases"]:
        catalyst.add(e["release_session"])
    for d in range(1, 253):
        if abs(bars["ETF-MKT", d][0] / bars["ETF-MKT", d - 1][0] - 1) > 0.022:
            catalyst.add(d)
    # Every substantive target 8-K releases on its own publicly observable date.
    filings = [str(f) for f in (root / "regulatory/hf-8k/data/items").rglob("response")]
    for stamp in c.execute(
        "SELECT DISTINCT knowledge_date FROM read_parquet(?) WHERE cik IN (SELECT unnest(?)) AND NOT knowledge_estimated "
        "AND item_code IN ('1.01','1.02','2.01','2.03','2.05','2.06','4.01','4.02','5.02')",
        [filings, list(ids)],
    ).fetchall():
        if stamp[0]:
            i = bisect_left(cuts, int(stamp[0].timestamp()))
            if i < len(nums) and nums[i] > 0:
                catalyst.add(nums[i])
    json.dump(sorted(catalyst), (root / "catalysts.json").open("w"))
    json.dump(all_events, (root / "event-registry.json").open("w"), indent=2)
    return {
        k: sum(e["kind"] == k for e in all_events)
        for k in ("earnings", "reversal", "macro", "squeeze")
    }


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(compile(p.parse_args().root))
