"""Capture the immutable public input files. The runtime never imports this fetcher."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, date, timedelta
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
from urllib.parse import urlencode
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ROOT / "build" / "snapshots"
LOCK = ROOT / "source-lock.json"
START = date(2024, 10, 2)
END = date(2026, 1, 2)
RTS_REVISION = "3ece0d3725c844056132393ee252b3083dd4eab4"
COORDS = {"N": (45.6, -120.3), "C": (43.62, -116.2), "W": (40.75, -111.89), "S": (39.1, -108.7)}
WX = ("temperature_2m", "wind_speed_10m", "wind_direction_10m", "shortwave_radiation")
MARKET_ARCHIVE = "https://www.iso-ne.com/isoexpress/web/reports/load-and-demand/-/tree/zone-info"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def requests():
    rts = f"https://raw.githubusercontent.com/GridMod/RTS-GMLC/{RTS_REVISION}"
    sources = {name: f"{rts}/RTS_Data/SourceData/{name}.csv" for name in ("bus", "branch", "gen")}
    sources["tokenizer"] = "https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken"
    sources["rts-citation"] = f"{rts}/README.md"
    for year, span in ((2024, "Jul_Dec"), (2025, "Jan_Jun"), (2025, "Jul_Dec"), (2026, "Jan_Jun")):
        key = f"eia-{year}-{span}"
        sources[key] = f"https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_{year}_{span}.csv"
    sources["gas"] = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DHHNGSP&cosd=2024-09-20&coed=2026-01-02"
    for site in ("09380000", "09180500"):
        for parameter in ("00060", "00010"):
            params = dict(monitoring_location_id=f"USGS-{site}", parameter_code=parameter,
                          statistic_id="00003", time=f"{START}/{END}", limit=1000, f="json")
            sources[f"water-{site}-{parameter}"] = (
                "https://api.waterdata.usgs.gov/ogcapi/v0/collections/daily/items?" + urlencode(params))
    for zone, (lat, lon) in COORDS.items():
        common = dict(latitude=lat, longitude=lon, start_date=START, end_date=END, wind_speed_unit="ms")
        sources["obs-" + zone] = "https://archive-api.open-meteo.com/v1/archive?" + urlencode(
            dict(common, hourly=",".join(WX), models="era5"))
        for start_day in range(0, (END - START).days + 1, 60):
            a = START + timedelta(days=start_day)
            b = min(END, a + timedelta(days=59))
            fields = [f"{var}_previous_day{lead}" for var in WX for lead in range(1, 8)]
            sources[f"fc-{zone}-{a}"] = "https://previous-runs-api.open-meteo.com/v1/forecast?" + urlencode(
                dict(common, start_date=a, end_date=b, hourly=",".join(fields), models="gfs_seamless"))
    return sources


def raw_path(name):
    return SNAPSHOTS / (name + ".gz")


def fetch(pair, expected=None):
    name, url = pair
    path = raw_path(name)
    locator = path.with_suffix(".url")
    cached = path.exists() and locator.exists() and locator.read_text().strip() == url
    if cached:
        data = gzip.decompress(path.read_bytes())
    else:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(url, headers={"User-Agent": "MeridianGridDispatch research snapshot"})
        for attempt in range(3):
            try:
                with opener.open(request, timeout=27) as response:
                    data = response.read()
                break
            except (OSError, TimeoutError):
                if attempt == 2:
                    raise
        if name.startswith(("fc-", "obs-")):
            if not json.loads(data).get("hourly"):
                raise ValueError(f"{name}: missing hourly archive")
        if name.startswith("water-") and not json.loads(data).get("features"):
            raise ValueError(f"{name}: empty USGS series")
        if len(data) < 500:
            raise ValueError(f"{name}: short source body")
        if name.startswith("market-") and not data.startswith(b"PK"):
            raise ValueError(f"{name}: expected XLSX")
    observed = {"url": url, "sha256": sha(data), "bytes": len(data)}
    if expected is not None and observed != expected:
        raise ValueError(f"{name}: source no longer matches the frozen bytes")
    if not cached:
        with tempfile.NamedTemporaryFile(dir=SNAPSHOTS, delete=False) as temporary:
            temporary.write(gzip.compress(data, mtime=0))
        Path(temporary.name).replace(path)
        locator.write_text(url)
    print(name, len(data), flush=True)
    return name, observed


def capture(market_2024, market_2025):
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    inventory = requests()
    inventory.update({"market-2024": market_2024, "market-2025": market_2025})
    with ThreadPoolExecutor(max_workers=12) as pool:
        result = dict(pool.map(fetch, inventory.items()))
    LOCK.write_text(json.dumps({"captured_utc": datetime.now(UTC).isoformat(),
                                "sources": result}, indent=2, sort_keys=True) + "\n")


def verified():
    inventory = json.loads(LOCK.read_text())["sources"]
    for name, expected in inventory.items():
        data = gzip.decompress(raw_path(name).read_bytes())
        if sha(data) != expected["sha256"] or len(data) != expected["bytes"]:
            raise ValueError(f"Source lock mismatch: {name}")
        yield name, data


def restore_locked():
    inventory = json.loads(LOCK.read_text())["sources"]
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = [pool.submit(fetch, (name, expected["url"]), expected) for name, expected in inventory.items()]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("market_2024", nargs="?")
    parser.add_argument("market_2025", nargs="?")
    parser.add_argument("--restore-locked", action="store_true", help="Fetch and verify the existing lock without altering it")
    args = parser.parse_args()
    if args.restore_locked and args.market_2024 is None:
        restore_locked()
    elif not args.restore_locked and args.market_2024 and args.market_2025:
        capture(args.market_2024, args.market_2025)
    else:
        parser.error("Pass --restore-locked or the two ISO-NE workbook URLs")
