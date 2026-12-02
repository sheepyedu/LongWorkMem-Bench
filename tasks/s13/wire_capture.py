"""Resolve real sector and issuer articles from archival CDX ranges; retain successes across retries."""

import argparse
import gzip
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from .news_archive import BAD, KEYWORDS, PUBLISHERS, article, block_list, chunk


def cached_index(root, idx, catalog):
    cache = root / "blocks" / idx
    cache.mkdir(parents=True, exist_ok=True)
    base = "https://data.commoncrawl.org/cc-index/collections/" + idx + "/indexes/"

    def read(row):
        name, off, n = row
        target = cache / f"{name}-{off}.jsonl.gz"
        if target.exists():
            return
        result = []
        for line in chunk(base + name, int(off), int(n)).splitlines():
            key, ts, body = line.split(b" ", 2)
            group = PUBLISHERS.get(key.decode(errors="replace").split(")", 1)[0] + ")")
            if not group:
                continue
            rec = json.loads(body)
            url = rec["url"].split("?")[0].rstrip("/")
            if (
                rec.get("status") != "200"
                or rec.get("mime") != "text/html"
                or BAD.search(url)
            ):
                continue
            if (
                group in ("finance", "wire")
                and url not in catalog
                and not KEYWORDS.search(url)
            ):
                continue
            if (
                rec.get("languages", "eng") not in ("eng", None)
                or not 2000 < int(rec["length"]) < 3_500_000
            ):
                continue
            rec.update(group=group, capture=ts.decode())
            result.append(rec)
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(
            gzip.compress(b"".join(json.dumps(r).encode() + b"\n" for r in result))
        )
        tmp.replace(target)

    rows = block_list(root, idx)
    errors = run(rows, read, 4)
    (cache / "errors.json").write_text(json.dumps(errors))
    return len(rows) - len(errors), len(rows)


def run(rows, operation, workers):
    errors = []
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(operation, r): r for r in rows}
        for f, r in futures.items():
            try:
                f.result()
            except Exception as e:
                errors.append([r if isinstance(r, list) else r["url"], str(e)])
    return errors


def articles(root, idx, catalog):
    fresh = []
    for f in sorted((root / "blocks" / idx).glob("*.gz")):
        for line in gzip.decompress(f.read_bytes()).splitlines():
            rec = json.loads(line)
            url = rec["url"].split("?")[0].rstrip("/")
            stamp = rec["capture"]
            if url in catalog:
                gap = (
                    datetime.strptime(stamp[:8], "%Y%m%d").date()
                    - datetime.fromisoformat(catalog[url]["day"]).date()
                ).days
                if not 0 <= gap <= 30:
                    continue
            else:
                # The release date in the URL only reduces requests. Actual publication
                # and archive timestamps are always validated by the HTML/WARC reader.
                months = {stamp[:4] + "[/-]" + stamp[4:6]}
                from datetime import timedelta

                prev = datetime.strptime(stamp[:8], "%Y%m%d") - timedelta(days=30)
                months.add(prev.strftime("%Y") + "[/-]" + prev.strftime("%m"))
                if not re.search("|".join(months), url):
                    continue
            fresh.append(rec)

    def fetch(r):
        dest = root / (r["digest"] + ".article.json")
        if dest.exists():
            return
        parsed = article(r)
        url = r["url"].split("?")[0].rstrip("/")
        parsed["provider_symbols"] = catalog.get(url, {}).get("symbols", [])
        parsed["capture"] = {
            k: r[k] for k in ("filename", "offset", "length", "digest", "capture")
        }
        dest.write_text(json.dumps(parsed))

    by_digest = {r["digest"]: r for r in fresh}
    errors = run(by_digest.values(), fetch, 3)
    (root / "blocks" / idx / "article-errors.json").write_text(json.dumps(errors))
    return len(by_digest) - len(errors), len(by_digest)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("indices", nargs="+")
    a = p.parse_args()
    catalog = {
        r["url"].split("?")[0].rstrip("/"): r
        for r in map(json.loads, (a.root / "nasdaq-catalog.jsonl").open())
    }
    for idx in a.indices:
        try:
            print(idx, "index", cached_index(a.root, idx, catalog), flush=True)
            print(idx, "captures", articles(a.root, idx, catalog), flush=True)
        except (OSError, ValueError) as error:
            print(idx, repr(error), flush=True)
