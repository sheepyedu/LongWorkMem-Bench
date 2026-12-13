"""Reproduce the host-only 8760-hour historical shape file from four public downloads."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import pandas as pd

AREAS = {"MISO": "North", "PJM": "Metro", "CISO": "Coastal", "ERCO": "West"}
METERS = {"Demand (MW) (Adjusted)": "load", "Net Generation (MW) (Adjusted)": "generation",
          "Total Interchange (MW) (Adjusted)": "interchange",
          **{f"Net Generation (MW) from {fuel} (Adjusted)": key
             for fuel, key in (("Natural Gas", "gas"), ("Solar", "solar"), ("Wind", "wind"))}}
HOURS = pd.date_range("2023-01-01", periods=8760, freq="h")
URLS = ["https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2023_" +
        period + ".csv" for period in ("Jan_Jun", "Jul_Dec")] + [
    "https://zenodo.org/api/records/4624805/files/PJM.csv/content",
    "https://noaa-global-hourly-pds.s3.amazonaws.com/2023/72530094846.csv"]


def freeze(eia_first, eia_second, pjm, weather, output):
    reported = {key: key.removesuffix(" (Adjusted)") for key in METERS}
    columns = ["Balancing Authority", "UTC Time at End of Hour", *METERS, *reported.values()]
    data = pd.concat(pd.read_csv(p, usecols=columns, thousands=",", low_memory=False)
                     for p in (eia_first, eia_second))
    data = data[data["Balancing Authority"].isin(AREAS)].copy()
    data["hour"] = pd.to_datetime(data["UTC Time at End of Hour"], format="%m/%d/%Y %I:%M:%S %p")
    data["hour"] -= pd.Timedelta(hours=1)
    for adjusted, original in reported.items():
        data[adjusted] = data[adjusted].fillna(data[original])
    columns = [*METERS]
    out = pd.DataFrame(index=HOURS)
    gaps = {}
    for area, zone in AREAS.items():
        selected = data[data["Balancing Authority"] == area].groupby("hour")[columns].mean()
        selected = selected.reindex(HOURS)
        gaps[zone] = {METERS[k]: int(v) for k,v in selected.isna().sum().items()}
        if max(gaps[zone].values()) > len(HOURS) * 0.02:
            raise ValueError(f"Incomplete EIA inputs for {zone}: {gaps[zone]}")
        selected = selected.interpolate(limit_direction="both")
        for source, field in METERS.items():
            out[zone + "_" + field] = selected[source].round(1)
    price = pd.read_csv(pjm, index_col=0, parse_dates=True).iloc[:, 0]
    # The 2017 non-leap delivery calendar supplies the market shape, in sequence.
    comparison = price.loc["2017"]
    if len(comparison) != len(HOURS) or comparison.isna().any():
        raise ValueError("Incomplete PJM reference year")
    # Keep the sourced price tape with the operator. Public prices clear inside GridSpan.
    raw = pd.read_csv(weather, usecols=["DATE", "TMP"], dtype=str)
    parts = raw["TMP"].str.split(",", expand=True)
    good = parts[1].isin(["0", "1", "4", "5", "9"]) & parts[0].ne("+9999")
    obs = pd.Series(parts.loc[good, 0].astype(float).values / 10,
                    index=pd.to_datetime(raw.loc[good, "DATE"]))
    hourly = obs.resample("h").mean().reindex(HOURS)
    gaps["temperature_hours"] = int(hourly.isna().sum())
    out["temperature_c"] = hourly.interpolate(limit_direction="both").round(2)
    if out.isna().any().any() or len(out) != 8760:
        raise ValueError("A complete calendar is required")
    output.mkdir(exist_ok=True, parents=True)
    raw_csv = out.to_csv(index=False, lineterminator="\n").encode()
    target = output / "hourly.csv.gz"
    target.write_bytes(gzip.compress(raw_csv, mtime=0))
    manifest = {"sources": [{"url": url, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                            for url,p in zip(URLS, (eia_first, eia_second, pjm, weather))],
                "pjm_internal_comparison_year": 2017, "calendar_hours": len(out), "interpolated_or_edge_filled": gaps,
                "csv_sha256": hashlib.sha256(raw_csv).hexdigest()}
    (output / "provenance.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("eia_first", "eia_second", "pjm", "weather", "output"):
        parser.add_argument(name, type=Path)
    freeze(**vars(parser.parse_args()))

