"""Check the fixed C6 diagnostic record offline. Compare a second record if supplied."""
import hashlib
import json
import statistics
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
FORMAT = "c6-wal-control/1"
FIXED = {
    "wal_bytes": 1363604,
    "wal_sha256": "30ea9fdb953ec1831a24372247c1104845b2518bba462d786c55c13fe4062335",
    "requests_sha256": "0a3e660ca66d9a158b29630e2a03a503f0dfd7eac7282605ce022b157cbf1510",
    "replies_sha256": "984d357b42e67a9b1a4e2b6118dc17ea626278459db6d35bad9d4558746ffe92",
}
STAGES = ("pack", "write", "fsync", "commit", "get")
STARTS = ("startup", "restart")


def require(condition, field):
    if not condition:
        raise ValueError(field)


def positive(x):
    return type(x) is int and x > 0


def receipt(r):
    require(set(r) == {"user_us", "system_us", "output_blocks"} and
            all(type(v) is int and v >= 0 for v in r.values()), "wait4")
    total = r["user_us"] + r["system_us"]
    require(total > 0, "CPU")
    return total


def stats(values):
    median = statistics.median(values)
    return dict(median_us=median / 1000, range_pct=round(100 * (max(values) - min(values)) / median, 4))


def summarize(data):
    require(data["format"] == FORMAT and data["python"] == "3.12.16" and
            data["libc"] == ["glibc", "2.41"] and data["affinity"] == [data["cpu_index"]],
            "environment")
    require(type(data["cpu_index"]) is int and data["cpu_index"] >= 0 and
            data["kernel"] and data["cpu"], "CPU or kernel")
    require(data["components"] == components(), "components")
    require(len(data["trials"]) == 3, "trial count")
    metrics = {}
    for trial in data["trials"]:
        require(all(trial[k] == v for k, v in FIXED.items()), "workload or output")
        require(set(trial["wait4"]) == {"engine", "reopen"}, "lifetimes")
        for r in trial["wait4"].values():
            receipt(r)
        require(set(trial["ns"]) == set(STAGES + STARTS), "stages")
        for stage, values in trial["ns"].items():
            require(len(values) == (128 if stage in STAGES else 1)
                    and all(map(positive, values)), stage)
            if stage in STAGES:
                metrics.setdefault(stage + "_median", []).append(statistics.median(values))
                metrics.setdefault(stage + "_p99", []).append(sorted(values)[126])
            else:
                metrics.setdefault(stage, []).append(values[0])
    require(set(data["boundary"]) == {"main", "thread", "child"}, "boundary")
    for mode, case in data["boundary"].items():
        worker = case["worker_cpu_us"]
        main = case["main_cpu_us"]
        process = case["process_cpu_us"]
        total = receipt(case["wait4"])
        require(all(map(positive, (main, process, worker))), mode)
        # Linux thread and process clocks can differ slightly by accounting granularity.
        require(total + 2000 >= process >= main - 2000, "process CPU")
        if mode == "thread":
            require(process + 2000 >= main + worker, "thread CPU")
        elif mode == "child":
            require(total + 2000 >= process + worker, "child CPU")
        else:
            require(main + 2000 >= worker, "main CPU")
    return {k: stats(v) for k, v in metrics.items()}


def components():
    result = {name: sha for sha, name in
              (line.split() for line in (BASE / "SHA256SUMS").read_text().splitlines())}
    require(hashlib.sha256((BASE / "probe.py").read_bytes()).hexdigest() == result["probe.py"],
            "probe.py")
    result["image"] = "sha256:d497f3e5689c500c07dd6c13dee73cd21ed4da604e09ecd99059843c09ab8cd6"
    return result


def check(path):
    data = json.loads(Path(path).read_text())
    summary = summarize(data)
    require(summary == data["summary"], "summary")
    return summary


def compare(first, second):
    return {k: round(100 * (second[k]["median_us"] / v["median_us"] - 1), 4)
            for k, v in first.items()}


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--record":
        data = json.loads(Path(sys.argv[2]).read_text())
        data.update(format=FORMAT, components=components(), cpu_index=int(sys.argv[4]))
        data["summary"] = summarize(data)
        with open(sys.argv[3], "x") as f:
            print(json.dumps(data, sort_keys=True, separators=(",", ":")), file=f)
    elif 1 <= len(sys.argv) <= 3:
        first = check(sys.argv[1] if len(sys.argv) > 1 else BASE / "local.json")
        print(json.dumps(first if len(sys.argv) < 3 else
                         dict(change_pct=compare(first, check(sys.argv[2]))), indent=2))
    else:
        raise SystemExit("usage: python3 check.py [local.json [remote.json]]")
