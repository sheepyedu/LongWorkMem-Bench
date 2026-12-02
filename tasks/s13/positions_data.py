"""Build historical short interest as a percentage of the last disclosed shares outstanding.

Keep settlement, publication, share-source and decision dates separate. Outputs stay on the host.
"""

import argparse
from bisect import bisect_right
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
from zipfile import ZipFile

from bs4 import BeautifulSoup
import duckdb
from lxml import etree

from .sources import ET, TICKERS, snapshot

RELEASE_DAYS = {
    2025: [
        (10, 27),
        (11, 26),
        (11, 25),
        (9, 25),
        (9, 27),
        (10, 25),
        (10, 24),
        (11, 26),
        (10, 24),
        (9, 24),
        (11, 25),
        (9, 24),
    ],
    2026: [
        (12, 27),
        (10, 25),
        (10, 24),
        (10, 24),
        (11, 27),
        (9, 25),
        (10, 24),
        (11, 25),
        (10, 24),
        (9, 26),
        (10, 24),
        (9, 24),
    ],
}
ISHARES = {"IWM": "239710", "IHI": "239516"}
SPDR = {"XSD", "XLI"}


def etf_counts(root, symbol):
    if symbol in ISHARES:
        url = (
            "https://www.blackrock.com/varnish-api/blk-one01-product-data/product-data/api/v1/"
            "get-fund-document?appType=PRODUCT_PAGE&appSubType=ISHARES&targetSite=us-ishares&locale=en_US"
            f"&portfolioId={ISHARES[symbol]}&component=fundDownload&userType=individual"
        )
        raw = snapshot(root / "official", symbol + "-fund", url)
        # Only parse Historical. The publisher includes unescaped ampersands in unrelated holdings names.
        part = re.search(
            rb'<ss:Worksheet ss:Name="Historical">.*?</ss:Worksheet>', raw, re.S
        )
        if not part:
            raise ValueError("Missing Historical worksheet")
        xml = etree.fromstring(
            b'<root xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
            + part[0]
            + b"</root>"
        )
        lines = [
            r.xpath('./*[local-name()="Cell"]/*[local-name()="Data"]/text()')
            for r in xml.xpath('.//*[local-name()="Row"]')
        ]
    else:
        url = (
            "https://www.ssga.com/library-content/products/fund-data/etfs/us/navhist-us-en-"
            + symbol.lower()
            + ".xlsx"
        )
        location = root / "official" / (symbol.lower() + "-history")
        snapshot(location.parent, location.name, url)
        with ZipFile(location / "response") as z:
            strings = [
                "".join(s.itertext())
                for s in etree.fromstring(z.read("xl/sharedStrings.xml"))
            ]
            sheet = etree.fromstring(z.read("xl/worksheets/sheet1.xml"))
            lines = []
            for row in sheet.xpath('.//*[local-name()="row"]'):
                cells = []
                for cell in row:
                    v = cell.find("{*}v")
                    if v is not None:
                        cells.append(
                            strings[int(v.text)] if cell.get("t") == "s" else v.text
                        )
                lines.append(cells)
    header = next(i for i, line in enumerate(lines) if "Shares Outstanding" in line)
    col = lines[header].index("Shares Outstanding")
    for line in lines[header + 1 :]:
        if len(line) <= col or line[col] in ("--", ""):
            continue
        for fmt in ("%Y-%m-%d", "%b %d, %Y", "%d-%b-%Y"):
            try:
                day = datetime.strptime(line[0], fmt).date()
                break
            except ValueError:
                pass
        else:
            continue
        if day < date(2024, 1, 1):
            continue
        cell = line[col].strip().replace(",", "")
        if cell in ("N/A", "NA", "-", "—", "--", ""):
            continue
        if not re.fullmatch(r"[0-9.+Ee-]+", cell):
            raise ValueError(f"Unknown share field for {symbol} at {day}: {cell!r}")
        n = Decimal(cell)
        if n > 0 and int(n) == n:
            yield day + timedelta(days=1), int(n), url + "#" + str(day)


def stock_counts(root):
    con = duckdb.connect()

    def paths(folder):
        return [str(f) for f in folder.rglob("response")]

    key = dict(
        con.execute(
            "SELECT DISTINCT issuer_cik,ticker FROM read_parquet(?) WHERE ticker IN (SELECT unnest(?))",
            [paths(root / "regulatory/hf-z4"), TICKERS[:16]],
        ).fetchall()
    )
    wide = root / "official/hf/company-fundamentals/shards/data"

    def records(sql, part):
        return con.execute(sql, [paths(wide / part), list(key)]).fetchall()

    rows = records(
        "SELECT cik,accession_number,period_end,accepted_at,shares_outstanding FROM read_parquet(?) "
        "WHERE cik IN (SELECT unnest(?)) AND shares_outstanding_quality='ok' AND accepted_at IS NOT NULL "
        "AND shares_outstanding>0",
        "fundamentals_wide",
    )
    counts = {s: [] for s in TICKERS[:16]}
    for cik, acc, period, stamp, n in rows:
        if int(n) == n:
            counts[key[cik]].append(
                (stamp.astimezone(ET).date() + timedelta(days=1), int(n), acc)
            )
    filings = records(
        "SELECT accession_number,accepted_at FROM read_parquet(?) WHERE cik IN (SELECT unnest(?)) "
        "AND accepted_at IS NOT NULL",
        "filings",
    )
    timestamps = dict(filings)
    for s in counts:
        for f in sorted((root / "filings" / s).glob("*/sections.json")):
            meta = json.loads(f.read_text())
            acc = meta["accession"]
            stamp = timestamps.get(acc)
            if stamp:
                meta.update(
                    filed=str(stamp.astimezone(ET).date()), asof=int(stamp.timestamp())
                )
                f.write_text(json.dumps(meta, ensure_ascii=False))
            if not meta["asof"]:
                continue
            day = datetime.fromtimestamp(meta["asof"], ET).date()
            if stamp:
                day += timedelta(days=1)
            soup = BeautifulSoup((f.parent / "response").read_bytes(), "lxml")
            nodes = soup.find_all(
                attrs={
                    "name": re.compile(
                        r"^dei:EntityCommonStockSharesOutstanding$", re.I
                    )
                }
            )
            if s == "VICR":
                # The listed issue is common stock. The separately reported Class B is unlisted.
                nodes = [
                    node
                    for node in nodes
                    if (ctx := soup.find(id=node.get("contextref")))
                    and any(
                        v.get_text(strip=True) == "us-gaap:CommonStockMember"
                        for v in ctx.find_all("explicitmember")
                    )
                ]
            numbers = {
                int(
                    Decimal(re.sub("[,\\s]", "", node.get_text()))
                    * 10 ** int(node.get("scale", 0))
                )
                for node in nodes
                if re.fullmatch(r"[0-9,.\s]+", node.get_text())
            }
            if len(numbers) == 1 and min(numbers) > 0:
                # Cover page current-share count is later than the period-end balance sheet for the same accession.
                counts[s] = [r for r in counts[s] if r[2] != acc]
                counts[s].append((day, numbers.pop(), acc + "#DEI"))
    con.close()
    return counts


def reports(series, counts, releases):
    history = sorted(counts)
    if not history:
        raise ValueError("No published shares-outstanding denominator")
    share_days = [v[0] for v in history]
    rows = []
    for observation in sorted(series, key=lambda r: r["settlementDate"]):
        settled = date.fromisoformat(observation["settlementDate"])
        j = bisect_right(releases, settled)
        i = bisect_right(share_days, settled) - 1
        if i < 0 or j == len(releases) or (releases[j] - settled).days > 18:
            continue
        if observation.get("revisionFlag"):
            # FINRA returns the corrected value without its correction timestamp. Never backdate it.
            continue
        n = observation["currentShortPositionQuantity"]
        if type(n) is not int or n < 0:
            raise ValueError("Invalid short position")
        day, denom, ref = history[i]
        rows.append(
            {
                "settled": str(settled),
                "published": str(releases[j]),
                "short_shares": n,
                "denominator_shares": denom,
                "denominator_available": str(day),
                "denominator_source": ref,
                "pct": float(Decimal(n) * 100 / denom),
            }
        )
    return rows


def build(root):
    releases = sorted(
        date(y, m, d)
        for y, months in RELEASE_DAYS.items()
        for m, days in enumerate(months, 1)
        for d in days
    )
    shares = stock_counts(root)
    shares.update({s: list(etf_counts(root, s)) for s in set(ISHARES) | SPDR})
    output = {}
    for symbol in TICKERS:
        obs = json.loads((root / "short-interest" / (symbol + ".json")).read_text())
        output[symbol] = reports(obs, shares[symbol], releases)
    dest = root / "short-interest" / "point-in-time.json"
    dest.with_suffix(".tmp").write_text(json.dumps(output, indent=2))
    dest.with_suffix(".tmp").replace(dest)
    return {s: len(v) for s, v in output.items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(build(p.parse_args().root))
