"""Collect public source snapshots outside the player filesystem. No trading credentials."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from http.client import IncompleteRead
from urllib.error import HTTPError
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

CHAINS = {
    "SEMI": ("COHU", "AEHR", "AAOI", "ICHR"),
    "IND": ("AGX", "VICR", "CTS", "BDC"),
    "DEF": ("MRCY", "NSSC", "LASR", "PLAB"),
    "MED": ("MMSI", "ATRC", "OFIX", "IART"),
}
# A proposed industry comparison set. Real trading and corpus freeze require a
# dated issuer-source citation for each accepted relationship.
PEERS = {
    "SEMI": (
        "AMAT",
        "LRCX",
        "TER",
        "KLAC",
        "ON",
        "NXPI",
        "MCHP",
        "ADI",
        "COHR",
        "LITE",
        "UCTT",
        "KLIC",
    ),
    "IND": ("ETN", "PWR", "EMR", "HUBB", "VRT", "NVT", "GEV", "GE", "AES", "FE", "ROK"),
    "DEF": (
        "RTX",
        "LMT",
        "LHX",
        "NOC",
        "GD",
        "HII",
        "CW",
        "TDY",
        "HEI",
        "KTOS",
        "OSIS",
    ),
    "MED": (
        "MDT",
        "SYK",
        "BSX",
        "ABT",
        "BAX",
        "ISRG",
        "ZBH",
        "TFX",
        "STE",
        "PEN",
        "EW",
    ),
}
HEDGES = {"SEMI": "XSD", "IND": "XLI", "DEF": "IWM", "MED": "IHI"}
NYSE = {"AGX", "CTS", "BDC"}
ET = ZoneInfo("America/New_York")
TICKERS = [s for chain in CHAINS.values() for s in chain] + list(HEDGES.values())


def snapshot(root, label, url):
    folder = root / label
    folder.mkdir(parents=True, exist_ok=True)
    body = folder / "response"
    receipt = folder / "source.json"
    if receipt.exists():
        meta = json.loads(receipt.read_text())
        data = body.read_bytes()
        if meta["url"] != url or meta["sha256"] != hashlib.sha256(data).hexdigest():
            raise ValueError(f"Snapshot mismatch: {label}")
        return data
    with urlopen(
        Request(
            url,
            headers={
                "User-Agent": "AlphaDesk research (github.com/sheepyedu/LongWorkMem-Bench)"
            },
        ),
        timeout=35,
    ) as resp:
        data = resp.read()
    tmp = folder / "response.tmp"
    tmp.write_bytes(data)
    tmp.replace(body)
    meta = {
        "url": url,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    tmp = folder / "source.tmp"
    tmp.write_text(json.dumps(meta, indent=2))
    tmp.replace(receipt)
    return data


def daily_bars(data, symbol, through="2026-11-30"):
    r = json.loads(data)["chart"]["result"][0]
    if r["meta"]["symbol"].upper() != symbol:
        raise ValueError("Wrong instrument in OHLCV response")
    q = r["indicators"]["quote"][0]
    rows = {}
    for i, ts in enumerate(r["timestamp"]):
        day = datetime.fromtimestamp(ts, ET).date().isoformat()
        if day > through:
            continue
        fields = [q[k][i] for k in ("open", "high", "low", "close", "volume")]
        if None in fields:
            continue
        o, h, l, c, v = fields
        if not 0 < l <= min(c, o) <= max(c, o) <= h or v < 0:
            raise ValueError("Invalid exchange bar")
        day = datetime.fromtimestamp(ts, ET).date().isoformat()
        if day in rows:
            raise ValueError("Duplicate exchange bar")
        rows[day] = fields
    return rows


def borrow_bars(data):
    html = data.decode().replace('\\"', '"')
    m = re.search(r'"chart:ib".{0,512}?"bars":', html)
    if not m:
        raise ValueError("No published IB borrow-fee chart")
    values, _ = json.JSONDecoder().raw_decode(html[m.end() :])
    rows = {}
    for date, op, hi, lo, cl, inventory in values:
        day = datetime.strptime(date, "%Y%m%d").date().isoformat()
        if cl is None or inventory is None:
            continue
        if day in rows or cl < 0 or inventory < 0:
            raise ValueError("Invalid stock-loan observation")
        rows[day] = {"annual_pct": cl, "available_shares": inventory}
    return rows


def collect(root):
    output = {}

    def one(symbol):
        market = "nyse" if symbol in HEDGES.values() or symbol in NYSE else "nasdaq"
        urls = {
            "ohlcv": f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=5y&interval=1d&events=div%2Csplits",
            "borrow": f"https://chartexchange.com/symbol/{market}-{symbol.lower()}/borrow-fee/",
        }
        if symbol not in HEDGES.values():
            urls["call_index"] = (
                f"https://earningscall.biz/e/{market}/s/{symbol.lower()}"
            )
        for kind, url in urls.items():
            try:
                data = snapshot(root, symbol + "/" + kind, url)
                if kind == "ohlcv":
                    rows = daily_bars(data, symbol)
                elif kind == "borrow":
                    rows = borrow_bars(data)
                else:
                    paths = set(
                        re.findall(
                            r'href="(/e/[^"]+/y/20(?:25|26)/q/q[1-4])"', data.decode()
                        )
                    )
                    output[(symbol, kind)] = {"reports": len(paths)}
                    for path in sorted(paths):
                        snapshot(
                            root,
                            symbol
                            + "/calls/"
                            + path.split("/y/")[1].replace("/q/", "-"),
                            "https://earningscall.biz" + path,
                        )
                    continue
                if not rows:
                    raise ValueError("No observations")
                output[(symbol, kind)] = {
                    "rows": len(rows),
                    "first": min(rows),
                    "last": max(rows),
                }
            except (
                OSError,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                IncompleteRead,
                HTTPError,
            ) as e:
                output[(symbol, kind)] = {"error": str(e)}

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one, TICKERS))
    (root / "coverage.json").write_text(
        json.dumps({f"{s}/{k}": v for (s, k), v in sorted(output.items())}, indent=2)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    collect(parser.parse_args().root)
