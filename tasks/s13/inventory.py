"""Build private source and coverage receipts for the immutable official vault."""

from collections import Counter, defaultdict
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
from .sources import ET
from .vault import View
from .assemble import load


def record(root):
    vault = root / "market_vault.sqlite"
    view = View.open(vault, 0)
    selected = load(root)
    lookup = {}
    for kind, rows in selected.items():
        for r in rows:
            lookup[kind, r["source_id"]] = r
    total_bytes = Counter()
    doc_size = defaultdict(list)
    months = defaultdict(Counter)
    tags = Counter()
    with gzip.open(root / "selected-source-records.jsonl.gz", "wt") as out:
        for identifier, kind, ts, source, sha, body in view.db.execute(
            "SELECT doc_id,category,published_utc,source_ref,sha,body FROM docs ORDER BY rowid"
        ):
            if hashlib.sha256(body.encode()).hexdigest() != sha:
                raise ValueError("Source body changed")
            refs = [
                x[0]
                for x in view.db.execute(
                    "SELECT symbol FROM tags WHERE doc_id=?", (identifier,)
                )
            ]
            raw = lookup.get((kind, source))
            receipt = dict(
                id=identifier,
                kind=kind,
                available_utc=ts,
                source_record=source,
                masked_sha256=sha,
                entities=refs,
            )
            if raw:
                receipt.update(
                    original_sha256=hashlib.sha256(raw["body"].encode()).hexdigest(),
                    source_url=raw["url"],
                )
            elif kind != "market_tape_daily":
                raise ValueError("Selected source missing from private source catalog")
            print(json.dumps(receipt, ensure_ascii=False), file=out)
            size = len(body.encode())
            doc_size[kind].append(size)
            total_bytes[kind] += size
            months[kind][datetime.fromtimestamp(ts, ET).strftime("%Y-%m")] += 1
            if kind == "news_wire":
                tags[
                    "target_tagged"
                    if any(s.startswith("EQ") for s in refs)
                    else "peer_or_hedge_only"
                    if refs
                    else "sector_only"
                ] += 1
    data = {
        "vault_bytes": vault.stat().st_size,
        "document_counts": {k: len(v) for k, v in doc_size.items()},
        "body_bytes": dict(total_bytes),
        "body_median_bytes": {k: median(v) for k, v in doc_size.items()},
        "monthly_counts": months,
        "news_scope": dict(tags),
        "target_earnings_count": 64,
    }
    (root / "coverage-final.json").write_text(json.dumps(data, indent=2))
    view.db.close()
    return data


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(record(p.parse_args().root)["news_scope"])
