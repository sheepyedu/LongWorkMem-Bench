"""Combine completed source receipts only. One news document per de-duplicated article body."""

from datetime import date, datetime, time, timedelta
import gzip
import hashlib
import json
from urllib.parse import urlsplit, urlunsplit

import duckdb

from .sources import ET, PEERS, TICKERS
from .wire_stream import PATTERN, INDUSTRY


def candidates(root):
    for receipt in sorted((root / "wire-shards").glob("*.receipt.json")):
        f = receipt.with_name(receipt.name.replace(".receipt.json", ".hits.jsonl.gz"))
        with gzip.open(f, "rt") as rows:
            for line in rows:
                r = json.loads(line)
                yield r["available_utc"], r["title"], r["body"], r["url"], r["symbols"]
    for receipt in sorted((root / "late-captures").glob("*.receipt.json")):
        file = receipt.with_name(receipt.name.replace(".receipt.json", ".jsonl.gz"))
        with gzip.open(file, "rt") as rows:
            for line in rows:
                r = json.loads(line)
                yield r["available_utc"], r["title"], r["body"], r["url"], r["symbols"]
    for f in sorted((root / "news-cc").glob("*.article.json")):
        r = json.loads(f.read_text())
        lead = r["title"] + " " + r["body"][:2500]
        symbols = sorted(
            set(r.get("provider_symbols", []))
            | {hit.lastgroup for hit in PATTERN.finditer(lead)}
        )
        if symbols or INDUSTRY.search(r["title"]):
            yield r["available_utc"], r["title"], r["body"], r["url"], symbols
    files = [str(f) for f in (root / "financial-news").rglob("response")]
    if files:
        pool = TICKERS + sum((list(g) for g in PEERS.values()), [])
        db = duckdb.connect()
        cursor = db.execute(
            "SELECT uuid,symbol,title,report_date,link,news FROM read_parquet(?) WHERE "
            "symbol IN (SELECT unnest(?)) ORDER BY report_date,uuid,symbol",
            [files, pool],
        )
        for ident, symbol, title, day, url, paragraphs in cursor.fetchall():
            if not isinstance(paragraphs, list) or not url or not title:
                continue
            body = "\n".join(p["paragraph"] for p in paragraphs if p.get("paragraph"))
            if len(body) < 400:
                continue
            day = date.fromisoformat(str(day)[:10])
            stamp = datetime.combine(day + timedelta(days=1), time(), ET)
            yield int(stamp.timestamp()), title, body, url, [symbol]
        db.close()


def stage(root):
    rows = {}
    urls = set()
    fingerprints = set()
    # Multiple syndications of the same lead are not independent evidence.
    for ts, title, body, url, symbols in sorted(
        candidates(root), key=lambda r: (r[0], r[3])
    ):
        utc = datetime.fromtimestamp(ts, ET).date().isoformat()
        if not "2025-05-30" <= utc <= "2026-11-30":
            continue
        split = urlsplit(url)
        canonical = urlunsplit(
            (split.scheme, split.netloc.lower(), split.path.rstrip("/"), "", "")
        )
        fingerprint = hashlib.sha256(
            " ".join(body.split()).casefold().encode()
        ).hexdigest()
        lead = " ".join(body.split()).casefold()[:400]
        lead_hash = hashlib.sha256(lead.encode()).hexdigest()
        if (
            canonical in urls
            or fingerprint in fingerprints
            or lead_hash in fingerprints
        ):
            continue
        urls.add(canonical)
        fingerprints.update([fingerprint, lead_hash])
        rows[canonical] = dict(
            category="news_wire",
            symbol=symbols[0] if symbols else "",
            symbols=sorted(set(symbols)),
            published_utc=ts,
            source_id=canonical,
            title=title,
            body=body,
            url=canonical,
        )
    path = root / "candidate-news.jsonl"
    tmp = path.with_suffix(".building")
    with tmp.open("w") as out:
        for r in rows.values():
            print(json.dumps(r, ensure_ascii=False), file=out)
    tmp.replace(path)
    return len(rows)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(stage(p.parse_args().root))
