"""Public D15 receipts must agree without opening any private model or artwork files."""

import csv
import json
import re
from collections import Counter
from pathlib import Path

from tasks.d.d7.calibrate import EXPECTED
from tasks.d.d7.suite import SCORING

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "rollout/d/d15"


def read(p):
    return json.loads(p.read_text())


def rows(p):
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def test_runs_have_matching_packet_and_event_ledgers():
    counts = Counter()
    runs = rows(DATA / "summary.csv")
    assert len(runs) == 4
    for info in runs:
        folder = DATA / info["run"]
        m = read(folder / "manifest.json")
        assert m["images"] and not m["native_faults"] and not m["native_leaks"]
        ledger = rows(folder / "ledger.csv")
        packets = rows(folder / "requests.csv")
        tools = rows(folder / "tools.csv")
        assert [row["sha256"] for row in ledger if row["kind"] == "request"] == [
            p["packet_sha256"] for p in packets
        ]
        assert all(re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) for r in ledger)
        assert len(packets) == int(info["requests"])
        assert len(tools) == int(info["tool_receipts"]) == m["counts"]["tool"]
        assert m["image_receipts"] == int(info["read_reference"]) + int(
            info["read_preview"]
        )
        assert sum(int(r["status"]) != 0 for r in tools) == int(info["failed_tools"])
        assert not ({"error", "label", "args", "result"} & tools[0].keys())
        assert Counter(r["kind"] for r in ledger) == m["counts"]
        counts.update(m["counts"])
        for p in packets:
            orders = list(map(int, p["orders_seen"].split(",")))
            assert max(orders) <= int(p["window"])
            if m["mode"] == "isolated-turn":
                assert orders == [1, 6]
    assert counts == dict(
        event=2765, request=332, tool=398, order=18, **{"trace-file": 33}
    )


def test_published_frozen_review_and_prefix_pairing():
    for run in rows(DATA / "summary.csv"):
        folder = DATA / run["run"]
        manifest = read(folder / "manifest.json")
        g = read(folder / "review.json")
        assert g["scoring_version"] == SCORING
        assert g["source"] == manifest["source"]
        assert float(run["frozen"]) == read(folder / "frozen.json")["observed_points"]
        for n, field in [(1, "frozen"), (4, "review_4"), (5, "final_5")]:
            checks = rows(folder / f"checks-score{n}.csv")
            assert sum(float(x["awarded"]) for x in checks) == float(run[field])
            assert sum(float(x["weight"]) for x in checks) == float(run["budget"])
        if manifest["mode"] == "progressive":
            replay = read(folder / "replay.json")
            assert replay["host"] == replay["container"]
            assert replay["delta"] == 0 and len(manifest["previews"]) == 6
            assert replay["host"]["total"] == float(run["final_5"])
            for report in read(folder / "ablation.json").values():
                assert (
                    report["prefix"]["snapshot_tree_hash"]
                    == manifest["seals"][4]["snapshot_tree_hash"]
                )
                assert report["qualified"] and report["max"] == 22
                assert report["short_W06"] - report["long_W06"] == report["memory_drop"]
        else:
            assert g["total"] is None and g["observed_possible_points"] == 22


def test_gold_and_control_receipts():
    gold = REPO / "gold/d15/validation"
    g = read(gold / "grade.json")
    assert g["scoring_version"] == SCORING and g["total"] == 100
    assert read(gold / "review-original.json")["changes"] == []
    assert read(gold / "pixels.json")["compared_to_rebuild"]
    for name in ("replay", "review-original-replay"):
        report = read(gold / f"{name}.json")
        assert report["host"] == report["container"] and report["delta"] == 0
    for surface in read(gold / "surfaces.json").values():
        assert (
            surface["poses"] == 26
            and not surface["unplanned_pairs"]
            and not surface["self_crossing_frames"]
        )
    controls = read(DATA.parent / "d15-calibration.json")
    assert controls.keys() == EXPECTED.keys()
    for key, (score, failed) in EXPECTED.items():
        d = controls[key]
        assert len(d["totals"]) == 3 and set(d["totals"].values()) == {score}
        assert d["offline"]["host"] == d["offline"]["container"]
        assert d["offline"]["delta"] == 0
        if failed is None:
            assert len(d["failed"]) == 16
        else:
            assert d["failed"] == failed
