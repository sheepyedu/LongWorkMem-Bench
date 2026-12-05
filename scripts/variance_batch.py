"""Run 16 independent English sessions per task, alternating tasks in eight slots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import fcntl
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from scripts.benchmark_deadline import run_with_wall_timeout

TASKS = ("w1", "w4", "c1", "c2", "s1", "s4")
TURNS = dict(zip(TASKS, (9, 12, 7, 10, 80, 40)))
MODEL = "qwen38-flash-next-fp8"


def stamp():
    return datetime.now(UTC).isoformat(timespec="seconds")


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    temp.replace(path)


def read(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def run_task(task, dest):
    base = os.environ["LWM_QWEN_BASE"].rstrip("/")
    if base != "http://127.0.0.1:19148/v1":
        raise ValueError("This batch uses the verified four-GPU model endpoint")
    url = base + "/chat/completions"
    key = "local-sglang"
    os.environ.update(DEEPSEEK_BASE_URL=base, DEEPSEEK_API_KEY=key,
                      QWEN_BASE_URL=base, QWEN_API_KEY=key)
    if task == "w1":
        from tasks.w1 import pilot, advanced
        pilot.play(dest, "A", "docker", key, model=MODEL, url=url)
        grade = advanced.grade(dest, details=True)
    elif task == "w4":
        from tasks.w4.pilot import run
        run(dest, model=MODEL)
        grade = read(dest / "grade.json")
    elif task == "c1":
        from tasks.c1.pilot import run_session
        from tasks.c1.settlement_grade import grade as score
        run_session(dest, "A", "docker", key, model=MODEL, url=url)
        grade = score(dest)
    elif task == "c2":
        from tasks.c2.grade import grade as score
        from tasks.c2 import runner
        from tasks.c2.transport import run
        run(dest, runner, model=MODEL)
        grade = score(dest)
    elif task == "s1":
        from tasks.s1.circuit import run_one
        run_one(dest, MODEL, 17217, "A", 10, 2, qualifiers=2)
        grade = read(next(dest.glob("*/grade.json")))
    elif task == "s4":
        from tasks.s4.engine import IMAGE
        from tasks.s4.runtime import replay, run_claude_game
        run_claude_game(dest, key, url, IMAGE, model=MODEL)
        grade = replay(dest, IMAGE)
    save(dest / "grade.json", grade)
    points = grade.get("total", grade.get("score"))
    if grade.get("valid", True) is False or not isinstance(points, (int, float)) or not math.isfinite(points):
        raise ValueError("No valid score")
    print(f"{task.upper()} score={points}", flush=True)


def jobs():
    for repeat in range(1, 17):
        for i in range(6):
            task = TASKS[(i + repeat - 1) % 6]
            yield task, repeat


def read_job(root, task, repeat):
    dest = root / task / f"{repeat:02}"
    state = read(dest.with_suffix(".json"), {})
    grade = read(dest / "grade.json", {})
    manifest = read(dest / "manifest.json", {})
    if task == "s1" and not manifest:
        path = next(dest.glob("*/manifest.json"), None)
        if path:
            manifest = read(path, {})
    score = grade.get("total", grade.get("score"))
    status = state.get("status", "queued")
    turns = len(manifest.get("turns", manifest.get("calls", [])))
    if task == "s4":
        turns = sum("last_request" in row for row in manifest.get("blocks", []))
    if status == "scored":
        turns = TURNS[task]
    return dict(task=task.upper(), repeat=repeat, status=status,
                score=score if status == "scored" else None,
                turns=turns, plannedTurns=TURNS[task],
                start=state.get("start"), end=state.get("end"),
                **({"failureKind": state["failureKind"], "error": state["error"]}
                   if "failureKind" in state else {}))


def report(root):
    rows = [read_job(root, *job) for job in jobs()]
    summary = []
    for task in TASKS:
        task_rows = [r for r in rows if r["task"].lower() == task]
        scores = [r["score"] for r in task_rows if r["status"] == "scored"]
        mean = statistics.mean(scores) if scores else None
        summary.append(dict(task=task.upper(), n=len(scores), mean=mean,
                            low=min(scores) if scores else None, high=max(scores) if scores else None,
                            minus=mean-min(scores) if scores else None,
                            plus=max(scores)-mean if scores else None,
                            variance=statistics.variance(scores) if len(scores)>1 else None,
                            sd=statistics.stdev(scores) if len(scores)>1 else None))
    return dict(batch=root.name, revision=read(root/"batch.json", {}).get("revision"),
                model=MODEL, language="en", concurrency=8, repeats=16,
                updated=stamp(), summary=summary, runs=rows)


def supervise(root, retry_setup=False, max_run_seconds=None):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / "batch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if retry_setup else fcntl.LOCK_EX | fcntl.LOCK_NB)
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        batch = root / "batch.json"
        if batch.exists() and read(batch)["revision"] != revision and not retry_setup:
            raise ValueError("Existing batch was started with a different revision")
        if not batch.exists():
            save(batch, dict(revision=revision, start=stamp()))
        if retry_setup:
            save(batch, {**read(batch), "recovery_revision":revision})
        def run(job):
            task, repeat = job
            folder = root / task
            folder.mkdir(exist_ok=True)
            dest = folder / f"{repeat:02}"
            state_path = dest.with_suffix(".json")
            previous = read(state_path, {})
            if retry_setup:
                if (previous.get("status") != "failed" or previous.get("failureKind") == "timeout"
                        or next(dest.rglob("api-*.json"), None)):
                    return
                archive = root / "setup-failures" / task / f"{repeat:02}" / str(time.time_ns())
                archive.mkdir(parents=True)
                for item in (dest, state_path, dest.with_suffix(".log")):
                    if item.exists():
                        item.rename(archive / item.name)
                previous = {}
            if previous:
                if previous.get("status") == "running":
                    save(state_path, {**previous, "status":"interrupted", "end":stamp()})
                return
            started = stamp()
            save(state_path, dict(status="running", start=started))
            with dest.with_suffix(".log").open("x") as log:
                command = [sys.executable, "-u", "-m", "scripts.variance_batch",
                           "one", str(dest), "--task", task]
                if max_run_seconds is None:
                    code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
                    reason = None
                else:
                    code, reason = run_with_wall_timeout(command, maximum_seconds=max_run_seconds,
                                                         stdout=log, stderr=subprocess.STDOUT)
            state = dict(status="scored" if code == 0 and reason is None else "failed",
                         start=started, end=stamp(), exit=code)
            if reason:
                state.update(failureKind="timeout", error=f"BENCHMARK_TIMEOUT {reason}",
                             maximumSeconds=max_run_seconds)
            save(state_path, state)

        with ThreadPoolExecutor(max_workers=8) as pool:
            pending = [pool.submit(run, job) for job in jobs()]
            while not all(future.done() for future in pending):
                save(root / "status.json", report(root))
                time.sleep(5)
            for future in pending:
                future.result()
        save(root / "status.json", report(root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "status", "one"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--task", choices=TASKS)
    parser.add_argument("--retry-setup-failures", action="store_true")
    parser.add_argument("--max-run-seconds", type=int, help="Optional wall-clock limit per execution")
    args = parser.parse_args()
    if args.max_run_seconds is not None and (args.command != "run" or args.max_run_seconds <= 0):
        parser.error("--max-run-seconds requires the run command and a positive integer")
    if args.command == "run":
        supervise(args.path.resolve(), args.retry_setup_failures, args.max_run_seconds)
    elif args.command == "one":
        run_task(args.task, args.path.resolve())
    else:
        print(json.dumps(report(args.path.resolve()), ensure_ascii=False))
