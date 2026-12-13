"""Dated, host-side CPI/FOMC outcome receipts for the approved 252-session release."""

import argparse
import bisect
import csv
import hashlib
import io
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
import sqlite3

from .sources import snapshot

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd=2025-11-01&coed=2026-12-01"
BLS = "https://www.bls.gov/schedule/news_release/cpi.htm"
FED = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
# Fixed to the authorized year. Source calendar dates are independent of returns.
CPI = (
    "2025-12-18 2026-01-13 2026-02-13 2026-03-11 2026-04-10 2026-05-12 "
    "2026-06-10 2026-07-14 2026-08-12 2026-09-11 2026-10-14 2026-11-10"
).split()
FOMC = (
    "2025-12-10 2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 "
    "2026-09-16 2026-10-28"
).split()


def observations(data):
    result = {}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
        day = date.fromisoformat(row["observation_date"])
        raw = row["DGS10"].strip()
        if raw in ("", "."):
            continue
        value = Decimal(raw)
        if not value.is_finite() or day in result:
            raise ValueError("Non-finite or duplicate DGS10 observation")
        result[day] = value
    return result


def windows(releases, quotes, sessions):
    """Use *two* eligible dates at most. An unquoted release date adds no observation."""
    days = sorted(quotes)
    rows = []
    for kind, released in sorted(releases, key=lambda x: (x[1], x[0])):
        i = bisect.bisect_left(days, released)
        j = bisect.bisect_right(days, released)
        if i == 0 or j == len(days):
            raise ValueError("Need previous and next published yield")
        points = []
        for k in range(i, j + 1):
            day, previous = days[k], days[k - 1]
            delta = (quotes[day] - quotes[previous]) * 100
            points.append(
                {
                    "date": str(day),
                    "session": sessions.get(day),
                    "previous_date": str(previous),
                    "previous_pct": str(quotes[previous]),
                    "yield_pct": str(quotes[day]),
                    "delta_bp": str(delta),
                    "qualifies": delta >= 12 and day in sessions,
                }
            )
        rows.append(
            {
                "release": kind,
                "published_date": str(released),
                "release_session": sessions.get(released),
                "observations": points,
            }
        )
    return rows


def compile_events(root):
    raw = snapshot(root / "official", "dgs10-v2", FRED_URL)
    with sqlite3.connect(
        (root / "market-stage.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        sessions = {
            date.fromisoformat(d): n
            for d, n in db.execute("SELECT trade_date,day FROM sessions WHERE day>0")
        }
    releases = [
        (kind, date.fromisoformat(d))
        for kind, dates in [("CPI", CPI), ("FOMC", FOMC)]
        for d in dates
    ]
    if len(sessions) != 252 or any(d not in sessions for _, d in releases):
        raise ValueError("Calendar does not match the frozen simulation period")
    rows = windows(releases, observations(raw), sessions)
    shocks = sorted(
        {o["date"] for row in rows for o in row["observations"] if o["qualifies"]}
    )
    return {
        "criterion": "DGS10 daily increase >=12 basis points on release or next valid quotation",
        "sources": [FRED_URL, BLS, FED],
        "quotes_sha256": hashlib.sha256(raw).hexdigest(),
        "releases": rows,
        "qualifying_dates": shocks,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    args = p.parse_args()
    report = compile_events(args.root)
    (args.root / "macro-windows.json").write_text(json.dumps(report, indent=2))
    print(len(report["releases"]), report["qualifying_dates"])
