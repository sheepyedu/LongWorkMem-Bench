"""Sample immutable CC-NEWS archives across the final three months of the simulation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import gzip
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from warcio.archiveiterator import ArchiveIterator
from .sources import snapshot
from .wire_stream import company_mentions, INDUSTRY

NEWS_DOMAINS = (
    "finance.yahoo.com",
    "yahoo.com",
    "globenewswire.com",
    "businesswire.com",
    "prnewswire.com",
    "fool.com",
    "nasdaq.com",
    "marketbeat.com",
    "defensenews.com",
    "semiengineering.com",
    "fiercebiotech.com",
    "medtechdive.com",
    "utilitydive.com",
    "investing.com",
    "reuters.com",
    "apnews.com",
    "thefly.com",
    "semiconductor-digest.com",
    "barrons.com",
    "marketscreener.com",
    "etfdailynews.com",
    "tickerreport.com",
    "defenseworld.net",
    "benzinga.com",
)
SLUG = re.compile(
    r"semiconduct|electric.grid|power.grid|medical.device|defen[sc]e.contract|avionics|data.cent[er]{2}|wafer.fab",
    re.I,
)


def archives(root, month):
    base = (
        "https://data.commoncrawl.org/crawl-data/CC-NEWS/2026/"
        + month
        + "/warc.paths.gz"
    )
    paths = (
        gzip.decompress(snapshot(root / "official", "ccnews-paths-" + month, base))
        .decode()
        .splitlines()
    )
    # Select the first capture starting at or after noon UTC on each distinct calendar date.
    chosen = {}
    for path in sorted(paths):
        stamp = re.search(r"CC-NEWS-(\d{8})(\d{2})\d{4}-", path)
        if stamp and int(stamp[2]) >= 12:
            chosen.setdefault(stamp[1], path)
    return list(chosen.values())


def scan(root, path):
    directory = root / "late-captures"
    directory.mkdir(exist_ok=True)
    label = path.split("/")[-1]
    out = directory / (label + ".jsonl.gz")
    receipt = directory / (label + ".receipt.json")
    if out.exists() and receipt.exists():
        return
    tmp = out.with_suffix(".tmp")
    count = hits = 0
    url = "https://data.commoncrawl.org/" + path
    with (
        urlopen(
            Request(url, headers={"User-Agent": "AlphaDesk research"}), timeout=60
        ) as src,
        gzip.open(tmp, "wt") as sink,
    ):
        expected = int(src.headers.get("Content-Length", "0"))
        for record in ArchiveIterator(src):
            if (
                record.rec_type != "response"
                or not record.http_headers
                or record.http_headers.get_statuscode() != "200"
            ):
                continue
            count += 1
            address = record.rec_headers.get_header("WARC-Target-URI", "")
            host = (urlsplit(address).hostname or "").lower()
            slug = address.replace("-", " ")
            if not (
                any(host == h or host.endswith("." + h) for h in NEWS_DOMAINS)
                or company_mentions(slug)
                or SLUG.search(address)
            ):
                continue
            if "html" not in record.http_headers.get_header("Content-Type", "").lower():
                continue
            data = record.content_stream().read(2_000_001)
            if len(data) > 2_000_000:
                continue
            soup = BeautifulSoup(data, "lxml")
            head = soup.select_one("h1")
            node = soup.select_one(
                "[itemprop=articleBody], .article__body, .entry-content, .wp-block-post-content, .caas-body, article, .release-body"
            )
            if not head or not node:
                continue
            title = head.get_text(" ", strip=True)
            paras = [q.get_text(" ", strip=True) for q in node.select("p")]
            body = "\n".join(p for p in paras if len(p) > 40)
            if (
                len(body) < 400
                or len(re.findall(r"\b(?:the|and|was|for)\b", body[:1400], re.I)) < 4
            ):
                continue
            syms = company_mentions(title + " " + body[:2500])
            if not syms and not INDUSTRY.search(title):
                continue
            meta = soup.select_one(
                'meta[property="article:published_time"],meta[itemprop="datePublished"],time[datetime]'
            )
            published = meta.get("content") or meta.get("datetime") if meta else None
            if not published:
                continue
            try:
                r = datetime.fromisoformat(published.replace("Z", "+00:00"))
                t = datetime.fromisoformat(
                    record.rec_headers.get_header("WARC-Date").replace("Z", "+00:00")
                )
            except (TypeError, ValueError):
                continue
            if (
                not 0 <= (t.date() - r.date()).days <= 30
                or t.date().isoformat() > "2026-11-30"
            ):
                continue
            hit = dict(
                title=title,
                body=body,
                url=address,
                available_utc=int(t.timestamp()),
                published_day=str(r.date()),
                symbols=syms,
                source_warc=path,
                warc_record_id=record.rec_headers.get_header("WARC-Record-ID"),
            )
            print(json.dumps(hit, ensure_ascii=False), file=sink)
            hits += 1
    if count == 0:
        raise ValueError("Empty WARC")
    tmp.replace(out)
    receipt.write_text(
        json.dumps(dict(url=url, rows=count, hits=hits, expected_bytes=expected))
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--step", type=int, default=5)
    a = p.parse_args()
    jobs = []
    for m in ("09", "10", "11"):
        try:
            jobs.extend(archives(a.root, m)[:: a.step])
        except OSError as exp:
            print(m, exp, flush=True)
    with ThreadPoolExecutor(3) as pool:
        results = {f: pool.submit(scan, a.root, f) for f in jobs}
        for f, job in results.items():
            try:
                job.result()
                print(f, "complete", flush=True)
            except Exception as exp:
                print(f, str(exp), flush=True)
