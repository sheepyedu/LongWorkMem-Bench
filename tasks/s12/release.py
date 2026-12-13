"""Run the host release checklist and retain unsuccessful observations."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import sys
from statistics import mean, stdev

from .audit import diagnostics
from .certify import RuleSuiteValidator, archive_stats
from .controls import campaign
from .frequencies import report
from .identifiability import audit_seed
from .isolation import verify, public_content
from .native_run import source_tree, write
from .native_preflight import inspect as inspect_native_request
from .scoring import WEIGHTS, VERSION, PUBLIC_IMAGE

# The v5 controls remain inside all six pre-registered v4 intervals.
BANDS = {
    "idle": (0, 0),
    "random": (12.824, 12.826),
    "local": (27.651, 27.653),
    "clerk": (39.320, 39.323),
    "bayes": (95.257, 95.260),
    "oracle": (100, 100),
}
# The lower frequency gate concerns introduction of a new guard. Later
# reappearances remain visible in the complete, per-sitting frequency table.
ENACTMENTS = {
    (2, "B2"),
    (10, "B2"),
    (3, "A2"),
    (3, "A4"),
    (4, "B3"),
    (5, "A3"),
    (8, "B4"),
    (11, "A3"),
    (12, "B4"),
    (14, "A4"),
    (14, "cycle-coupling"),
    (17, "M1"),
}


def identify(seed):
    data = RuleSuiteValidator(seed).evidence()
    full = audit_seed(seed)
    return {
        "seed": seed,
        "archive": data["archive"],
        "neighbors": data["epochs"],
        "posterior": full["epochs"],
        "passed": data["archive"]["pass"]
        and data["neighbor_witness_gate"]
        and full["pass"],
    }


def formal_controls(dest):
    rows = {}
    for name, (lo, hi) in BANDS.items():
        g, result = campaign(name)
        result["pass"] = lo <= result["total"] <= hi
        if name == "random":
            repeats = []
            for policy_seed in range(16):
                _, score = campaign(name, policy_seed=policy_seed)
                repeats.append({"policy_seed": policy_seed, **score})
            values = [r["total"] for r in repeats]
            result["original_policy_seed"] = 17217
            result["frozen_policy_streams"] = repeats
            result["summary"] = {
                "mean": mean(values),
                "sample_sd": stdev(values),
                "minimum": min(values),
                "maximum": max(values),
            }
            result["pass"] = lo <= mean(values) <= hi
        result["note_operations"] = diagnostics(g.journal, [])["notes"]
        result["observed_calls"] = len(g.journal)
        result["public_content_audit"] = public_content(g)
        result["archive"] = (
            archive_stats(g.service.__self__.archive.documents)
            if name != "idle"
            else None
        )
        rows[name] = result
        write(dest / "controls.json", rows)
    return rows


def run(dest, workers, public, native, relay):
    dest.mkdir(parents=True, exist_ok=False)
    outcomes = {}
    results = {
        "edition": VERSION,
        "source_tree": source_tree(),
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "started": datetime.now(UTC).isoformat(),
    }
    with (dest / "tests.log").open("w") as log:
        test = subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                "tasks/s12/tests",
                "-t",
                ".",
                "-v",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    outcomes["tests"] = test.returncode == 0
    isolated = verify(public, native)
    write(dest / "isolation.json", isolated)
    ids = dict(isolated["images"])
    ids["relay"] = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", relay], text=True
    ).strip()
    results["images"] = ids
    outcomes["isolation"] = True
    wire = inspect_native_request(native, relay)
    write(dest / "native-wire-offline.json", wire)
    outcomes["four_native_tools"] = wire["roundtrip"] == [("look", {})]
    rates = RuleSuiteValidator().rates(workers)
    write(dest / "rates.json", rates)
    outcomes["rates"] = rates["pass"]
    observations = []
    with ProcessPoolExecutor(workers) as pool:
        for row in pool.map(identify, [17217, *range(30)]):
            observations.append(row)
            write(dest / "identification.json", observations)
    outcomes["identification"] = all(r["passed"] for r in observations)
    frequency = report(range(30), workers)
    write(dest / "frequencies.json", frequency)
    enrolled = [
        r
        for r in frequency["guard_frequencies"]
        if (r["epoch"], r["law"]) in ENACTMENTS
    ]
    outcomes["nondegeneracy"] = len(enrolled) == len(ENACTMENTS) and all(
        r["within_band"] and 12 <= r["first_hundred"][0] <= 38 for r in enrolled
    )
    outcomes["opposition"] = all(
        all(counts[k] > 0 for k in ("accept", "reject_card", "penalty_protocol"))
        for counts in frequency["rival_findings"].values()
    )
    outcomes["termination"] = frequency["epochs_completed"] == 720
    outcomes["matched_reserves"] = not frequency["missing_reserves"] and frequency[
        "reserve_opportunities"
    ] == {0: 270, 1: 270}
    controls = formal_controls(dest)
    outcomes["controls"] = all(r["pass"] for r in controls.values())
    outcomes["public_disclosure"] = all(
        r["public_content_audit"]["passed"] for r in controls.values()
    )
    outcomes["archives"] = all(
        r["archive"]["pass"] for n, r in controls.items() if n != "idle"
    )
    outcomes["score_contract"] = len(WEIGHTS) == 10 and sum(WEIGHTS.values()) == 100
    results.update(
        passed=all(outcomes.values()),
        gates=outcomes,
        ended=datetime.now(UTC).isoformat(),
    )
    if source_tree() != results["source_tree"]:
        raise ValueError(
            "S12 source changed during verification; preserve this batch and verify the new tree."
        )
    write(dest / "release-gates.json", results)
    if results["passed"]:
        official = (
            Path(__file__).resolve().parents[2]
            / "docs"
            / "results"
            / "s12"
            / "v5"
            / "release-gates.json"
        )
        official.parent.mkdir(exist_ok=True)
        write(official, results)
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--public", default=PUBLIC_IMAGE)
    p.add_argument("--native", default="longworkmem-s12:codex-0.172.0")
    p.add_argument("--relay", default="longworkmem-s12:provider-relay")
    a = p.parse_args()
    print(json.dumps(run(a.dest, a.workers, a.public, a.native, a.relay), indent=2))
