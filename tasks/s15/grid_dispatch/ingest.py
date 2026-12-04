"""Convert pinned source snapshots into RTS-derived case parameters and hourly inputs."""

from collections import defaultdict
from datetime import date, datetime, timedelta
import csv
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import statistics

import numpy as np
from openpyxl import load_workbook

from .domain import (
    BUILD, FIRST, LAST, ZONES, RENEWABLES, WINDOWS, Unit, WIRES, date_for, index, wire,
)
from .sources import WX, verified

BUS_GROUPS = ((101,102), (103,), (104,109), (105,106,110), (107,108), (111,), (112,), (113,),
              (114,), (115,124), (116,), (117,122), (118,121), (119,), (120,), (123,))
EXCLUDE_LINES = {"A5", "A25-2", "A32-2", "A33-2", "A34"}
DYNAMIC_ORDER = {"A14": 3, "A16": 7, "A21": 11, "A24": 17}
# Each zone gets a fixed anonymous reconstruction of one balancing-area shape.
DEMAND_SOURCES = {"N": "BPAT", "C": "PACW", "W": "PACE", "S": "AZPS"}
LOAD_MW = np.array((750, 1100, 800, 1075))
CALIBRATION = (FIRST, -14)
TOTAL_HOURS = (LAST-FIRST+1)*24
UTC_OFFSET = 7
THERMAL_SOURCES = (
    ("Nuc-1", 8, "121_NUCLEAR_1", "", 435, 2.5, 130),
    ("Nuc-2", 10, "121_NUCLEAR_1", "", 420, 3., 256),
    ("Gas-1", 3, "107_CC_1", "North-A", 475, 2.5, 90),
    ("Gas-2", 13, "118_CC_1", "North-A", 435, 4., 129),
    ("Gas-3", 14, "213_CC_3", "West-B", 510, 2.8, 160),
    ("Gas-4", 15, "101_CT_1", "West-B", 380, 5.2, 282),
)


def csv_rows(raw):
    return csv.DictReader(StringIO(raw.decode("utf-8-sig")))


def network(raw):
    bus_map = {str(bus): i for i, group in enumerate(BUS_GROUPS) for bus in group}
    raw_load = defaultdict(float)
    for row in csv_rows(raw["bus"]):
        if row["Bus ID"] in bus_map:
            raw_load[bus_map[row["Bus ID"]]] += float(row["MW Load"])
    # Small industrial baseload added only at otherwise empty reduced nodes.
    base = np.array([max(42, raw_load[i]) for i in range(16)]).reshape(4, 4)
    weights = (base / base.sum(axis=1, keepdims=True)).reshape(-1)
    branches = {}
    for row in csv_rows(raw["branch"]):
        a = bus_map.get(row["From Bus"])
        b = bus_map.get(row["To Bus"])
        if a is None or b is None or a == b or row["UID"] in EXCLUDE_LINES:
            continue
        branches[row["UID"]] = (a, b, float(row["X"]), float(row["Cont Rating"]))
    order = iter(k for k in branches if k not in DYNAMIC_ORDER)
    reserved = {v: k for k, v in DYNAMIC_ORDER.items()}
    lines = []
    for i, label in enumerate(WIRES, start=1):
        original = reserved[i] if i in reserved else next(order)
        a, b, x, rating = branches[original]
        # One common MVA scaling adapts the test grid to the selected load scale.
        lines.append(dict(name=label, a=a, b=b, x=x, rating=rating*1.85, source=original))
    assert len(branches) == len(lines)
    gen = {row["GEN UID"]: row for row in csv_rows(raw["gen"])}
    units = []
    for key, bus, source, corridor, capacity, vom, due in THERMAL_SOURCES:
        row = gen[source]
        if not corridor:
            units.append(Unit(key, bus, capacity, round(capacity*.61), capacity/12, 72, 72, 10+vom,
                              0, 0, 36_000, corridor, due, source))
        else:
            minimum = round(capacity * (0.31 if source != "101_CT_1" else 0.19))
            units.append(Unit(key, bus, capacity, minimum, float(row["Ramp Rate MW/Min"])*60,
                              int(row["Min Up Time Hr"]), math.ceil(float(row["Min Down Time Hr"])), vom,
                              (7.1 if source != "101_CT_1" else 10.45),
                              float(row["Start Heat Warm MBTU"]), 4_200, corridor, due, source))
    return {"lines": lines, "weights": weights.tolist(), "units": [vars(x) for x in units]}


def hour_number(value):
    return (value - datetime.combine(date_for(FIRST), datetime.min.time())).days*24 + value.hour


def load_history(raw):
    regions = {source: i for i, source in enumerate(DEMAND_SOURCES.values())}
    demand = np.full((TOTAL_HOURS, 4), np.nan)
    eia_fc = demand.copy()
    fuel_mix = np.full((TOTAL_HOURS, 4, 5), np.nan)
    cols = (
        "Natural Gas", "Nuclear", "Hydropower Excluding Pumped Storage",
        "Solar without Integrated Battery Storage", "Wind without Integrated Battery Storage",
    )
    for name, data in sorted(raw.items()):
        if not name.startswith("eia-"):
            continue
        for row in csv_rows(data):
            zone = regions.get(row["Balancing Authority"])
            if zone is None:
                continue
            utc = datetime.strptime(row["UTC Time at End of Hour"], "%m/%d/%Y %I:%M:%S %p")
            i = hour_number(utc - timedelta(hours=UTC_OFFSET+1))
            if not 0 <= i < TOTAL_HOURS:
                continue
            value = row["Demand (MW) (Adjusted)"] or row["Demand (MW)"]
            if value:
                demand[i, zone] = float(value)
            if row["Demand Forecast (MW)"]:
                eia_fc[i, zone] = float(row["Demand Forecast (MW)"])
            for j, fuel in enumerate(cols):
                field = f"Net Generation (MW) from {fuel}"
                raw_value = row.get(field + " (Adjusted)") or row.get(field)
                if raw_value:
                    fuel_mix[i, zone, j] = float(raw_value)
    bad = ~np.isfinite(demand) | (demand <= 0)
    if bad.sum() > 24:
        raise ValueError(f"EIA demand coverage insufficient: {bad.sum()} hours-zone")
    for i, zone in np.argwhere(bad):
        prior = demand[i-24, zone] if i >= 24 else np.nan
        if not np.isfinite(prior):
            raise ValueError("EIA gap has no prior valid same-hour value")
        demand[i, zone] = prior
    scale = LOAD_MW / np.median(demand[:index(CALIBRATION[1])], axis=0)
    # Scale the forecast only from the preseason, independently of the future.
    rerated = demand*scale
    raw_demand = rerated.copy()
    for i in range(1,len(rerated)):
        previous=rerated[i-1]
        rerated[i]=np.minimum(rerated[i], np.maximum(previous*1.26,previous+225))
    return rerated,eia_fc*scale,fuel_mix,bad,raw_demand


def weather(raw):
    observed = np.full((TOTAL_HOURS, 4, 4), np.nan)
    prior = np.full((TOTAL_HOURS, 4, 7, 4), np.nan)
    for name, data in sorted(raw.items()):
        if not name.startswith(("obs-", "fc-")):
            continue
        zone = ZONES.index(name.split("-")[1])
        table = json.loads(data)["hourly"]
        times = [hour_number(datetime.fromisoformat(t) - timedelta(hours=UTC_OFFSET)) for t in table["time"]]
        if name.startswith("obs"):
            for col, field in enumerate(WX):
                for i, v in zip(times, table[field], strict=True):
                    if 0 <= i < TOTAL_HOURS and v is not None:
                        observed[i, zone, col] = v
        else:
            for lead in range(7):
                for col, field in enumerate(WX):
                    values = table[f"{field}_previous_day{lead+1}"]
                    for i, v in zip(times, values, strict=True):
                        if 0 <= i < TOTAL_HOURS and v is not None:
                            prior[i, zone, lead, col] = v
    if not np.isfinite(observed).all() or np.isfinite(prior).mean() < .94:
        raise ValueError(f"Weather coverage observed={np.isfinite(observed).mean():.3f}, prior={np.isfinite(prior).mean():.3f}")
    return observed, prior


def market_history(raw):
    sheets = {"N": "ME", "C": "NEMA", "W": "WCMA", "S": "CT"}
    output = np.full((TOTAL_HOURS, 4, 2), np.nan)
    duplicates = defaultdict(list)
    for name in ("market-2024", "market-2025"):
        book = load_workbook(BytesIO(raw[name]), read_only=True, data_only=True)
        for z, key in sheets.items():
            sheet = next((s for s in book if "".join(c for c in s.title.upper() if c.isalpha()) == key), None)
            if sheet is None:
                raise ValueError(f"Missing ISO-NE sheet {key}; available: {book.sheetnames}")
            rows = sheet.values
            for row in rows:
                keys = [str(v).strip().upper() for v in row]
                if "DATE" in keys and "DA_LMP" in keys and "RT_LMP" in keys:
                    break
            else:
                raise ValueError(f"Missing ISO-NE headers {sheet.title}")
            cols = tuple(keys.index(label) for label in ("DATE", "HR_END", "DA_LMP", "RT_LMP"))
            for row in rows:
                stamp, hour, da, rt = (row[i] for i in cols)
                if not isinstance(stamp, datetime) or not isinstance(da, (int,float)) or not isinstance(rt, (int,float)):
                    continue
                i = hour_number(stamp) + int(str(hour).rstrip("Xx")) - 1
                if 0 <= i < TOTAL_HOURS:
                    duplicates[i, ZONES.index(z)].append((da,rt))
    for (i,z), group in duplicates.items():
        output[i,z] = np.mean(group, axis=0)
    if np.isfinite(output).mean() < .998:
        raise ValueError("ISO-NE market coverage below 99.8%")
    return output


def hydro_and_gas(raw):
    water = np.full((LAST-FIRST+1, 2, 2), np.nan)
    sites = {"09380000": 0, "09180500": 1}
    quantities = {"00060": 0, "00010": 1}
    for site, z in sites.items():
        for variable, q in quantities.items():
            rows = json.loads(raw[f"water-{site}-{variable}"])["features"]
            for record in rows:
                item = record["properties"]
                stamp = date.fromisoformat(item["time"][:10])
                day = (stamp - date_for(FIRST)).days
                try:
                    measure = float(item["value"])
                except (TypeError, ValueError):
                    continue
                if 0 <= day < len(water) and measure > -100:
                    water[day, z, q] = measure
    original_water = water.copy()
    for i in range(len(water)):
        for z in range(2):
            for q in range(2):
                if not np.isfinite(water[i,z,q]):
                    if i == 0:
                        raise ValueError("USGS opening day missing")
                    water[i,z,q] = water[i-1,z,q]
    if not np.isfinite(water).all() or np.isfinite(original_water).mean() < .93:
        raise ValueError("USGS coverage missing")
    gas = {}
    for row in csv_rows(raw["gas"]):
        if row["DHHNGSP"] not in ("", "."):
            stamp = date.fromisoformat(row["observation_date"])
            gas[stamp] = float(row["DHHNGSP"])
    # FRED publication time is not in the CSV. An explicit two-calendar-day
    # embargo separates an observation from even the first game-day data.
    price = []
    spot = []
    for day in range(FIRST, LAST+1):
        stamp = date_for(day)
        price.append(gas[max(k for k in gas if k <= stamp - timedelta(days=2))])
        spot.append(gas[max(k for k in gas if k <= stamp)])
    return water, original_water, np.array(price), np.array(spot)


def build():
    raw = dict(verified())
    case = network(raw)
    demand, eia, mix, missing, demand_raw = load_history(raw)
    obs, prior = weather(raw)
    market = market_history(raw)
    hydro, hydro_raw, gas, gas_spot = hydro_and_gas(raw)
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / "case.json").write_bytes(wire(case))
    np.savez_compressed(BUILD / "hours.npz", demand=demand, demand_eia=eia, fuel_mix=mix,
                        demand_imputed=missing, demand_raw=demand_raw, obs=obs, prior=prior, market=market,
                        water=hydro, water_observed=hydro_raw, gas=gas, gas_spot=gas_spot)
    print(f"Built {TOTAL_HOURS:,} consecutive hours; weather forecast availability {np.isfinite(prior).mean():.4%}")


if __name__ == "__main__":
    build()
