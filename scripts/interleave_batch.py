"""Take over one local Qwen batch, leaving each in-flight model session running."""

import argparse
from collections import Counter
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import time
from urllib.request import urlopen

from scripts import variance_batch as b
from scripts.request_slots import LIMIT, process_identity

SESSION_TARGET = 16


def children(pid):
    result = {}
    for path in Path(f"/proc/{pid}/task").glob("*/children"):
        for item in path.read_text().split():
            child = int(item)
            args = (
                Path(f"/proc/{child}/cmdline")
                .read_bytes()
                .decode()
                .strip("\0")
                .split("\0")
            )
            if "scripts.variance_batch" in args and "one" in args:
                dest = Path(args[args.index("one") + 1])
                result[(dest.parent.name, int(dest.name))] = (
                    child,
                    process_identity(child)[1],
                )
    return result


def valid(dest):
    grade = b.read(dest / "grade.json", {})
    value = grade.get("total", grade.get("score"))
    return (
        grade.get("valid", True) and type(value) in (int, float) and 0 <= value <= 100
    )


def statefile(root, job):
    task, idx = job
    return root / task / f"{idx:02}.json"


def health():
    try:
        with urlopen(os.environ["LWM_QWEN_BASE"] + "/models", timeout=4) as resp:
            if not any(row["id"] == b.MODEL for row in json.load(resp)["data"]):
                return False
        return (
            subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                capture_output=True,
                timeout=10,
            ).returncode
            == 0
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def legacy_finished_inference(root, job):
    # C3 can spend minutes replaying all ten frozen shifts after its final model reply.
    if job[0] != "c3":
        return False
    manifest = b.read(statefile(root, job).with_suffix("") / "manifest.json", {})
    return manifest.get("status") == "complete" and len(manifest.get("turns", [])) == 10


def finish(path, rc):
    state = b.read(path, {})
    b.save(
        path,
        {
            **state,
            "status": "scored" if rc == 0 and valid(path.with_suffix("")) else "failed",
            "end": b.stamp(),
            "exit": rc,
        },
    )


def run(args):
    batch = args.batch.resolve()
    batch.mkdir(parents=True, exist_ok=True)
    root = batch / "rerun-1130" if args.predecessor else batch
    gate = args.gate.resolve()
    bindir = args.bindir.resolve()
    src = Path(__file__).resolve().parents[1]
    native = shutil.which("claude")
    pid = args.predecessor
    if not health() or not native:
        raise RuntimeError("Missing model, Docker or Claude Code")
    if pid and b"scripts.retry_failed_batch" not in Path(
        f"/proc/{pid}/cmdline"
    ).read_bytes().split(b"\0"):
        raise RuntimeError("Predecessor identity mismatch")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with ExitStack() as stack:
        owner = stack.enter_context((batch / "request-pool.lock").open("a"))
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not pid:
            for name in ("c3-extension.lock", "recovery.lock", "batch.lock"):
                file = stack.enter_context((batch / name).open("a"))
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if any(
                b.read(statefile(root, j), {}).get("status") == "running"
                for j in b.jobs(b.HISTORICAL_TASKS)
            ):
                raise RuntimeError("Existing sessions need an explicit handoff")
        gate.mkdir(mode=0o700, exist_ok=False)
        wrapper = bindir / "claude"
        if pid and wrapper.exists():
            raise RuntimeError("Unexpected existing batch CLI wrapper")
        old = {}
        reserved = {}
        try:
            if pid:
                os.kill(pid, signal.SIGSTOP)
                for _ in range(100):
                    if process_identity(pid)[0] == "T":
                        break
                    time.sleep(0.03)
                else:
                    raise RuntimeError("Could not park predecessor")
                old = children(pid)
                current = {
                    j
                    for j in b.jobs(b.HISTORICAL_TASKS)
                    if b.read(statefile(root, j), {}).get("status") == "running"
                }
                if set(old) != current or len(old) > LIMIT:
                    raise RuntimeError("Handoff not at a consistent snapshot")
                reserved = {}
                for i, (job, (child, birth)) in enumerate(old.items()):
                    lock = stack.enter_context((gate / f"slot-{i}").open("a"))
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    reserved[job] = lock
                b.save(
                    gate / "reserved.json",
                    [[child, birth] for child, birth in old.values()],
                )
                b.save(
                    gate / "legacy.json",
                    {str(child): birth for child, birth in old.values()},
                )
                temp = gate / "launcher"
                cmd = [
                    sys.executable,
                    "-m",
                    "scripts.legacy_claude_handoff",
                    native,
                    str(gate),
                ]
                temp.write_text(
                    "#!/bin/sh\nexport PYTHONPATH="
                    + shlex.quote(str(src))
                    + "\nexec "
                    + shlex.join(cmd)
                    + ' "$@"\n'
                )
                staged = wrapper.with_suffix(".pool-new")
                shutil.copyfile(temp, staged)
                staged.chmod(0o700)
                os.link(staged, wrapper)
                staged.unlink()
        except BaseException:
            if pid:
                os.kill(pid, signal.SIGCONT)
            raise
        if not (batch / "batch.json").exists():
            b.save(batch / "batch.json", {"revision": revision, "start": b.stamp()})
        os.environ["LWM_REQUEST_SLOTS_DIR"] = str(gate)
        active = {}
        jobs = list(b.jobs())
        for j in jobs:
            path = statefile(root, j)
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                b.save(path, {"status": "queued"})
        # Round robin across tasks; break ties with the first unstarted repeat.
        # The C7 extension has its own admission checks in queue_extension.
        order = ["s7", "w6", "w5", "w2", "s6", "w4", "c1", "w1", "c3", "s4", "c2", "s5"]
        pending = [j for j in jobs if j[0] in order and b.read(statefile(root, j))["status"] == "queued"]
        publication = batch / "extended-status.json"
        previous_locks = not pid
        while True:
            for job, (child, birth) in list(old.items()):
                stat = process_identity(child)
                done = stat is None or stat[1] != birth or stat[0] == "Z"
                if (
                    job in reserved
                    and not done
                    and legacy_finished_inference(root, job)
                ):
                    (gate / f"migrated-{child}-{birth}").touch()
                if job in reserved and (
                    done or (gate / f"migrated-{child}-{birth}").exists()
                ):
                    fcntl.flock(reserved.pop(job), fcntl.LOCK_UN)
                if done:
                    rc = (
                        os.waitstatus_to_exitcode(stat[2])
                        if stat and stat[1] == birth and stat[0] == "Z"
                        else (0 if valid(statefile(root, job).with_suffix("")) else 1)
                    )
                    finish(statefile(root, job), rc)
                    del old[job]
            if not old and not previous_locks:
                # All eight original child processes have exited. Retire just the parked dispatcher.
                if pid:
                    os.kill(pid, signal.SIGKILL)
                    if (
                        wrapper.exists()
                        and wrapper.read_bytes() == (gate / "launcher").read_bytes()
                    ):
                        wrapper.unlink()
                for name in ("c3-extension.lock", "recovery.lock", "batch.lock"):
                    file = stack.enter_context((batch / name).open("a"))
                    fcntl.flock(file, fcntl.LOCK_EX)
                previous_locks = True
            for job, proc in list(active.items()):
                rc = proc.poll()
                if rc is not None:
                    finish(statefile(root, job), rc)
                    del active[job]
            if pending and len(active) + len(old) < SESSION_TARGET and health():
                while pending and len(active) + len(old) < SESSION_TARGET:
                    occupancy = Counter(x[0] for x in (*active, *old))
                    job = min(
                        pending,
                        key=lambda j: (occupancy[j[0]], j[1], order.index(j[0])),
                    )
                    path = statefile(root, job)
                    dest = path.with_suffix("")
                    if dest.exists() or dest.with_suffix(".log").exists():
                        raise RuntimeError(f"Refusing to overwrite {dest}")
                    with dest.with_suffix(".log").open("x") as out:
                        proc = subprocess.Popen(
                            [
                                sys.executable,
                                "-um",
                                "scripts.variance_batch",
                                "one",
                                str(dest),
                                "--task",
                                job[0],
                            ],
                            stdout=out,
                            stderr=subprocess.STDOUT,
                        )
                    b.save(
                        path,
                        {
                            "status": "running",
                            "start": b.stamp(),
                            "revision": revision,
                            "compactWindow": b.COMPACT_WINDOW,
                            "pid": proc.pid,
                        },
                    )
                    active[job] = proc
                    pending.remove(job)
            snap = b.report(root)
            snap.update(
                batch=batch.name,
                revision=b.read(batch / "batch.json")["revision"],
                sessionConcurrency=SESSION_TARGET,
                requestConcurrency=LIMIT,
                legacyReserved=len(reserved),
            )
            b.save(publication, snap)
            if not (pending or active or old):
                break
            time.sleep(3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--gate", required=True, type=Path)
    parser.add_argument("--bindir", required=True, type=Path)
    parser.add_argument(
        "--predecessor",
        type=int,
        help="PID of the active retry dispatcher, only for live handoff",
    )
    run(parser.parse_args())
