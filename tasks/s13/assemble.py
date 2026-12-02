"""Build a sealed release candidate only after the source quotas and reserves can be met."""

import argparse
from collections import defaultdict, deque
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3

from bs4 import BeautifulSoup
import duckdb
from .masking import Masker, universe
from .sources import ET
from .vault import COUNTS, insert_doc


def aliases(root, calendar):
    db = duckdb.connect()
    files = [str(f) for f in (root / "regulatory/hf-z4").rglob("response")]
    companies = db.execute(
        "SELECT DISTINCT ticker,issuer_name FROM read_parquet(?) WHERE ticker IN (SELECT unnest(?)) "
        "AND issuer_name IS NOT NULL",
        [files, list(universe())],
    ).fetchall()
    people = {
        r[0]
        for r in db.execute(
            "SELECT DISTINCT insider_name FROM read_parquet(?) WHERE ticker IN (SELECT unnest(?)) "
            "AND insider_name IS NOT NULL",
            [files, list(universe())],
        ).fetchall()
    }
    for file in (root / "transcripts").glob("*/*/parsed.json"):
        for t in json.loads(file.read_text())["turns"]:
            if t["speaker"].strip().casefold() != "operator":
                people.add(t["speaker"])
    cities = set()
    for directory in (root / "filings").iterdir():
        if directory.name not in universe():
            continue
        for file in directory.glob("*/response"):
            soup = BeautifulSoup(file.read_bytes(), "lxml")
            for node in soup.find_all(attrs={"name": "dei:EntityAddressCityOrTown"}):
                cities.add(node.get_text(strip=True))
    db.close()
    return Masker(calendar, companies, people, cities)


def choose(rows, n, required):
    indexed = {r["source_id"]: r for r in rows}
    missing = set(required) - set(indexed)
    if missing:
        raise ValueError(f"{len(missing)} required evidence records unavailable")
    chosen = [indexed[key] for key in sorted(required)]
    buckets = defaultdict(list)
    for r in rows:
        if r["source_id"] in required:
            continue
        d = datetime.fromtimestamp(r["published_utc"], ET)
        bucket = (r["symbol"], d.year, (d.month - 1) // 3)
        buckets[bucket].append(r)
    grouped = []
    for key, candidates in sorted(buckets.items()):
        ordered = sorted(
            candidates, key=lambda r: hashlib.sha256(r["source_id"].encode()).digest()
        )
        grouped.append(deque(ordered))
    while len(chosen) < n and grouped:
        remaining = []
        for group in grouped:
            chosen.append(group.popleft())
            if len(chosen) == n:
                break
            if group:
                remaining.append(group)
        grouped = remaining
    if len(chosen) != n:
        raise ValueError(f"Only {len(chosen)} distinct available for {n} slots")
    return chosen


def load(root):
    result = defaultdict(list)
    for file in ("candidate-news.jsonl", "candidate-disclosures.jsonl"):
        for line in (root / file).open():
            r = json.loads(line)
            result[r["category"]].append(r)
    return result


def assemble(root, out, required):
    by_kind = load(root)
    if out.exists():
        raise FileExistsError(out)
    expected = {k: n for k, n in COUNTS.items() if k != "market_tape_daily"}
    deficits = {
        k: max(0, n - len(by_kind[k]))
        for k, n in expected.items()
        if len(by_kind[k]) < n
    }
    if deficits:
        raise ValueError(
            "Insufficient substantive source documents: " + json.dumps(deficits)
        )
    work = out.with_suffix(".building")
    if work.exists():
        raise FileExistsError(work)
    shutil.copyfile(root / "market-published.sqlite", work)
    db = sqlite3.connect(work)
    try:
        cal = {
            date.fromisoformat(t): d
            for d, t in db.execute("SELECT day,trade_date FROM sessions")
        }
        transform = aliases(root, cal)
        symbols = universe()
        used = set()
        for k, n in expected.items():
            selected = choose(by_kind[k], n, set(required.get(k, [])))
            for doc in selected:
                title = transform.apply(doc["title"])
                body = transform.apply(doc["body"])
                key = hashlib.sha256(
                    " ".join(body.split()).casefold().encode()
                ).digest()
                if key in used:
                    raise ValueError("Duplicate normalized source body after masking")
                used.add(key)
                tags = sorted(
                    {
                        symbols[s]
                        for s in doc.get("symbols", [doc["symbol"]])
                        if s in symbols
                    }
                )
                insert_doc(
                    db, doc["published_utc"], k, title, body, doc["source_id"], tags
                )
        db.commit()
    except BaseException:
        db.close()
        work.unlink(missing_ok=True)
        raise
    db.close()
    work.replace(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("reserves", type=Path)
    a = p.parse_args()
    assemble(a.root, a.output, json.loads(a.reserves.read_text()))
