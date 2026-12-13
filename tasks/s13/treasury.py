"""Assemble complete daily Treasury constant-maturity bulletins from the Fed's H.15 series."""

import argparse
import csv
from datetime import date, datetime, timedelta, time
import io
from pathlib import Path
from .sources import ET, snapshot

SERIES = {
    "DGS1MO": "1 month",
    "DGS3MO": "3 months",
    "DGS6MO": "6 months",
    "DGS1": "1 year",
    "DGS2": "2 years",
    "DGS3": "3 years",
    "DGS5": "5 years",
    "DGS7": "7 years",
    "DGS10": "10 years",
    "DGS20": "20 years",
    "DGS30": "30 years",
}


def records(root):
    dates = {}
    for k, maturity in SERIES.items():
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={k}&cosd=2025-05-01&coed=2026-11-30"
        data = snapshot(root / "official", "h15-" + k, url)
        for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
            if r[k] and r[k] != ".":
                dates.setdefault(date.fromisoformat(r["observation_date"]), {})[
                    maturity
                ] = r[k]
    for day, vals in sorted(dates.items()):
        if "10 years" not in vals:
            continue
        # The public archive does not record delays in individual daily releases.
        stamp = int(datetime.combine(day + timedelta(days=1), time(), ET).timestamp())
        yield (
            "macro_sector_briefs",
            "",
            stamp,
            "h15-curve/" + str(day),
            "Federal Reserve H.15 daily Treasury yields",
            "Treasury constant-maturity rates in percent per year for "
            + str(day)
            + ".\n"
            + "\n".join(k + ": " + v for k, v in vals.items()),
            "https://www.federalreserve.gov/releases/h15/",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(sum(1 for _ in records(p.parse_args().root)))
