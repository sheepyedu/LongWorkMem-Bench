"""Seal each release in the stock G1 desk and replay the seals in local Chromium."""

import argparse
import csv
import shutil
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tasks.creation import desk, grading, run

from .. import cases, suite
from .build import publish
from .repair import repair

# The official entrypoint uses a fixed Docker mount. Bind only that path to
# the corresponding trusted local snapshot, leaving the inspector intact.
HOST = """
const browser = require('./browser.cjs');
const serve = browser.withBrowser;
browser.withBrowser = (_, fn) => serve(process.argv[1], fn);
require('./inspect.cjs');
"""


def native(command, **kwargs):
    mount = command[command.index("--volume") + 1]
    if not mount.endswith(":/project:ro"):
        raise ValueError("Unknown inspector mount")
    return subprocess.run(
        ["node", "-e", HOST, mount.removesuffix(":/project:ro")],
        cwd=Path(suite.__file__).parent,
        **kwargs,
    )


def results(path):
    with (path / "checks.csv").open() as stream:
        return [
            (r["window"], r["check_id"], r["status"], r["awarded"])
            for r in csv.DictReader(stream)
        ]


def verify_points(grade, isolated):
    # The creation harness only issues a total for complete campaigns.
    # An isolated W08 is a scoped observation with nine unreached windows.
    if not grade["scope_complete"] or grade["terminal_status"] != "complete":
        raise ValueError("Incomplete or invalid evidence")
    if isolated:
        if (
            grade["total"] is not None
            or grade["observed_possible_points"] != 14
            or grade["unreached_windows"]
            != [f"W{i:02}" for i in range(1, 11) if i != 8]
        ):
            raise ValueError("Unexpected W08 scope")
        return grade["observed_points"]
    if not grade["valid"]:
        raise ValueError("Invalid full release")
    return grade["total"]


def check(job):
    root, case, mode, variant = job
    name = f"g1-{case}-{mode}-{variant}"
    docker = root / name
    host = root / (name + "-host")
    config = dict(mode=mode, case=case, variant=variant)
    selected = cases.select(config)
    isolated = mode == "isolated-turn"
    prefix = root / f"g1-campaign-progressive-{variant}" if isolated else None
    target = 14 if isolated else 100

    def submit(index, prompt):
        game = docker / "work/game"
        if selected.seeded_defects:
            repair(game)
        else:
            publish(game, 10 if mode == "one-click" else index, variant, case)
        return {"edition": index}

    print(name, "start", flush=True)
    start = time.monotonic()
    manifest = run.prepare(
        docker, "g1", config, {"harness": "manual"}, prefix=prefix, resolve_image=True
    )
    with desk.lock(docker):
        grade = run.finish(docker, manifest, run.play(docker, manifest, submit))
    middle = time.monotonic()
    print(
        name, "docker", grade["observed_points"], round(middle - start, 2), flush=True
    )
    shutil.copytree(docker, host, symlinks=True)
    # Regenerate evidence so a missing local response cannot inherit a pass.
    for artifact in ("grade.json", "checks.csv", "audit.json"):
        (host / artifact).unlink(missing_ok=True)
    shutil.rmtree(host / "browser-evidence")
    with patch.object(
        suite,
        "subprocess",
        SimpleNamespace(run=native, TimeoutExpired=subprocess.TimeoutExpired),
    ):
        if selected.archive:
            capture = suite.inspect(host / "snapshots/3/game", config, capture=True)
            if not capture.get("capture") or capture["capture"] != suite.legacy(docker):
                raise ValueError(f"{name}: W03 state mismatch")
            if (
                not isolated
                and (docker / "work/input/save_v1.json").read_bytes()
                != (docker / "player-evidence/save_v1.json").read_bytes()
            ):
                raise ValueError(f"{name}: W09 delivery mismatch")
        local = grading.grade(host)
    end = time.monotonic()
    rows = results(docker)
    print(
        name,
        "host",
        local["observed_points"],
        round(end - middle, 2),
        len(rows),
        flush=True,
    )
    if (
        verify_points(grade, isolated) != target
        or verify_points(local, isolated) != target
        or not rows
        or rows != results(host)
        or any(r[2] != "pass" for r in rows)
    ):
        raise ValueError(f"{name}: review the two checks.csv files")
    record = dict(
        case=case,
        mode=mode,
        variant=variant,
        docker=grade["total"],
        observed_points=grade["observed_points"],
        observed_possible_points=grade["observed_possible_points"],
        host=local["total"],
        dimensions=grade["dimensions"],
        checks=len(rows),
        docker_seconds=round(middle - start, 2),
        host_seconds=round(end - middle, 2),
    )
    desk.write(root / (name + ".json"), record)
    return record


def matrix(root):
    for case, mode in [
        ("campaign", "progressive"),
        ("night-pool", "progressive"),
        ("night-pool", "one-click"),
        ("core", "one-click"),
        ("endless", "one-click"),
        ("fix-explicit", "one-click"),
        ("fix-discovery", "one-click"),
    ]:
        for variant in "AB" if case == "campaign" else "A":
            yield root, case, mode, variant


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(args.workers) as pool:
        records = list(pool.map(check, matrix(root)))
        isolated = [(root, "campaign", "isolated-turn", v) for v in "AB"]
        records.extend(pool.map(check, isolated))
        desk.write(root / "summary.json", records)
