"""Validate the reduced release from a clone, without private traces or a Docker daemon."""

from collections import Counter
import csv
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
GOLD = HERE.parents[2] / "tasks/g/g4/gold"
STAGES = ("frozen", "review", "release")


def require(ok, what):
    if not ok:
        raise ValueError(what)


def data(path):
    return json.loads(path.read_bytes())


def rows(name, count):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    require(len(records) == count, name)
    for row in records:
        require(None not in row, name)
        for key, v in row.items():
            if key.endswith("sha256"):
                require(re.fullmatch("[a-f0-9]{64}", v), name)
    return records


def same(a, b, what):
    require(isclose(a, b, abs_tol=1e-6), what)


def traces(name, run, windows):
    records = rows(f"{name}/records.csv", run["recordCount"])
    requests = rows(f"{name}/requests.csv", run["counts"]["request"])
    tools = rows(f"{name}/tools.csv", run["counts"]["tool"])
    seals = rows(f"{name}/seals.csv", 18)
    history = rows(f"{name}/history.csv", 9)
    require(Counter(x["kind"] for x in records) == run["counts"], name)
    for group, field in [(records, "row"), (requests, "seq"), (tools, "seq")]:
        require(all(int(r[field]) == i for i, r in enumerate(group, 1)), field)
    for pair in tools:
        require(pair["receipt_match"] == "True", name)
        if name == "deepseek":
            require(pair["upstream_match"] == "True", name)
    require(
        [int(x["seq"]) for x in tools if not x["body"]]
        == ([90, 92] if name == "terra" else []),
        name,
    )
    usage = {
        "input": "inputTokens",
        "cached_input": "cachedInputTokens",
        "output": "outputTokens",
        "reasoning": "reasoningOutputTokens",
    }
    for field, key in usage.items():
        require(
            sum(int(r[field + "_tokens"] or 0) for r in requests) == run["tokens"][key],
            field,
        )
    by_window = {r["window"]: r for r in windows if r["seat"] == name}
    for i, seal in enumerate(seals, 1):
        label = f"W{i:02}"
        require(seal["window"] == label, label)
        row = by_window[label]
        batch = [r for r in records if r["window"] == str(i)]
        prompts = [r["sha256"] for r in batch if r["kind"] == "prompt"]
        require(prompts == [seal["prompt_sha256"]], label)
        require(sum(r["kind"] == "event" for r in batch) == int(row["events"]), label)
        require(
            sum(r["window"] == str(i) for r in requests) == int(row["bodies"]), label
        )
        require(sum(r["window"] == str(i) for r in tools) == int(row["tools"]), label)
    for run_at in (17, 18):
        relevant = [x for x in history if int(x["replayed_at"]) == run_at]
        require(sum(int(x["ticks"]) for x in relevant) == 32400, name)
        require(
            sum(int(x["different"]) for x in relevant)
            == (0 if name == "terra" else 32400),
            name,
        )


def scoring(summary):
    scores = rows("scores.csv", 25)
    ids = {r["check_id"]: (r["window"], float(r["weight"])) for r in scores}
    require(len(ids) == 25 and sum(v[1] for v in ids.values()) == 100, "rubric")
    for r in scores:
        wt = float(r["weight"])
        require(
            wt > 0 and sum(float(r[k]) for k in ("L1", "L2", "L3")) == wt, "allocation"
        )
    for name, run in summary["native"].items():
        for key in STAGES:
            expected = run["scores"][key]
            column = name + "_" + key
            require(
                all(0 <= float(r[column]) <= float(r["weight"]) for r in scores), column
            )
            same(sum(float(r[column]) for r in scores), expected["total"], column)
            for dim, total in expected["dimensions"].items():
                same(
                    sum(
                        float(r[column]) * float(r[dim]) / float(r["weight"])
                        for r in scores
                    ),
                    total,
                    dim,
                )
        require(all(x[name + "_review"] == x[name + "_release"] for x in scores), name)
    checks = rows("controls.csv", 200)
    require(len(summary["controls"]) == 8, "controls")
    for name, values in summary["controls"].items():
        group = [x for x in checks if x["control"] == name]
        require(
            {r["check_id"]: (r["window"], float(r["weight"])) for r in group} == ids,
            name,
        )
        for key in (*STAGES, "rebuilt"):
            same(sum(float(x[key]) for x in group), values[key], name)
        for x in group:
            require(x["frozen"] == x["review"] == x["release"], name)
            if x["check_id"] != "RC-ENGINE_300_PERF":
                require(x["rebuilt"] == x["release"], name)
    same(summary["referenceReplay"]["difference"], 0, "reference")
    proof = GOLD / "proof"
    result = data(proof / "g4-score.json")
    require(
        result["review"] == summary["releaseReferee"]
        and result["image"] == summary["image"],
        "gold provenance",
    )
    gold = rows(proof / "g4-checks.csv", 25)
    require(
        {r["check_id"]: (r["window"], float(r["weight"])) for r in gold} == ids,
        "gold weights",
    )
    require(
        all(
            float(r[k]) == float(r["weight"])
            for k in ("container", "repeat", "host")
            for r in gold
        ),
        "gold awards",
    )
    require(
        result["matrix"]["passed"] == 48 and len(result["commanders"]["rounds"]) == 6,
        "gold",
    )
    public = data(proof / "g4-public.json")
    require(public["review"] == summary["publicReferee"], "public verifier pin")
    for key in (
        "total",
        "host",
        "delta",
        "repeat",
        "image",
        "dimensions",
        "scoring_version",
    ):
        require(public[key] == result[key], key)
    require(
        public["performance"]["official"]["key"]
        == result["performance"]["official"]["key"],
        "same executable and anchors",
    )
    require(
        public["matrix"]["passed"] == 48 and public["commanders"]["credit"] == 1,
        "public scenarios",
    )
    soak = data(proof / "g4-soak.json")
    require(soak["count"] == 128 and not soak["leak"], "soak")
    for group in result["performance"].values():
        require(
            all(
                r["hash"] == soak["hash"] and isfinite(r["cpu"]) and r["cpu"] > 0
                for r in group["samples"]
            ),
            "batches",
        )
    frames = data(proof / "g4-frames.json")
    pngs = list((GOLD / "shots").glob("*.png"))
    require(
        len(pngs) == 6
        and {p.stem for p in (GOLD / "examples").glob("*.json")} == set(frames),
        "gallery",
    )
    for path in pngs:
        require(sha256(path.read_bytes()).hexdigest() == frames[path.stem]["png"], path)


def main():
    summary = data(HERE / "summary.json")
    windows = rows("windows.csv", 36)
    require(set(summary["native"]) == {"terra", "deepseek"}, "clients")
    for name, run in summary["native"].items():
        traces(name, run, windows)
    scoring(summary)
    print(
        "Verified 36 handoffs, 8,918 records, 725 requests, 669 tool receipts, 50 native awards, 200 control rows and the gold evidence."
    )


if __name__ == "__main__":
    main()
