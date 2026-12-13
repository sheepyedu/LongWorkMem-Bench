"""Freeze reference and greedy plans under the same Linux limits as entrants."""

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .calibrate import jobs
from ..host.artifacts import tree_hash
from ..host.measurement import measure, adjudicate


def build(case, release, checker):
    meta = json.loads((case / "receipt.json").read_bytes())
    stamp = tree_hash(release)
    target = case / "linux-anchors.json"
    if target.exists():
        old = json.loads(target.read_bytes())
        if (
            old["release"] == stamp
            and old["input"] == meta["nominal_sha"]
            and old["physical"] == meta["physical_sha"]
        ):
            return old
    receipt = dict(
        release=stamp, input=meta["nominal_sha"], physical=meta["physical_sha"]
    )
    for label, mode in (("baseline", "greedy"), ("reference", "adaptive")):
        run = measure(
            release, case / "mission.gz", meta["budget_ms"], argv=("--strategy", mode)
        )
        with TemporaryDirectory() as td:
            result = adjudicate(checker, case / "physical.gz", run, td)["final"]
        if not result["valid"] or run["timeout"] or run["oom"] or run["exit"] != 0:
            raise ValueError(
                (
                    str(case),
                    label,
                    result,
                    run["elapsed_ms"],
                    run["timeout"],
                    run["exit"],
                )
            )
        plan = base64.b64decode(run["final"])
        (case / (label + ".linux.plan.gz")).write_bytes(gzip.compress(plan, mtime=0))
        receipt[label] = dict(
            value=result["value"],
            served=len(result["served"]),
            stereo=result["stereo"],
            relay=result["relay"],
            elapsed_ms=run["elapsed_ms"],
            plan_sha=hashlib.sha256(plan).hexdigest(),
        )
    if not receipt["baseline"]["value"] < receipt["reference"]["value"] < meta["upper"]:
        raise ValueError((case, receipt, meta["upper"]))
    tmp = case / "linux-anchors.next"
    tmp.write_text(json.dumps(receipt, sort_keys=True) + "\n")
    tmp.replace(target)
    return receipt


def metadata(case):
    m = json.loads((case / "receipt.json").read_bytes())
    a = json.loads((case / "linux-anchors.json").read_bytes())
    if m["nominal_sha"] != a["input"] or m["physical_sha"] != a["physical"]:
        raise ValueError("Anchor mission changed")
    m.update(baseline=a["baseline"], reference=a["reference"])
    return m


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("vault", "release", "checker"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    for ns, g, i in jobs():
        c = a.vault / ns / g / f"{i:03}"
        if not (c / "receipt.json").is_file():
            continue
        r = build(c, a.release, a.checker)
        print(ns, g, i, r["baseline"]["value"], r["reference"]["value"], flush=True)
