"""Derive separate isolated minus progressive deltas on the two scoped commissions."""

import argparse
import csv
import json
from pathlib import Path

from tasks.creation import desk


def compare(progressive, isolated, review_dirs=None):
    from .review import source_manifest

    a, b = [source_manifest(r) for r in (progressive, isolated)]
    for r, m in [(progressive, a), (isolated, b)]:
        desk.verify(r, m)
    n = b["targets"][0]
    if n not in (4, 7) or b["targets"] != [n] or a["mode"] != "progressive" or b["mode"] != "isolated-turn":
        raise ValueError("Expected W04 or W07 on an isolated prefix")
    if any(
        a[k] != b[k] for k in ("image", "material_version", "scoring_version", "variant", "seed", "control")
    ):
        raise ValueError("Different commission or environment")
    if any(a["runtime"].get(k) != b["runtime"].get(k) for k in ("model", "harness", "effort")):
        raise ValueError("Different native condition")
    if [r["snapshot_tree_hash"] for r in b["prefix"]] != [
        r["snapshot_tree_hash"] for r in a["blocks"][: n - 1]
    ]:
        raise ValueError("Different prefix")
    result = {}
    version = None
    for i, (run, mode) in enumerate([(progressive, "continuous"), (isolated, "reminded")]):
        folder = run
        if review_dirs is not None:
            folder = review_dirs[i]
            rec = desk.read(folder / "adjudication.json")
            if rec["source"] != desk.file_digest(run / "manifest.json") or (
                version is not None and rec["review"] != version
            ):
                raise ValueError("Reviews must use the same revision and match the submitted pair")
            version = rec["review"]
        with (folder / "checks.csv").open() as stream:
            records = [r for r in csv.DictReader(stream) if r["window"] == f"W{n:02}" and float(r["weight"])]
        possible = sum(float(r["weight"]) for r in records)
        if possible != {4: 18, 7: 20}[n]:
            raise ValueError("Incomplete scoped checks")
        result[mode] = sum(float(r["awarded"]) for r in records)
    return dict(window=n, possible=possible, **result, memory_drop=result["reminded"] - result["continuous"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("progressive", type=Path)
    p.add_argument("isolated", type=Path)
    p.add_argument("--review-dirs", type=Path, nargs=2)
    args = p.parse_args()
    print(json.dumps(compare(args.progressive, args.isolated, args.review_dirs)))
