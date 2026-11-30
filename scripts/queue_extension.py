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

TASK = "w2"


def claim(work, owner):
    directory = work / TASK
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
    dest = claim(work, owner)
    if dest is None:
        return
    state = dest.with_suffix(".json")
    meta = batch.read(state)
    try:
        env = {
            **os.environ,
            "PYTHONPATH": spec["source"],
            "LWM_REQUEST_SLOTS_DIR": spec["gate"],
        }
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
                    TASK,
                ],
                cwd=spec["source"],
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        meta["exit"] = result.returncode
        grade = batch.read(dest / "grade.json", {})
        points = grade.get("total")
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


def before_session(task, destination):
    if task == TASK:
        return
    work = destination.parent.parent
    spec = batch.read(work / "extension-w2.json")
    if not spec:
        return
    for slot in range(2):
        with (work / TASK / f"interleave-{slot}.lock").open("a") as lease:
            try:
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                continue
            execute(work, spec, f"{task.upper()}/{int(destination.name)}")
            return


def supervise(root, gate):
    work = root / "rerun-1130"
    folder = work / TASK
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
        spec = {"source": str(source), "gate": str(gate), "revision": revision}
        for repeat in range(1, 17):
            path = folder / f"{repeat:02}.json"
            if not path.exists():
                batch.save(path, {"status": "queued"})
        batch.save(work / "extension-w2.json", spec)
        tail = []
        while True:
            prior = batch.read(root / "extended-status.json")
            if not prior or len(prior["runs"]) != 144:
                raise RuntimeError("Expected the nine-task predecessor")
            result = batch.report(work)
            rows = result["runs"]
            borrowed = {}
            for row in rows:
                if row["task"] == TASK.upper() and row["status"] == "running":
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
            batch.save(root / "w2-status.json", result)
            queued = sum(
                r["status"] == "queued" and r["task"] == TASK.upper() for r in rows
            )
            # Once the predecessor has dispatched its last pending slot, its
            # active count can only fall. Fill the spare seats through the same gate.
            if not any(r["status"] == "queued" for r in prior["runs"]):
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
    args = ap.parse_args()
    supervise(args.root.resolve(), args.gate.resolve())
