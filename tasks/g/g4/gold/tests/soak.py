"""Observe repeated, complete battles in one measured process, including natural collections."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import median

from tasks.creation import desk
from tasks.g.g4 import performance


def observe(base, count):
    root = base / "g4-release"
    manifest = desk.load(root)
    desk.verify(root, manifest)
    original = desk.read(root / "g4-performance.json")
    record = performance.measure(
        root / "snapshots/18", manifest["image"], root / "g4-meter/out", repeat=count
    )
    rows = record["samples"]
    if record["hash"] != original["hash"] or not all(row["gc"] for row in rows):
        raise ValueError("work or meter mismatch")
    desk.write(base / "g4-series.json", record)
    drops = [i for i in range(1, len(rows)) if rows[i]["gc"][1] < rows[i - 1]["gc"][1]]
    summary = dict(
        count=len(rows),
        hash=record["hash"],
        leak=record["leak"],
        median_cpu_seconds=record["seconds"],
        median_allocated_bytes=median(x["gc"][0] for x in rows),
        peak_rss_bytes=max(x["rss"] for x in rows),
        peak_managed_bytes=max(x["gc"][1] for x in rows),
        final_rss_bytes=rows[-1]["rss"],
        final_managed_bytes=rows[-1]["gc"][1],
        after_collection=[
            dict(
                iteration=i + 1,
                managed_bytes=rows[i]["gc"][1],
                last_heap_bytes=rows[i]["gc"][2],
                rss_bytes=rows[i]["rss"],
            )
            for i in drops
        ],
    )
    desk.write(base / "proof/g4-soak.json", summary)
    print(summary, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("verification", type=Path)
    parser.add_argument("--count", type=int, default=128)
    args = parser.parse_args()
    observe(args.verification.resolve(strict=True), args.count)
