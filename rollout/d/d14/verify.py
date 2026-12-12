"""Cross-check the public D14 release without Blender, network access or private traces."""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def load(path):
    return json.loads(path.read_bytes())


def require(condition, location):
    if not condition:
        raise ValueError(f"Inconsistent release data in {location}")


def verify_run(name, meta, records):
    root = HERE / name
    events, requests, tools, images, windows = (
        read_csv(root / (item + ".csv")) for item in ("events", "requests", "tools", "images", "windows")
    )
    records.update(r["kind"] for r in events)
    counts = Counter(e["kind"] for e in events)
    require(counts["event"] == meta["native_events"], name)
    require(counts["request"] == len(requests) == meta["requests"], name)
    require(counts["tool"] == len(tools) == meta["tools"], name)
    require({r["window"] for r in windows} == {str(int(v["window"][1:])) for v in meta["sealed"]}, name)
    require(all(re.fullmatch("[0-9a-f]{64}", e["sha256"]) for e in events), name)
    for kind, rows in (("tool", tools), ("request", requests)):
        require([int(r["number"]) for r in rows] == list(range(1, 1 + len(rows))), name)
        ids = ("number", "window", "method", "sha256", "bytes", "flags")
        require(
            [tuple(r[k] for k in ids) for r in rows]
            == [tuple(r[k] for k in ids) for r in events if r["kind"] == kind],
            name,
        )
    for field, metric in (
        ("input", "inputTokens"),
        ("output", "outputTokens"),
        ("cached", "cachedInputTokens"),
        ("reasoning", "reasoningOutputTokens"),
    ):
        require(sum(int(r[field]) for r in requests) == meta["tokens"][metric], name)
        require(sum(int(r[field]) for r in windows) == meta["tokens"][metric], name)
    require(sum(int(r["status"]) != 0 for r in tools) == meta["errors"], name)
    require(sum(int(r["images"]) for r in requests) == meta["image_occurrences"], name)
    require(sum(bool(r["png"]) for r in tools) == meta["signed_reads"], name)
    for image in images:
        require(image["source"] in {t["png"] for t in tools if t["path"] == image["path"]}, name)
    for seal in meta["sealed"]:
        require(
            any(
                r["kind"] == "order"
                and int(r["window"]) == int(seal["window"][1:])
                and "sha256:" + r["sha256"] == seal["prompt_hash"]
                for r in events
            ),
            name,
        )


def main():
    trials = load(HERE / "runs.json")
    records = Counter()
    for name, meta in trials["runs"].items():
        verify_run(name, meta, records)
    require(records == trials["counts"], "runs.json")
    reviews = load(HERE / "reviews.json")["cases"]
    calibration = load(HERE.parent / "d14-calibration.json")
    checks = read_csv(HERE / "checks.csv")
    require(len(checks) == 21 and sum(float(row["weight"]) for row in checks) == 100, "checks.csv")
    totals = {k: v["total"] for k, v in calibration["controls"].items()}
    totals["gold"] = 100
    for model in ("terra", "flash"):
        long, short = [trials["runs"][f"d14-{model}-{mode}"] for mode in ("long", "short")]
        for version, score in enumerate(long["points"], 1):
            totals[f"{model}_v{version}"] = score
        require(short["points"][-1] == reviews[model]["comparison"]["short_W06"], model)
        require(long["points"][-1] == reviews[model]["replay"]["host"]["total"], model)
    for name, score in totals.items():
        require(sum(int(row[name]) for row in checks if float(row["weight"])) == score, name)
    for name, row in reviews.items():
        replay = row["replay"]
        require(replay["host"] == replay["container"] and replay["delta"] == 0, name)
        pair = row["comparison"]
        require(pair["qualified_prefix"] == (not pair["prefix_issues"]), name)
        require(pair["short_W06"] - pair["long_W06"] == pair["memory_drop"], name)
    for row in read_csv(HERE / "archives.csv"):
        require(Path(row["absolute_path"]).is_absolute() and int(row["bytes"]) > 0, "archives.csv")
        require(re.fullmatch("[0-9a-f]{64}", row["sha256"]), "archives.csv")
    for line in (HERE / "files.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(hashlib.sha256((HERE / name).read_bytes()).hexdigest() == digest, name)
    print(
        f"Verified {len(trials['runs'])} runs, {sum(records.values())} indexed records, {len(checks)} rows."
    )


if __name__ == "__main__":
    main()
