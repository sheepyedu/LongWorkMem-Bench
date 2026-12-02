"""Download accession-bound reports and match their public filing date before staging."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from http.client import IncompleteRead
import json, re
from pathlib import Path
from bs4 import BeautifulSoup
from .sources import CHAINS, ET, snapshot
from .loans import SLUGS


def filing_dates(html):
    out = {}
    for row in BeautifulSoup(html, "lxml").select("tr"):
        cols = [c.get_text(" ", strip=True) for c in row.select("td")]
        accession = next(
            (c for c in cols if re.fullmatch(r"\d{10}-\d{2}-\d{6}", c)), None
        )
        if accession and cols[0] in ("10-Q", "10-K", "10-Q/A", "10-K/A"):
            out[accession] = datetime.strptime(cols[1], "%b %d, %Y").date()
    return out


def sections(html):
    desk = BeautifulSoup(html, "lxml").select_one(".sec-filing-container")
    if not desk:
        raise ValueError("Filing body unavailable")
    for elem in desk.select("script,style,ix\\:hidden,[hidden]"):
        elem.decompose()
    chunks = []
    current = []
    size = 0
    # Preserve the order and contents of tables and adjacent paragraphs.
    for block in desk.find_all(["table", "p", "h1", "h2", "h3", "li", "div"]):
        if block.find_parent("table") or (
            block.name != "table"
            and block.find(["table", "p", "h1", "h2", "h3", "li", "div"])
        ):
            continue
        line = " ".join(block.stripped_strings)
        if not line:
            continue
        if size + len(line) > 4500 and current:
            chunks.append("\n".join(current))
            current = []
            size = 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    if sum(map(len, chunks)) < 5000:
        raise ValueError("Insufficient report text")
    return chunks


def collect(root):
    def one(symbol):
        out = {}
        try:
            idx = snapshot(
                root,
                "catalog/" + symbol,
                "https://stocks-agent.dataknobs.com/sec-filings/" + symbol,
            )
            dates = filing_dates(idx)
        except (OSError, ValueError, IncompleteRead):
            dates = {}
        for form, page in (
            ("10-K", "annual-reports-10k"),
            ("10-Q", "quarterly-reports-10q"),
        ):
            url = f"https://companiesmarketcap.com/{SLUGS[symbol]}/{page}/"
            try:
                index = BeautifulSoup(
                    snapshot(root, f"index/{symbol}/{form}", url), "lxml"
                )
            except (OSError, ValueError, IncompleteRead) as exc:
                out[form] = {"error": str(exc)}
                continue
            for a in index.select("a[href]"):
                href = a["href"]
                m = re.fullmatch(
                    r"/[^/]+/sec-reports-10[kq]/(\d{10}-(?:24|25|26)-\d{6})/", href
                )
                if not m:
                    continue
                acc = m[1]
                try:
                    text = sections(
                        snapshot(
                            root,
                            symbol + "/" + acc,
                            "https://companiesmarketcap.com" + href,
                        )
                    )
                    day = dates.get(acc)
                    payload = {
                        "source": href,
                        "accession": acc,
                        "form": form,
                        "filed": str(day) if day else None,
                        "asof": int(
                            datetime.combine(
                                day + timedelta(days=1), time(), ET
                            ).timestamp()
                        )
                        if day
                        else None,
                        "sections": text,
                    }
                    (root / symbol / acc / "sections.json").write_text(
                        json.dumps(payload, ensure_ascii=False)
                    )
                    out[acc] = {"asof": payload["filed"], "parts": len(text)}
                except (ValueError, OSError, IncompleteRead) as exc:
                    out[acc] = {"error": str(exc)}
        return symbol, out

    with ThreadPoolExecutor(3) as ex:
        d = dict(ex.map(one, [s for ch in CHAINS.values() for s in ch]))
    (root / "coverage.json").write_text(json.dumps(d, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    collect(parser.parse_args().root)
