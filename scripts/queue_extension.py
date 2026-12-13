"""Share live session slots with a newly appended task, without interrupting a model turn."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from scripts import variance_batch as batch
from tasks.c7.native_cpu import ready as c7_ready

TASK = "w2"
PREDECESSORS = {"w2": ("extended-status.json", 144), "w5": ("w2-status.json", 160), "w6": ("w5-status.json", 176), "s7": ("w6-status.json", 192), "c7": ("s7-status.json", 208)}


def claim(work, owner, task=TASK):
    directory = work / task
    with (directory / "claims.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for repeat in range(1, 17):
            dest = directory / f"{repeat:02}"
            path = dest.with_suffix(".json")
            if batch.read(path, {}).get("status") != "queued":
                continue
            batch.save(
                path,
                {
                    "status": "running",
                    "start": batch.stamp(),
                    "compactWindow": batch.COMPACT_WINDOW,
                    "sessionOwner": owner,
                },
            )
            return dest


def execute(work, spec, owner):
    task = spec.get("task", TASK)
    if task == "c7" and not c7_ready(spec.get("controls")):
        return False
    dest = claim(work, owner, task)
    if dest is None:
        return False
    state = dest.with_suffix(".json")
    meta = batch.read(state)
    try:
        env = {
            **os.environ,
            "PYTHONPATH": spec["source"],
            "LWM_REQUEST_SLOTS_DIR": spec["gate"],
        }
        if task == "c7":
            env["LWM_C7_CONTROLS"] = spec["controls"]
            if env.get("LWM_DOCKER_CLI"):
                env["PATH"] = str(Path(spec["source"])/"scripts"/"pai-bin") + os.pathsep + env["PATH"]
        if task == "s7":
            env["LWM_S7_ASSETS"] = spec["assets"]
        meta["revision"] = spec["revision"]
        with dest.with_suffix(".log").open("x") as log:
            result = subprocess.run(
                [
                    sys.executable,
                    "-u",
                    "-m",
                    "scripts.variance_batch",
                    "one",
                    str(dest),
                    "--task",
                    task,
                ],
                cwd=spec["source"],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        meta["exit"] = result.returncode
        grade = batch.read(dest / "grade.json", {})
        points = grade.get("total", grade.get("score"))
        ok = (
            result.returncode == 0
            and type(points) in (int, float)
            and 0 <= points <= 100
        )
    except Exception as exc:
        ok = False
        meta["error"] = str(exc)
    batch.save(
        state, {**meta, "status": "scored" if ok else "failed", "end": batch.stamp()}
    )

    return True


def before_session(task, destination):
    work = destination.parent.parent
    eligible = PREDECESSORS
    if task in PREDECESSORS:
        # Only a predecessor's independently assigned tail seat can host W6.
        # A borrowed seat must never recursively borrow another task.
        eligible = [name for name in ("w6","s7","c7") if name != task
                    and list(PREDECESSORS).index(name) > list(PREDECESSORS).index(task)
                    and (work / f"extension-{name}.json").is_file()]
        if not eligible:
            return
        owner = batch.read(destination.with_suffix(".json"), {}).get("sessionOwner")
        if owner != "tail":
            return
    choices = []
    for name in eligible:
        spec = batch.read(work / f"extension-{name}.json")
        if spec:
            queued = sum(
                batch.read((work / name) / f"{r:02}.json", {}).get("status") == "queued"
                for r in range(1, 17)
            )
            if queued:
                choices.append((queued, name, spec))
    for _, name, spec in sorted(choices, reverse=True):
        for slot in range(2):
            with (work / name / f"interleave-{slot}.lock").open("a") as lease:
                try:
                    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                if execute(work, spec, f"{task.upper()}/{int(destination.name)}"):
                    return
                break


def supervise(root, gate, task=TASK):
    work = root / "rerun-1130"
    folder = work / task
    folder.mkdir(exist_ok=True)
    source = Path(__file__).resolve().parents[1]
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=source, text=True
    ).strip()
    with (
        (folder / "extension.lock").open("a") as owner,
        ThreadPoolExecutor(max_workers=16) as pool,
    ):
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not (gate / "admission.lock").is_file():
            raise RuntimeError("The batch request gate is missing")
        spec = {
            "task": task,
            "source": str(source),
            "gate": str(gate),
            "revision": revision,
        }
        if task == "c7":
            spec["controls"] = str(Path(os.environ["LWM_C7_CONTROLS"]).resolve())
        if task == "s7":
            assets = Path(os.environ["LWM_S7_ASSETS"]).resolve(strict=True)
            if not (assets / "game.db").is_file():
                raise ValueError("Missing S7 host corpus")
            spec["assets"] = str(assets)
        for repeat in range(1, 17):
            path = folder / f"{repeat:02}.json"
            if not path.exists():
                batch.save(path, {"status": "queued"})
        batch.save(work / f"extension-{task}.json", spec)
        tail = []
        while True:
            prior_path, size = PREDECESSORS[task]
            prior = batch.read(root / prior_path)
            if not prior or len(prior["runs"]) != size:
                raise RuntimeError(f"Expected {size} slots in {prior_path}")
            result = batch.report(work)
            result["runs"] = [
                *prior["runs"],
                *(r for r in result["runs"] if r["task"] == task.upper()),
            ]
            result["summary"] = [
                *prior["summary"],
                *(r for r in result["summary"] if r["task"] == task.upper()),
            ]
            rows = result["runs"]
            borrowed = {}
            for row in rows:
                if row["task"] == task.upper() and row["status"] == "running":
                    state = batch.read(folder / f"{row['repeat']:02}.json", {})
                    who = state.get("sessionOwner")
                    if who and who != "tail":
                        borrowed[who] = True
            for row in rows:
                if (
                    row["status"] == "running"
                    and f"{row['task']}/{row['repeat']}" in borrowed
                ):
                    row.update(status="queued", start=None, turns=0)
            result.update(
                batch=prior["batch"],
                revision=prior["revision"],
                sessionConcurrency=16,
                requestConcurrency=8,
                legacyReserved=prior.get("legacyReserved", 0),
            )
            batch.save(root / f"{task}-status.json", result)
            queued = sum(
                r["status"] == "queued" and r["task"] == task.upper() for r in rows
            )
            # Once the predecessor has dispatched its last pending slot, its
            # active count can only fall. Fill the spare seats through the same gate.
            enabled = task != "c7" or c7_ready(spec.get("controls"))
            if enabled and not any(r["status"] == "queued" for r in prior["runs"]):
                for f in tail:
                    if f.done():
                        f.result()
                tail = [f for f in tail if not f.done()]
                available = (
                    16
                    - sum(r["status"] == "running" for r in prior["runs"])
                    - len(tail)
                )
                for _ in range(min(queued, max(0, available))):
                    tail.append(pool.submit(execute, work, spec, "tail"))
            if not any(r["status"] in ("running", "queued") for r in rows):
                break
            time.sleep(5)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("--gate", type=Path, required=True)
    ap.add_argument("--task", choices=PREDECESSORS, default=TASK)
    args = ap.parse_args()
    supervise(args.root.resolve(), args.gate.resolve(), args.task)
