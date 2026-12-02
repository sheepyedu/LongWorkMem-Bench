"""Read the two historical IBKR charts printed on the public issuer page."""

import argparse, json, re
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
from pathlib import Path
from .sources import snapshot

SLUGS = {
    "COHU": "cohu",
    "AEHR": "aehr-test-systems",
    "AAOI": "applied-optoelectronics",
    "ICHR": "ichor-systems",
    "AGX": "argan",
    "VICR": "vicor",
    "CTS": "cts-corporation",
    "BDC": "belden",
    "MRCY": "mercury-systems",
    "NSSC": "napco-security-technologies",
    "LASR": "nlight",
    "PLAB": "photronics",
    "MMSI": "merit-medical",
    "ATRC": "atricure",
    "OFIX": "orthofix-medical",
    "IART": "integra-lifesciences",
    "XSD": "spdr-sp-semiconductor-etf",
    "XLI": "the-industrial-select-sector-spdr-fund",
    "IWM": "ishares-russell-2000-etf",
    "IHI": "ishares-us-medical-devices-etf",
}


def history(data, symbol):
    text = data.decode()
    if not re.search(r"\(" + symbol + r"\).*?cost to borrow", text, re.I | re.S):
        raise ValueError("Issuer mismatch")
    series = []
    for key in ("data2", "data4"):
        match = re.search(r"^" + key + r" = ", text, re.M)
        if not match:
            var = "data" if key == "data2" else "data3"
            match = re.search(r"^" + var + r'\["view_all"\] = ', text, re.M)
        if not match:
            raise ValueError("No historical chart")
        series.append(
            {
                x["d"]: x["v"]
                for x in json.JSONDecoder().raw_decode(text[match.end() :])[0]
            }
        )
    fees, qty = series
    return [
        (int(t), None if fees[t] is None else float(fees[t]) / 100, int(qty[t] or 0))
        for t in sorted(fees.keys() & qty.keys())
    ]


def collect(root):
    def one(item):
        symbol, slug = item
        try:
            raw = snapshot(
                root, symbol, f"https://companiesmarketcap.com/{slug}/cost-to-borrow/"
            )
            records = history(raw, symbol)
            if not records:
                raise ValueError("Empty historical series")
            (root / symbol / "observations.json").write_text(json.dumps(records))
            return symbol, {
                "rows": len(records),
                "first": records[0][0],
                "last": records[-1][0],
            }
        except (OSError, ValueError, IncompleteRead) as e:
            return symbol, {"error": str(e)}

    with ThreadPoolExecutor(3) as ex:
        out = dict(ex.map(one, SLUGS.items()))
    (root / "coverage.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    collect(p.parse_args().root)
