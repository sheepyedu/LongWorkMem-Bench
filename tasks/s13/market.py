"""Build a private, reproducible market staging vault from public issuer snapshots."""

import argparse
from bisect import bisect_right
from datetime import date, datetime, time
import hashlib, json
from pathlib import Path
from .sources import CHAINS, HEDGES, TICKERS, ET, daily_bars
from .vault import create, insert_doc


def stage(root, dest, end="2026-11-30"):
    if dest.exists():
        raise FileExistsError(dest)
    temp = dest.with_suffix(".building")
    if temp.exists():
        raise FileExistsError(temp)
    rows = {}
    divs = {}
    loans = {}
    hashes = {}
    syms = {s: f"EQ{i:02}" for i, s in enumerate(TICKERS[:16], 1)}
    syms.update({s: "ETF-" + ("MKT" if s == "IWM" else k) for k, s in HEDGES.items()})
    short_path = root / "short-interest" / "point-in-time.json"
    short = json.loads(short_path.read_text()) if short_path.is_file() else {}
    for s in TICKERS:
        q = (root / "public-v1" / s / "ohlcv/response").read_bytes()
        rows[s] = daily_bars(q, s, end)
        events = json.loads(q)["chart"]["result"][0].get("events", {})
        divs[s] = {
            datetime.fromtimestamp(x["date"], ET).date().isoformat(): x["amount"]
            for x in events.get("dividends", {}).values()
        }
        loans[s] = json.loads((root / "loans" / s / "observations.json").read_text())
        hashes[s] = [
            hashlib.sha256(q).hexdigest(),
            json.loads((root / "loans" / s / "source.json").read_text())["sha256"],
        ]
    sessions = sorted(rows["IWM"])[-378:]
    if len(sessions) != 378 or any(set(sessions) - set(v) for v in rows.values()):
        raise ValueError("Missing OHLCV in the selected 126+252-session calendar")
    db = create(temp)
    stats = {}
    try:
        for i, d in enumerate(sessions):
            cutoff = int(
                datetime.combine(date.fromisoformat(d), time(20), ET).timestamp()
            )
            db.execute("INSERT INTO sessions VALUES (?,?,?)", (i - 125, d, cutoff))
        for s in TICKERS:
            sym = syms[s]
            sector = next(k for k in CHAINS if s in CHAINS[k] or s == HEDGES[k])
            db.execute(
                "INSERT INTO instruments VALUES (?,?,?)",
                (sym, sector, int(s in HEDGES.values())),
            )
            obs = loans[s]
            times = [x[0] for x in obs]
            si_rows = short.get(s, [])
            release_days = [r["published"] for r in si_rows]
            scale = 100 / rows[s][sessions[125]][3]
            age_max = 0
            missing = []
            for i, d in enumerate(sessions):
                day = i - 125
                prices = rows[s][d]
                cutoff = int(
                    datetime.combine(date.fromisoformat(d), time(20), ET).timestamp()
                )
                j = bisect_right(times, cutoff) - 1
                if j < 0:
                    raise ValueError(f"Missing starting loan observation for {s}")
                ts, fee, qty = obs[j]
                age = (cutoff - ts) / 86400
                age_max = max(age_max, age)
                if age > 4 or fee is None:
                    missing.append(day)
                norm = [round(v * scale, 8) for v in prices[:4]]
                idx = bisect_right(release_days, d) - 1
                si = si_rows[idx] if idx >= 0 else None
                db.execute(
                    "INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        sym,
                        day,
                        *norm,
                        int(prices[4] / scale),
                        divs[s].get(d, 0) * scale,
                        fee,
                        int(qty / scale),
                        si["pct"] if si else None,
                    ),
                )
                released = (
                    int(
                        datetime.combine(
                            date.fromisoformat(si["published"]), time(16, 40), ET
                        ).timestamp()
                    )
                    if si
                    else None
                )
                db.execute(
                    "INSERT INTO micro_publication VALUES(?,?,?,?,?,?)",
                    (
                        sym,
                        day,
                        ts,
                        released,
                        si["settled"] if si else None,
                        si["denominator_available"] if si else None,
                    ),
                )
                if day > 0:
                    title = f"{sym} closing tape, session {day}"
                    body = (
                        f"{sym} O {norm[0]:.5f} H {norm[1]:.5f} L {norm[2]:.5f} C {norm[3]:.5f}. "
                        f"Relative volume {prices[4] / max(1, sum(rows[s][u][4] for u in sessions[i - 20 : i]) / 20):.4f}. "
                        f"Last indicative annual borrow fee {fee}% and inventory {int(qty / scale)} desk units."
                    )
                    if si:
                        body += f" Last published short position: {si['pct']:.3f}% of disclosed outstanding shares of the listed issue."
                    insert_doc(
                        db,
                        cutoff,
                        "market_tape_daily",
                        title,
                        body,
                        f"{s}/ohlcv/{d}",
                        [sym],
                    )
            stats[s] = {
                "max_observation_age_days": round(age_max, 2),
                "stale_or_null": missing,
            }
        db.commit()
    except BaseException:
        db.close()
        temp.unlink(missing_ok=True)
        raise
    db.close()
    temp.replace(dest)
    return {
        "status": "market_staging",
        "simulated_period": [sessions[126], sessions[-1]],
        "warmup_period": [sessions[0], sessions[125]],
        "market_rows": 5040,
        "warmup_rows": 2520,
        "sources": hashes,
        "loans": stats,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    report = stage(args.root, args.dest)
    args.dest.with_suffix(".json").write_text(json.dumps(report, indent=2))
