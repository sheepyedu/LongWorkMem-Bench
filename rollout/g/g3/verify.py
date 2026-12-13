"""Check the reduced public record without the private traces, Docker or the benchmark."""

import csv
import hashlib
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads((ROOT / path).read_text())


def table(path, delimiter=","):
    with (ROOT / path).open(newline="") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(value):
    return re.fullmatch("[a-f0-9]{64}", value.removeprefix("sha256:")) is not None


def validate_score(rows, column, totals):
    parts = dict(L1=0.0, L2=0.0, L3=0.0)
    for row in rows:
        score = float(row[column])
        require(0 <= score <= float(row["weight"]), column)
        if row["dimension"] in parts:
            parts[row["dimension"]] += score
        elif row["check"] == "G3-PILOT_GAUNTLET":
            parts["L2"] += score * 3 / 20
            parts["L3"] += score * 17 / 20
        elif row["check"] == "G3-ENGINE_PERF_GC":
            parts["L1"] += score * 8 / 15
            parts["L2"] += score * 7 / 15
        else:
            raise ValueError(row["check"])
    for key, value in dict(total=sum(parts.values()), **parts).items():
        require(math.isclose(value, float(totals[key]), rel_tol=0, abs_tol=1e-6), (column, key))


def validate_client(name, scores):
    folder = Path(name)
    manifest = read(folder / "manifest.json")
    turns = table(folder / "windows.csv")
    require([int(t["turn"]) for t in turns] == list(range(1, 51)), name)
    require(
        [int(t["turn"]) for t in turns if int(t["compactions"])] == manifest["compactionTurns"],
        name,
    )
    for t in turns:
        require(digest(t["snapshot"]), name)
        require(int(t["telemetry"]) == (7 if 26 <= int(t["turn"]) <= 30 else 0), t["window"])
    for kind, number, count, hashes in [
        ("tools", "call", "tools", ["argumentsSha256", "resultSha256"]),
        ("events", "event", "nativeEvents", ["sha256"]),
        ("requests", "request", "requests", ["sha256"]),
    ]:
        records = table(folder / (kind + ".csv"))
        require(len(records) == manifest["audit"][{"tools": "receipts"}.get(kind, count)], kind)
        for i, row in enumerate(records, 1):
            require(int(row[number]) == i and all(digest(row[h]) for h in hashes), (kind, i))
        for t in turns:
            require(
                sum(r["turn"] == t["turn"] for r in records) == int(t[count]), (kind, t["turn"])
            )
        if kind == "requests":
            for field, key in zip(
                ("input", "cached", "output", "reasoning"),
                ("inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens"),
            ):
                require(
                    sum(int(r[field] or 0) for r in records) == manifest["usage"][key], (name, key)
                )
        if kind == "tools":
            require(all(r["receiptMatches"] == "1" for r in records), name)
            require(
                sum(not r["matchedRequest"] for r in records)
                == len(manifest["audit"]["missingFullResultInRequest"]),
                name,
            )
        if kind == "events":
            require(
                sum(int(r["variableNameOnly"]) for r in records)
                == manifest["audit"]["variableNameOnly"],
                name,
            )
    for key, label in (("2", "frozen"), ("2.3", "v23"), ("3", "v3")):
        validate_score(scores, name + "_" + label, manifest["grades"][key])
    print(name, manifest["grades"]["3"]["total"], "points across", len(turns), "deliveries")


def main():
    scores = table("checks.csv")
    details = table("control-checks.csv")
    require(len(scores) == len({r["check"] for r in scores}) == 24, "score rows")
    require([r["check"] for r in scores] == [r["check"] for r in details], "control rows")
    validate_score(scores, "weight", dict(total=100, L1=18, L2=52, L3=30))
    for name in ("terra", "deepseek"):
        validate_client(name, scores)
    controls = table("controls.csv")
    require(len(controls) == len({(r["control"], r["inputs"]) for r in controls}) == 12, "controls")
    for r in controls:
        validate_score(details, r["control"] + "_" + r["inputs"], r)
        require(r["host"] == r["docker"] == r["total"] and float(r["delta"]) == 0, r["control"])
    gold = read("gold.json")
    require(gold["container"] == gold["host"] and gold["delta"] == 0, "Gold replay")
    validate_score(scores, "gold", dict(total=gold["host"], **gold["dimensions"]))
    require(sum(v["rows"] for v in read("routes.json").values()) == 230400, "sweep")
    require(read("flights.json")["host_equals_docker"], "flight checks")
    frames = ROOT.parents[2] / "tasks/g/g3/gold/screenshots"
    gallery = json.loads((frames / "frames.json").read_text())
    require(len(gallery) == 10, "gallery")
    for name, rec in gallery.items():
        require(
            hashlib.sha256((frames / name).read_bytes()).hexdigest()
            == rec["sha256"].removeprefix("sha256:"),
            name,
        )
    assets = table("artifacts.tsv", "\t")
    require(len(assets) == len({a["path"] for a in assets}) > 0, "inventory")
    for a in assets:
        require(
            a["path"].startswith("/mnt/oss/CPU-DEV/")
            and digest(a["sha256"])
            and int(a["bytes"]) > 0,
            "inventory",
        )
    print(
        "Verified all score columns, controls, public ledgers, inventory format and ten local PNGs."
    )


if __name__ == "__main__":
    main()
