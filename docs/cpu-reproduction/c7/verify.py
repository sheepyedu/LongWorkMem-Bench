"""Verify C7 small9 receipts. Only --raw requires the offline fixture."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median

HERE = Path(__file__).resolve().parent
EXPECTED = {
    "input": "ec96c5aa2679859ab1300328b08db54ab5705f99e544869eb909a81aebe9620e",
    "output": "ba277a1e33b9535003859f505ea45b3d7ef9cf99968297c173f5eb72572c66b9",
    "shape": [144, 208],
    "dtype": "uint8",
}
CASES = ("baseline", "anchor")
ROUNDS = (1, 2, 3)
COSTS = "983ca3d00829bd5098d0f9d84dce10d08f67ddd6cf2565c0064ab833ff741806"
IMAGE = "sha256:5fe821f0cff596fb0c64c8cb988f026a3aa15cd643773abf9f2a573ca747c005"
SAMPLE = "a1bbaecaf21c9a9ce047f361e9061f6080c5fece17588389662f80c32694371f"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def positive(n):
    return type(n) in (float, int) and math.isfinite(n) and n > 0


def aggregate(root, runs):
    costs = root / "kit/costs.tsv"
    require(digest(costs) == COSTS, "cost table mismatch")
    table = {}
    for line in costs.read_text().splitlines():
        code, op, weight = line.split()
        units = float(weight) * 12
        require(units.is_integer(), "cost cannot be represented in twelfths")
        table[code] = (op, int(units))
    compact = {}
    for key, run in runs.items():
        if "-count-" not in key:
            continue
        path = root / "raw" / (key + ".hist")
        require(digest(path) == run["hist_sha256"], key + " histogram SHA-256")
        seen = set()
        bins = Counter()
        for line in path.read_text().splitlines():
            code, count = line.split()
            require(re.fullmatch(r"(?:[0-9a-f]{2}){1,15}", code) and code not in seen
                    and int(count) > 0, key + " invalid histogram row")
            seen.add(code)
            bins[table.get(code, ("unseen", 0))] += int(count)
        compact[key] = [[op, weight, n] for (op, weight), n in sorted(bins.items())]
    return compact


def instruction_cost(bins):
    total = missing = unseen = cost = 0
    seen = set()
    for op, weight, count in bins:
        require(isinstance(op, str) and op and (op, weight) not in seen
                and type(weight) is int and weight >= 0 and type(count) is int and count > 0,
                "invalid compact histogram")
        seen.add((op, weight))
        total += count
        if weight == 0:
            missing += count
        if op == "unseen":
            unseen += count
        cost += weight * count
    require(cost > 0, "empty or unweighted histogram")
    return dict(total=total, unknown=missing, unseen=unseen, coverage=1 - missing / total,
                weighted=round(cost / 12, 3))


def official(record):
    require(record["version"] == "ranklab-cpu-anchor90-v1" and record["stream"] == 31,
            "wrong scorer or replay")
    case, = record["cases"]
    pairs = case["pairs_ms"]
    require(case["name"] == "small9" and case["weight"] == 4 and case["correct"] is True
            and len(pairs) == 12, "invalid official receipt")
    for row in pairs:
        require(row["correct"] is True and all(positive(row[k]) for k in ("base", "anchor", "solution")),
                "incorrect result or invalid timing")
    # Same R1 calculation as judge90.py, independent of NumPy and Docker.
    def log_ratio(a, b):
        return median(math.log(row[a] / row[b]) for row in pairs)

    gap, delta = log_ratio("base", "anchor"), log_ratio("anchor", "solution")
    band = math.log(1.05)
    require(gap > band, "unusable calibration")
    if delta < -band:
        fraction = 0.875 * max(0.0, (gap + delta) / (gap - band))
    elif delta <= band:
        fraction = 0.875
    else:
        fraction = 0.875 + 0.125 * min(1.0, (delta - band) / (math.log(1.5) - band))
    for field, expected in [("score", 4 * fraction), ("absolute_fraction", fraction),
                            ("anchor_over_candidate", math.exp(delta)),
                            ("stock_over_candidate", math.exp(log_ratio("base", "solution")))]:
        require(math.isclose(case[field], expected, rel_tol=1e-10, abs_tol=1e-10), field + " mismatch")
    return dict(wall_score=case["score"], wall_ms=median(row["solution"] for row in pairs),
                wall_speedup=case["stock_over_candidate"])


def summarize(records, histograms):
    require(records["format"] == "c7-small9/1", "unknown protocol")
    host, runs = records["host"], records["runs"]
    require(host["fixture_manifest"] == digest(HERE / "fixture.sha256")
            and host["packages_manifest"] == digest(HERE / "packages.sha256"), "manifest mismatch")
    require(host["arch"] == "x86_64" and host["image"] == IMAGE
            and host["sample_sha256"] == SAMPLE == digest(HERE / "sample.py"), "host or workload mismatch")
    require(len(host["cores"]) == len(set(host["cores"])) == 2, "CPU pinning mismatch")
    require(set(runs) == {f"{c}-{m}-{i}" for c in CASES for m in ("native", "count", "official")
                          for i in ROUNDS}, "incomplete or extra receipts")
    require(set(histograms) == {k for k in runs if "-count-" in k}, "missing or extra histograms")
    rows = {}
    for case in CASES:
        rows[case] = []
        for i in ROUNDS:
            native, counted, grade = (runs[f"{case}-{mode}-{i}"] for mode in ("native", "count", "official"))
            for item in (native, counted):
                require(item["name"] == case and all(item[k] == v for k, v in EXPECTED.items()),
                        "input/output mismatch")
                require(len(item["ns"]) == 24 and all(type(n) is int and n > 0 for n in item["ns"])
                        and positive(item["container_ns"]), "invalid sample timing")
            require(re.fullmatch("[a-f0-9]{64}", counted["hist_sha256"]), "missing SHA-256")
            rows[case].append(dict(rep=i, native_us=median(native["ns"]) / 1000,
                                   count_us=median(counted["ns"]) / 1000,
                                   overhead=counted["container_ns"] / native["container_ns"],
                                   **instruction_cost(histograms[f"{case}-count-{i}"]),
                                   **official(grade)))
    summary = {"runs": rows, "costs_sha256": COSTS, "host": host, "sample": EXPECTED}
    summary["medians"] = {}
    summary["ranges"] = {}
    for case, samples in rows.items():
        med, ranges = {}, {}
        for field in samples[0]:
            if field == "rep":
                continue
            values = [r[field] for r in samples]
            med[field] = median(values)
            ranges[field] = max(values) - min(values)
        summary["medians"][case] = med
        summary["ranges"][case] = ranges
    base, anchor = (summary["medians"][k] for k in CASES)
    summary["stock_over_anchor"] = {k: base[k] / anchor[k] for k in ("weighted", "native_us", "wall_ms")}
    summary["anchor_wins"] = {k: sum(a[k] < b[k] for a, b in zip(rows["anchor"], rows["baseline"]))
                              for k in ("weighted", "native_us", "wall_ms")}
    return summary


def write_or_check(path, data):
    if path.exists():
        require(json.loads(path.read_text()) == data, f"{path.name} does not match receipts")
    else:
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path)
    ap.add_argument("--raw", action="store_true")
    args = ap.parse_args()
    root = args.directory
    records = json.loads((root / "receipts.json").read_text())
    compact = root / "histograms.json"
    if args.raw:
        write_or_check(compact, aggregate(root, records["runs"]))
    summary = summarize(records, json.loads(compact.read_text()))
    write_or_check(root / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("medians", "stock_over_anchor", "anchor_wins")}, indent=2))


if __name__ == "__main__":
    main()
