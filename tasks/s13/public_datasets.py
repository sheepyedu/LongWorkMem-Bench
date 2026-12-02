"""Download immutable parquet shards used to reconstruct private S13 data."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow.parquet as pq

from .sources import snapshot

REPOS = {
    "company-fundamentals": r"data/(?:fundamentals_wide/period_year=202[456]|filings/knowledge_quarter=202[456]q[1-4])/.*",
    "us-economic-events": r"data/(?:releases|observations|events)/part-.*",
    "fomc-events": r"data/(?:documents|events)/part-.*",
    "us-treasury-events": r"data/(?:auction_announcements|auction_results|nominal_yield_curve)/part-.*",
    "earnings-calendar": r"data/(?:earnings|announcements)/part-.*",
    "insider-trading": r"data/transactions/knowledge_year=202[56]/.*",
    "sec-8k-events": r"data/(?:items|filings|exhibits)/part-.*",
}


def acquire(root, name):
    directory = root / "official" / "hf" / name
    repo = "ZipLime/" + name
    meta = json.loads(
        snapshot(directory.parent, name, "https://huggingface.co/api/datasets/" + repo)
    )
    files = [
        row["rfilename"]
        for row in meta["siblings"]
        if re.fullmatch(REPOS[name], row["rfilename"])
        and row["rfilename"].endswith(".parquet")
    ]
    if not files:
        raise ValueError(f"No matching parquet shards for {name}")
    dest = {
        "insider-trading": root / "regulatory/hf-z4",
        "sec-8k-events": root / "regulatory/hf-8k",
    }.get(name, directory / "shards")

    def fetch(filename):
        url = f"https://huggingface.co/datasets/{repo}/resolve/{meta['sha']}/{filename}?download=true"
        # Legacy receipts can pin an earlier valid version. Never mix versions in the same artifact.
        snapshot(dest, filename, url)
        file = pq.ParquetFile(dest / filename / "response")
        return filename, file.metadata.num_rows

    results, errors = {}, {}
    with ThreadPoolExecutor(3) as pool:
        jobs = {f: pool.submit(fetch, f) for f in files}
        for f, job in jobs.items():
            try:
                filename, count = job.result()
                results[filename] = count
            except Exception as exc:
                errors[f] = str(exc)
    report = {
        "repo": repo,
        "revision": meta["sha"],
        "rows_per_file": results,
        "errors": errors,
    }
    (directory / "coverage.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("datasets", nargs="+", choices=sorted(REPOS))
    args = p.parse_args()
    failed = False
    for name in args.datasets:
        report = acquire(args.root, name)
        failed |= bool(report["errors"])
        print(
            name,
            len(report["rows_per_file"]),
            "valid shards;",
            len(report["errors"]),
            "unavailable",
            flush=True,
        )
    raise SystemExit(int(failed))
