"""FINRA settlement observations with an independently verifiable dissemination calendar."""

import argparse, json, hashlib
from pathlib import Path
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
from .sources import TICKERS

URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"


def collect(root):
    root.mkdir(exist_ok=True, parents=True)

    def one(s):
        query = {
            "compareFilters": [
                {"compareType": "equal", "fieldName": "symbolCode", "fieldValue": s}
            ],
            "limit": 5000,
        }
        p = root / (s + ".json")
        if p.exists():
            d = json.loads(p.read_text())
        else:
            with urlopen(
                Request(
                    URL,
                    data=json.dumps(query).encode(),
                    headers={
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                ),
                timeout=30,
            ) as r:
                d = json.load(r)
        if (
            not isinstance(d, list)
            or not d
            or any(r["symbolCode"] != s for r in d)
            or len(d) >= 5000
        ):
            raise ValueError("Unexpected symbol or pagination")
        p.write_text(json.dumps(d))
        return {
            "symbol": s,
            "rows": len(d),
            "first": min(x["settlementDate"] for x in d),
            "last": max(x["settlementDate"] for x in d),
            "request": query,
            "url": URL,
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }

    with ThreadPoolExecutor(2) as ex:
        rows = list(ex.map(one, TICKERS))
    (root / "observations.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    collect(p.parse_args().root)
