"""Match every fiscal call to its actual corporate release and keep the attribution sources."""

from bisect import bisect_left
from datetime import date, timedelta
from pathlib import Path
import json
import re
import sqlite3

import duckdb

from .sources import TICKERS


def collect(root):
    con = duckdb.connect()

    def files(area):
        return [str(f) for f in (root / area).rglob("response")]

    names = dict(
        con.execute(
            "SELECT DISTINCT issuer_cik,ticker FROM read_parquet(?) WHERE ticker IN (SELECT unnest(?))",
            [files("regulatory/hf-z4"), TICKERS[:16]],
        ).fetchall()
    )
    times = {s: [] for s in TICKERS[:16]}
    for s, day, acc in con.execute(
        "SELECT ticker,announced_date_et,accession_number FROM read_parquet(?) "
        "WHERE ticker IN (SELECT unnest(?)) AND announced_date_et IS NOT NULL",
        [files("official/hf/earnings-calendar/shards/data/earnings"), TICKERS[:16]],
    ).fetchall():
        times[s].append((day, 0, acc))
    for cik, acc, reported, filed, body in con.execute(
        "SELECT cik,accession_no,report_date,filing_date,item_text FROM read_parquet(?) "
        "WHERE item_code='2.02' AND cik IN (SELECT unnest(?)) AND length(item_text)>75",
        [files("regulatory/hf-8k/data/items"), list(names)],
    ).fetchall():
        # Match the explicit earnings press-release dateline, never assume the report
        # period or the regulator's transmission date is the earnings release date.
        body = re.sub(r"\b(Inc|Corp|Co|Ltd)\.", r"\1", body, flags=re.I)
        match = re.search(
            r"\b(?:on|dated)\s+([A-Za-z]{3,9}\s+\d{1,2},\s+20\d{2})\b[^.]{0,250}?(?:announc|issued|earnings|results|press release)",
            body,
            re.I,
        )
        if match:
            from datetime import datetime

            try:
                day = datetime.strptime(" ".join(match[1].split()), "%B %d, %Y").date()
            except ValueError:
                continue
            if day <= filed and filed - day <= timedelta(days=10):
                times[names[cik]].append((day, 1, acc))
    db = sqlite3.connect(
        (root / "market-published.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    )
    dates = [
        date.fromisoformat(r[0])
        for r in db.execute("SELECT trade_date FROM sessions WHERE day>0 ORDER BY day")
    ]
    rows = []
    issues = []
    for i, s in enumerate(TICKERS[:16], 1):
        fiscal = set()
        for file in sorted((root / "transcripts" / s).glob("*/parsed.json")):
            data = json.loads(file.read_text())
            call = date.fromisoformat(data["published_day"])
            if not dates[0] <= call <= dates[-1]:
                continue
            nearby = [r for r in times[s] if -1 <= (call - r[0]).days <= 3]
            if not nearby:
                issues.append(
                    {
                        "issuer": s,
                        "call": str(call),
                        "issue": "No independent matching SEC dateline",
                    }
                )
                continue
            day, _, acc = min(
                nearby, key=lambda r: (abs((r[0] - call).days), r[1], r[2])
            )
            n = bisect_left(dates, day) + 1
            if file.parent.name in fiscal or n < 5 or n + 5 > 252:
                issues.append(
                    {
                        "issuer": s,
                        "call": str(call),
                        "issue": "Duplicate fiscal event or outcome outside trading year",
                    }
                )
                continue
            fiscal.add(file.parent.name)
            rows.append(
                dict(
                    symbol=f"EQ{i:02}",
                    kind="earnings",
                    day=n,
                    issuer=s,
                    call=str(call),
                    release=str(day),
                    period=file.parent.name,
                    accession=acc,
                    call_source=json.loads((file.parent / "source.json").read_text())[
                        "url"
                    ],
                )
            )
        if len(fiscal) != 4:
            issues.append({"issuer": s, "confirmed_periods": len(fiscal)})
    db.close()
    con.close()
    return {"events": rows, "issues": issues}


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    report = collect(a.root)
    (a.root / "earnings-events.json").write_text(json.dumps(report, indent=2))
    print(len(report["events"]), report["issues"])
