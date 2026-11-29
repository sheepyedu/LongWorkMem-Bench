"""Freeze a small evaluation slice from the two pairs of upstream Parquet files."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

SITES = ("dronten", "opmeer")
FIRST, LAST = "2024-01-01", "2024-12-31"
NUMERIC = (
    "wind80", "temperature", "wind10", "radiation", "humidity", "pressure",
    "direction_sin", "direction_cos", "wind0", "wind1", "wind2", "wind3",
)


def timestamp(stamp):
    return stamp.isoformat().replace("+00:00", "Z")


def features(block, detail=False):
    mean = block.mean(numeric_only=True)
    means = block.groupby(block.index.hour // 6)["wind80"].mean()
    low = block.groupby(block.index.hour // 6)["wind10"].mean()
    cubic = block.wind80.pow(3).groupby(block.index.hour // 6).mean().pow(1 / 3)
    by_block = block.groupby(block.index.hour // 6)
    context = {f"{prefix}{i}": value for column,prefix in
               (("direction_sin","ds"), ("direction_cos","dc"), ("radiation","sun"))
               for i,value in by_block[column].mean().items()}
    return {k: round(float(v), 7) for k, v in (
        *[(k, mean[k]) for k in NUMERIC[:8]],
        *[(k, means[i]) for i, k in enumerate(NUMERIC[8:])],
        *(context.items() if detail else ()),
        *[(f"low{i}", low[i]) for i in range(4)],
        *[(f"cubic{i}", cubic[i]) for i in range(4)],
    )}


def site_data(root, site, detail=False):
    actual = pd.read_parquet(root / f"{site}-power.parquet").set_index("timestamp")
    forecast = pd.read_parquet(root / f"{site}-weather.parquet").rename(columns={
        "wind_speed_80m": "wind80", "wind_speed_10m": "wind10",
        "temperature_2m": "temperature", "shortwave_radiation": "radiation",
        "relative_humidity_2m": "humidity", "surface_pressure": "pressure",
    })
    forecast["direction_sin"] = np.sin(np.deg2rad(forecast.wind_direction_10m))
    forecast["direction_cos"] = np.cos(np.deg2rad(forecast.wind_direction_10m))
    forecast = forecast.loc[:, ("timestamp", "available_at", *NUMERIC[:8])].dropna()
    forecast["forecast_day"] = forecast.timestamp.dt.floor("D")
    grouped = dict(tuple(forecast.sort_values("available_at").groupby("forecast_day")))
    for day in pd.date_range(FIRST, LAST, tz="UTC"):
        stop = day + pd.Timedelta(days=1)
        readings = actual[(actual.index >= day) & (actual.index < stop)]
        grid = pd.date_range(day, periods=96, freq="15min")
        if not readings.index.sort_values().as_unit("ns").equals(grid.as_unit("ns")) or readings.load.isna().any() or day not in grouped:
            continue
        issued = day - pd.Timedelta(hours=6)
        # Three as-of views of the actual upstream weather stream.
        archive = {}
        for key, offset in (("early", -18), ("normal", 0), ("late", 6)):
            cap = issued + pd.Timedelta(hours=offset)
            raw = grouped[day]
            rows = raw[raw.available_at <= cap].drop_duplicates("timestamp", keep="last").set_index("timestamp")
            if rows.index.sort_values().as_unit("ns").equals(grid.as_unit("ns")):
                archive[key] = dict(available_at=timestamp(rows.available_at.max()), features=features(rows, detail))
        if set(archive) != {"early", "normal", "late"}:
            continue
        label = (-readings.load).groupby(readings.index.hour // 6).mean()
        yield dict(
            site=site, date=day.date().isoformat(), issue_at=timestamp(issued),
            meter_at=timestamp(readings.available_at.max()),
            blocks=[round(float(v), 9) for v in label],
            weather=archive,
        )


def build(root, dest, detail=False):
    files = [root / f"{site}-{kind}.parquet" for site in SITES for kind in ("power", "weather")]
    data = dict(
        source="OpenSTEF Liander 2024, doi:10.57967/hf/11731",
        source_hashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        records=sorted((r for site in SITES for r in site_data(root, site, detail)), key=lambda r: (r["date"], r["site"])),
    )
    assert 0 < len(data["records"]) <= 732
    dest.write_bytes(gzip.compress(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(), mtime=0))
    print(len(data["records"]), dest.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parquet_directory", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--detail", action="store_true", help="Include candidate block direction and radiation for the author study")
    args = parser.parse_args()
    build(args.parquet_directory, args.destination, args.detail)
