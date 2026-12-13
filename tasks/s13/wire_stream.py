"""Stream dated CC-NEWS articles, keeping only attributable company or industry reporting."""

import argparse
import ahocorasick
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import hashlib
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

from .sources import snapshot

NAMES = {
    "COHU": "Cohu",
    "AEHR": "Aehr Test",
    "AAOI": "Applied Optoelectronics",
    "ICHR": "Ichor Systems|Ichor Holdings",
    "AGX": "Argan Inc|Gemma Power Systems",
    "VICR": "Vicor",
    "CTS": "CTS Corporation",
    "BDC": "Belden",
    "MRCY": "Mercury Systems",
    "NSSC": "Napco Security",
    "LASR": "nLIGHT",
    "PLAB": "Photronics",
    "MMSI": "Merit Medical",
    "ATRC": "AtriCure",
    "OFIX": "Orthofix",
    "IART": "Integra LifeSciences",
    "AMAT": "Applied Materials",
    "LRCX": "Lam Research",
    "TER": "Teradyne",
    "KLAC": "KLA Corporation|KLA Corp",
    "ON": "onsemi|ON Semiconductor",
    "NXPI": "NXP Semiconductors",
    "MCHP": "Microchip Technology",
    "ADI": "Analog Devices",
    "COHR": "Coherent Corp",
    "LITE": "Lumentum",
    "UCTT": "Ultra Clean Holdings",
    "KLIC": "Kulicke",
    "ETN": "Eaton Corp|Eaton Electrical",
    "PWR": "Quanta Services",
    "EMR": "Emerson Electric",
    "HUBB": "Hubbell",
    "VRT": "Vertiv",
    "NVT": "nVent",
    "GEV": "GE Vernova",
    "GE": "GE Aerospace|General Electric",
    "AES": "AES Corporation|AES Corp",
    "FE": "FirstEnergy",
    "ROK": "Rockwell Automation",
    "RTX": "Raytheon|RTX Corp|Pratt & Whitney|Collins Aerospace",
    "LMT": "Lockheed Martin",
    "LHX": "L3Harris",
    "NOC": "Northrop Grumman",
    "GD": "General Dynamics",
    "HII": "Huntington Ingalls|Newport News Shipbuilding",
    "CW": "Curtiss.Wright",
    "TDY": "Teledyne",
    "HEI": "HEICO",
    "KTOS": "Kratos Defense",
    "OSIS": "OSI Systems",
    "MDT": "Medtronic",
    "SYK": "Stryker",
    "BSX": "Boston Scientific",
    "ABT": "Abbott Laboratories|Abbott Medical",
    "BAX": "Baxter International",
    "ISRG": "Intuitive Surgical",
    "ZBH": "Zimmer Biomet",
    "TFX": "Teleflex",
    "STE": "STERIS",
    "PEN": "Penumbra Inc|Penumbra System",
    "EW": "Edwards Lifesciences",
}
PATTERN = re.compile(
    "|".join(f"(?P<{k}>\\b(?:{v})\\b)" for k, v in NAMES.items()), re.I
)
INDUSTRY = re.compile(
    r"semiconductor|microchip|wafer fab|data.cent(?:re|er)|power grid|electric grid|substation|medical device|surgical robot|cardiac device|avionics|defen[sc]e contract|power electronics",
    re.I,
)


MATCHER = ahocorasick.Automaton()
for _symbol, _patterns in NAMES.items():
    for _name in _patterns.split("|"):
        for _term in (
            {_name.replace(".", "-"), _name.replace(".", " ")}
            if "." in _name
            else {_name}
        ):
            MATCHER.add_word(_term.lower(), (_symbol, len(_term)))
MATCHER.make_automaton()


def company_mentions(lead):
    text = lead.lower()
    symbols = set()
    for end, (sym, length) in MATCHER.iter(text):
        start = end - length + 1
        if (start and text[start - 1].isalnum()) or (
            end + 1 < len(text) and text[end + 1].isalnum()
        ):
            continue
        if sym == "SYK" and not re.search(
            r"medical|orthop|surg|hospital|stock|(?:ticker|nyse).{0,8}syk", text
        ):
            continue
        symbols.add(sym)
    return sorted(symbols)


def convert(row):
    m = row.get("metadata") or row
    body = row.get("text") or ""
    title = m.get("title") or ""
    url = m.get("url") or ""
    if (
        not isinstance(body, str)
        or len(body) < 400
        or not title
        or not url.startswith("https://")
    ):
        return
    try:
        release = datetime.fromisoformat(m["date"].replace("Z", "+00:00"))
        archive = datetime.fromisoformat(m["warc_date"].replace("Z", "+00:00"))
    except (KeyError, AttributeError, ValueError):
        return
    # The WARC timestamp is always UTC (ISO without a zone in this dataset).
    if archive.tzinfo is None:
        archive = archive.replace(tzinfo=timezone.utc)
    day = release.date()
    if (
        not "2025-05-30" <= day.isoformat() <= "2026-11-30"
        or not 0 <= (archive.date() - day).days <= 35
    ):
        return
    if archive.date().isoformat() > "2026-11-30":
        return
    # Multiple unrelated stories or navigation widgets do not establish a company tag.
    lead = title + " " + body[:2500]
    syms = company_mentions(lead)
    if not syms and not INDUSTRY.search(title):
        return
    # Require English text; reject translations, tables of links and duplicate headlines.
    if (
        len(
            re.findall(
                r"\b(?:the|with|and|from|this|said|company)\b", body[:1500], re.I
            )
        )
        < 4
    ):
        return
    return dict(
        title=title,
        body=body,
        url=url,
        available_utc=int(archive.timestamp()),
        published_day=day.isoformat(),
        symbols=syms,
        source_warc=m.get("file_path"),
        publisher=m.get("publisher"),
    )


def collect(root, per_month=None, stride=1, start=0):
    dataset = "AbedGarra/ccnews2024plus"
    base = root / "official/newssets"
    meta = json.loads(
        snapshot(
            base,
            "AbedGarra--ccnews2024plus",
            "https://huggingface.co/api/datasets/" + dataset,
        )
    )
    files = sorted(
        r["rfilename"]
        for r in meta["siblings"]
        if re.fullmatch(r"202[56]_\d\d/\d+\.jsonl\.gz", r["rfilename"])
        and r["rfilename"][:7] >= "2025_05"
    )
    # Interleave months to spread the first extraction pass across the calendar.
    files.sort(key=lambda f: (int(f.split("/")[1].split(".")[0]), f))
    target = root / "wire-shards"
    target.mkdir(exist_ok=True)
    if per_month:
        files = [f for f in files if int(f.split("/")[1].split(".")[0]) < per_month]
    files = [
        f
        for f in files
        if (int(f.split("/")[1].split(".")[0]) - start) % stride == 0
        and int(f.split("/")[1].split(".")[0]) >= start
    ]

    def one(f):
        key = f.replace("/", "_")
        dest = target / (key + ".hits.jsonl.gz")
        receipt = target / (key + ".receipt.json")
        if receipt.exists() and dest.exists():
            return
        url = f"https://huggingface.co/datasets/{dataset}/resolve/{meta['sha']}/{f}?download=true"
        tmp = dest.with_suffix(".tmp")
        count = kept = 0
        sha = hashlib.sha256()
        with (
            urlopen(
                Request(url, headers={"User-Agent": "AlphaDesk academic research"}),
                timeout=40,
            ) as resp,
            gzip.GzipFile(fileobj=resp) as stream,
            gzip.open(tmp, "wt") as out,
        ):
            for line in stream:
                count += 1
                sha.update(line)
                try:
                    doc = convert(json.loads(line))
                except (ValueError, TypeError):
                    continue
                if doc:
                    doc.update(
                        dataset_revision=meta["sha"], source_shard=f, source_row=count
                    )
                    print(json.dumps(doc, ensure_ascii=False), file=out)
                    kept += 1
        tmp.replace(dest)
        temp = receipt.with_suffix(".tmp")
        temp.write_text(
            json.dumps(
                dict(url=url, rows=count, kept=kept, decoded_sha256=sha.hexdigest())
            )
        )
        temp.replace(receipt)

    with ThreadPoolExecutor(4) as pool:
        jobs = {f: pool.submit(one, f) for f in files}
        for i, (f, j) in enumerate(jobs.items()):
            try:
                j.result()
            except Exception as exc:
                print(f, str(exc), flush=True)
            if (i + 1) % 32 == 0:
                print(i + 1, "of", len(files), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--per-month", type=int)
    p.add_argument("--stride", type=int, default=1)
    p.add_argument("--start", type=int, default=0)
    a = p.parse_args()
    collect(a.root, a.per_month, a.stride, a.start)
