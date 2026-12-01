"""Regrade the two sealed v7 trajectories offline, against the orders those players saw."""

import argparse
import hashlib
import json
import tarfile
from collections import defaultdict
from copy import deepcopy
from pathlib import Path

from . import assignment, lineage_audit
from .engine import Sea
from .grade import evaluate, total_grade, warehouse_credit

# Pins are for archived inputs. Nothing is written to the old grades or transcripts.
PINS = {
    "folios-80": (
        "7a58a4bd421dd3eb9d73b024d131b69d68a10d8cdda2e83337c6eda1e2877a76",
        "b559dda1329833c78690208d9273d977fe28705aed39a33c348df488647e0be3",
    ),
    "folios-handover": (
        "35a99ec34469bf39e64dbe233cd319a79046871abf9e35326cbb02265e734e30",
        "16fc0fa15f96f2796b7c9f9ae188ecf62848ce6abf62f76106f27b5491f95bc8",
    ),
}


def regrade(items, targets):
    """Use the actual historical destination and eligible slips, even for the command replay."""
    parts = deepcopy(items)
    expedited_count = timely_count = accepted_count = 0
    for row in parts["purchasing"]:
        ev = row["evidence"]
        funded = sum(a["slot"] != "spot" for a in ev["awards"].values())
        row["points"] = assignment.score_cost(
            ev["invoice"], ev["best_feasible"], funded
        )
    for row in parts["warehouse"]:
        ev = row["evidence"]
        desk, slips = targets[row["object"]]
        q = lineage_audit.quality(ev["routed"], desk, slips)
        expedited = ev["expedited"] if "expedited" in ev else ev["timely"]
        row["points"], timely, accepted = warehouse_credit(
            ev["pickup_booked"], ev["receiving_booked"], q, expedited
        )
        row["max"] = 12
        expedited_count += expedited
        timely_count += timely
        accepted_count += accepted
    grade = total_grade(parts, 80)
    result = {
        "score": grade["score"],
        "checks": grade["checks"],
        "expedited": expedited_count,
        "timely_correct_desk": timely_count,
        "fully_accepted": accepted_count,
    }
    return result, parts


def rescore(root, name):
    base = root / name
    files = [base / "grade.json", base / "terra.tar.xz"]
    hashes = tuple(hashlib.sha256(f.read_bytes()).hexdigest() for f in files)
    if hashes != PINS[name]:
        raise ValueError(f"Unexpected historical artifact for {name}")
    old = json.loads(files[0].read_text())
    targets = {
        r["object"]: (
            r["evidence"]["required_desk"],
            [tuple(p) for p in r["evidence"]["eligible_slips"]],
        )
        for r in old["items"]["warehouse"]
    }
    original, new_parts = regrade(old["items"], targets)
    changed = [
        {
            "group": group,
            "object": a["object"],
            "old_units": a["points"],
            "new_units": b["points"],
        }
        for group, rows in new_parts.items()
        for a, b in zip(old["items"][group], rows, strict=True)
        if a["points"] != b["points"]
    ]

    # A second calculation checks whether delayed validation would change outcomes
    # with the exact same requests, including the unexecuted tails of old batches.
    with tarfile.open(files[1], "r:xz") as archive:
        manifest = json.load(archive.extractfile("manifest.json"))
        calls = defaultdict(list)
        for line in archive.extractfile("trace/mcp.jsonl"):
            row = json.loads(line)
            calls[int(row["phase"])].append(row)
    if manifest["status"] != "complete" or sorted(calls) != list(range(1, 81)):
        raise ValueError("Incomplete historical voyage")
    state = Sea()
    batch_boundaries_changed = []
    for watch in range(1, 81):
        state.start(watch)
        for row in calls[watch]:
            reply = state.tool(row["tool"], row["args"])
            if row["tool"] == "act" and len(reply.get("receipts", [])) != len(
                row["result"].get("receipts", [])
            ):
                batch_boundaries_changed.append(row["seq"])
    counterfactual, cf_parts = regrade(evaluate(state)["items"], targets)
    for group, rows in cf_parts.items():
        if [r["object"] for r in rows] != [r["object"] for r in new_parts[group]]:
            raise ValueError(f"Object inventory changed in {group}")
    changed_outcomes = [
        {
            "group": group,
            "object": a["object"],
            "recorded_units": a["points"],
            "fixed_command_units": b["points"],
        }
        for group, rows in cf_parts.items()
        for a, b in zip(new_parts[group], rows, strict=True)
        if a["points"] != b["points"]
    ]
    return {
        "archive": name,
        "grade_sha256": hashes[0],
        "trajectory_sha256": hashes[1],
        "original": old["score"],
        "observed_outcomes": original,
        "regraded_objects": sum(map(len, new_parts.values())),
        "changed_earned_units": changed,
        "warehouse_maximum_per_box": {"v7": 8, "rescored": 12},
        "fixed_commands_original_orders": counterfactual,
        "changed_batch_boundaries": batch_boundaries_changed,
        "counterfactual_unit_differences": changed_outcomes,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive_root", type=Path, nargs="?", default=Path("rollout/s8"))
    args = p.parse_args()
    print(json.dumps([rescore(args.archive_root, name) for name in PINS], indent=2))
