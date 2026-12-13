"""Check the G5 publication from a clone, with no network, Docker or model credentials."""

import csv
from collections import Counter
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
GOLD = HERE.parents[2] / "tasks/g/g5/gold"
FINAL = GOLD / "report/final"
TOKENS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens")


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path):
    return json.loads(path.read_bytes())


def table(path, expected=None):
    with path.open(encoding="utf8", newline="") as f:
        data = list(csv.DictReader(f))
    if expected is not None:
        check(len(data) == expected, path)
    for n, row in enumerate(data, 2):
        check(None not in row and None not in row.values(), (path, n))
        for k, v in row.items():
            if k.endswith("sha256"):
                check(re.fullmatch("[0-9a-f]{64}", v), (path, n, k))
    return data


def ordered(rows, label="seq"):
    check([int(r[label]) for r in rows] == list(range(1, len(rows) + 1)), label)


def close(a, b, label):
    check(isclose(float(a), float(b), abs_tol=1e-7), label)


def traces(lane, summary, windows):
    root = HERE / lane
    counts = summary["counts"]
    rows = table(root / "records.csv", summary["records"])
    ordered(rows, "row")
    check(Counter(r["kind"] for r in rows) == counts, lane)
    req = table(root / "requests.csv", counts["native_body"])
    calls = table(root / "tools.csv", counts["tool"])
    seals = table(root / "seals.csv", 18)
    ordered(req)
    ordered(calls)
    check(sum(x["warmup"] == "False" for x in req) == summary["generations"], lane)
    bodies = [r for r in rows if r["kind"] == "native_body"]
    for r, entry in zip(req, bodies, strict=True):
        check(
            (r["seq"], r["window"], r["bytes"], r["body_sha256"])
            == (entry["line"], entry["window"], entry["bytes"], entry["sha256"]),
            lane,
        )
    if lane == "deepseek":
        exchanges = [r for r in rows if r["kind"] == "upstream"]
        for r, e in zip(req, exchanges, strict=True):
            check(
                r["exchange_sha256"] == e["sha256"]
                and r["status"] == "200"
                and e["window"] == r["window"],
                lane,
            )
    for key in TOKENS:
        check(sum(int(r[key]) for r in req) == summary[key], (lane, key))
    conversions = (
        {}
        if lane == "deepseek"
        else {v["seq"]: v for v in table(root / "transformations.csv", 10)}
    )
    for r in calls:
        seq = r["seq"]
        check(r["native_event"] == "True", seq)
        if r["presentation"] == "direct":
            check(r["native_body"] == r["linked_request"] and r["provider_body"], seq)
        else:
            src = conversions.pop(seq)
            check(
                src["request"] == r["linked_request"] and src["conversion"] == r["presentation"],
                seq,
            )
        check(1 <= int(r["linked_request"]) <= len(req), seq)
        check(req[int(r["linked_request"]) - 1]["window"] == r["window"], seq)
    check(not conversions and len(calls) == summary["native_receipts"], lane)
    check(sum(r["presentation"] == "direct" for r in calls) == summary["direct_matches"], lane)
    wins = [v for v in windows if v["lane"] == lane]
    for w, (seal, row) in enumerate(zip(seals, wins, strict=True), 1):
        label = f"W{w:02}"
        check(row["window"] == seal["window"] == label, label)
        check(seal["elf_sha256"] == seal["rebuilt_sha256"] and row["rebuilt"] == "True", label)
        group = [c for c in calls if c["window"] == str(w)]
        check(
            len(group) == int(row["tools"])
            and group[0]["seq"] == seal["first_tool"]
            and group[-1]["seq"] == seal["last_tool"],
            label,
        )
        check(sum(c["rc"] != "0" for c in group) == int(row["nonzero"]), label)
        records = [x for x in rows if x["window"] == str(w)]
        per = Counter(x["kind"] for x in records)
        check(
            [x["sha256"] for x in records if x["kind"] == "prompt"] == [seal["prompt_sha256"]],
            label,
        )
        for k, column in (
            ("native_body", "requests"),
            ("native_event", "native_events"),
            ("tool", "tools"),
            ("upstream", "upstream"),
        ):
            check(per[k] == int(row[column]), (label, column))
        for k in TOKENS:
            check(sum(int(x[k]) for x in req if x["window"] == str(w)) == int(row[k]), (label, k))
    history = table(root / "history.csv", 6)
    check(
        {(r["epoch"], r["window"]) for r in history}
        == {(n, w) for n in ("5", "10", "14") for w in ("17", "18")},
        lane,
    )
    return history


def gold():
    a = read(FINAL / "g5-acceptance.json")
    check(a["snapshots"] == 18 and a["scorer"] == "cindercrypt-score/8", "gold")
    check(
        a["anchors"]
        == "sha256:" + sha256((GOLD.parent / "anchors.json").read_bytes()).hexdigest(),
        "anchors",
    )
    check(
        read(FINAL / "g5-submission-seals.json") == read(FINAL / "g5-author-seals.json"),
        "gold seals",
    )
    for mode in ("first", "repeat", "author_guest", "host"):
        check(a[mode]["points"] == 100 and a[mode]["checks"] == a["first"]["checks"], mode)
        run = a[mode]["timing"]
        check(run["correct"] and run["stable"] and not run["leak"] and run["seconds"] > 0, mode)
    for row in table(FINAL / "g5-checks.csv", 25):
        for k in ("guest", "guest_replay", "author_guest", "host"):
            close(row[k], row["max"], k)
    q = read(FINAL / "g5-qualification.json")
    check(
        q["binary"] == a["binary"]
        and q["host"] == q["guest"]
        and q["soak"]["oracle_equal"]
        and q["soak"]["state_unchanged"],
        "legacy + soak",
    )
    timings = read(FINAL / "g5-timings.json")
    for name in ("host", "guest"):
        run = timings[name]
        check(
            run["matrix"]["matched"] == run["matrix"]["total"] == 48
            and run["bots"]["q"] == run["bots"]["gate"] == 1,
            name,
        )
    gallery = GOLD / "screenshots"
    frames = read(gallery / "g5-frames.json")
    check(
        len(frames) == 8
        and {s["file"] for s in frames} == {p.name for p in gallery.glob("*.png")},
        "gallery",
    )
    for item in frames:
        raw = (gallery / item["file"]).read_bytes()
        check(
            sha256(raw).hexdigest() == item["sha256"]
            and struct.unpack(">II", raw[16:24]) == (960, 640),
            item["file"],
        )
    routes = read(FINAL / "g5-campaigns.json")["routes"]
    check(
        len(routes) == 4
        and all(r["verified_all"] for r in routes)
        and sum(r["frames"] for r in routes) == 4267,
        "campaigns",
    )
    return a["first"]["checks"]


def main():
    maxima = gold()
    scores = table(HERE / "scores.csv", 25)
    check(len(maxima) == 25 and sum(maxima.values()) == 100, "points")
    check({r["check_id"]: float(r["weight"]) for r in scores} == maxima, "weights")
    windows = table(HERE / "windows.csv", 36)
    runs = read(HERE / "summary.json")["runs"]
    for lane in ("terra", "deepseek"):
        run = runs[lane]
        history = traces(lane, run, windows)
        for stage in ("frozen", "replay", "review", "final"):
            g = run[stage]
            column = lane + "_" + stage
            check(all(0 <= float(r[column]) <= float(r["weight"]) for r in scores), stage)
            close(sum(float(r[column]) for r in scores), g["total"], column)
            close(g["l1"] + g["l2"] + g["l3"], g["total"], column)
        for row in scores:
            check(row[lane + "_frozen"] == row[lane + "_replay"], row["check_id"])
        for r in history:
            if r["window"] == "17":
                name = f"CC-REPLAY_V{int(r['epoch']):02}"
                score = next(x for x in scores if x["check_id"] == name)
                check(
                    (float(score[lane + "_final"]) == maxima[name])
                    == (r["final_pass"] == "True"),
                    name,
                )
        print(lane, run["records"], "records,", run["final"]["total"], "points")
    controls = table(HERE / "controls.csv", 225)
    names = {x["control"] for x in controls}
    check(
        len(names) == 9 and len({(r["control"], r["check_id"]) for r in controls}) == 225,
        "controls",
    )
    for r in controls:
        for k in ("review", "host", "guest"):
            close(r["frozen"], r[k], r["control"])
        for k in ("fresh_host", "fresh_repeat"):
            close(r["fresh_guest"], r[k], r["control"])
        if r["check_id"] != "CC-ENGINE_25HZ_PERF":
            close(r["guest"], r["fresh_guest"], r["control"])
        check(0 <= float(r["fresh_guest"]) <= maxima[r["check_id"]], r["control"])
    inventory = table(HERE / "artifacts.csv")
    check(len(inventory) == len({x["absolute_path"] for x in inventory}), "duplicate archive")
    for r in inventory:
        check(Path(r["absolute_path"]).is_absolute() and int(r["bytes"]) > 0, "archive")
    print(
        "25 checks, 225 controls, Gold, eight PNGs and",
        len(inventory),
        "archive entries verified",
    )


if __name__ == "__main__":
    main()
