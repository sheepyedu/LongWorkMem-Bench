"""Run 16 independent English sessions per task, alternating tasks in eight slots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import UTC, datetime
import fcntl
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from scripts.benchmark_deadline import run_with_wall_timeout

# S1v2 requires native Codex. Keep 80-turn S1 only for archived Qwen
# reports and the original variance_acceptance replay contract.
HISTORICAL_TASKS = ("w1", "w4", "c1", "c2", "s1", "s4", "s5", "c3", "s6", "w2", "w5", "w6", "s7", "c7")
TASKS = tuple(task for task in HISTORICAL_TASKS if task != "s1")
TURNS = dict(zip(HISTORICAL_TASKS, (9, 12, 7, 10, 80, 40, 38, 10, 100, 10, 12, 12, 7, 5)))
COMPACT_WINDOW = 200_000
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


def valid_score(grade):
    """Zero is a score. A partial, boolean, NaN or invalid receipt is not."""
    if not isinstance(grade, dict):
        return False
    points = grade.get("total", grade.get("score"))
    return (grade.get("valid", True) is True and grade.get("complete", True) is True
            and type(points) in (int, float) and 0 <= points <= 100)


def run_task(task, dest):
    if task not in TASKS:
        raise ValueError(f"Unsupported Qwen task: {task}. Run S1 with tasks.codex_bench s1.")
    base = os.environ["LWM_QWEN_BASE"].rstrip("/")
    if base != "http://127.0.0.1:19148/v1":
        raise ValueError("This batch uses the verified four-GPU model endpoint")
    url = base + "/chat/completions"
    key = "local-sglang"
    os.environ.update(DEEPSEEK_BASE_URL=base, DEEPSEEK_API_KEY=key,
                      QWEN_BASE_URL=base, QWEN_API_KEY=key)
    os.environ["LWM_AUTO_COMPACT_WINDOW"] = str(COMPACT_WINDOW)
    if task == "w1":
        from tasks.w1 import pilot, advanced
        pilot.play(dest, "A", "docker", key, model=MODEL, url=url)
        grade = advanced.grade(dest, details=True)
    elif task == "w2":
        from tasks.w2.pilot import run
        run(dest, edition=6, model=MODEL, url=url, key=key)
        manifest = read(dest / "manifest.json")
        if (manifest.get("status"), manifest.get("material_revision"), manifest.get("scoring"),
            len(manifest.get("turns", []))) != ("complete", "w2-en/6", "w2-performance/6.1", 10):
            raise ValueError("Incomplete W2 edition 6 session or unexpected scoring contract")
        grade = read(dest / "grade.json")
    elif task == "w6":
        from tasks.w6.run import live
        live(dest, route="local-qwen")
        manifest = read(dest / "manifest.json")
        grade = read(dest / "grade.json")
        if (manifest["status"], manifest["instance"], manifest["material"], manifest["scoring"],
            grade["version"], [row["turn"] for row in manifest["turns"]]) != (
            "complete", "17217/A", "w6-industrial-en/1.3", "w6-close-score/3",
            "w6-close-score/3", list(range(1, 13))
        ):
            raise ValueError("W6 requires twelve completed English shifts and score/3")
    elif task == "w5":
        from tasks.w5.run import live
        live(dest, group=True, model=MODEL)
        manifest = read(dest / "manifest.json")
        grade = read(dest / "grade.json")
        if (manifest["status"], manifest["instance"], manifest["material"], manifest["scoring"],
            grade["version"], [t["turn"] for t in manifest["turns"]]) != (
            "complete", "17217/A", "w5-group-en/3", "w5-group-score/3.2",
            "w5-group-score/3.2", list(range(1, 13))
        ):
            raise ValueError("W5 requires twelve completed group shifts and a 3.2 replay score")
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
    elif task == "c7":
        from tasks.c7.batch import run
        grade = run(dest, Path(os.environ["LWM_C7_CONTROLS"]), MODEL, url, key)
    elif task == "c3":
        from tasks.c3.wind.run import run
        from tasks.c3.wind.grade import grade as score
        run(dest, model=MODEL)
        grade = score(dest)
    elif task == "s4":
        from tasks.s4.engine import IMAGE
        from tasks.s4.runtime import replay, run_claude_game
        run_claude_game(dest, key, url, IMAGE, model=MODEL)
        grade = replay(dest, IMAGE)
    elif task == "s5":
        from tasks.protocol import PUBLIC_SEED
        from tasks.s5.run import run
        run(dest, PUBLIC_SEED, model=MODEL, upstream=url, key=key)
        grade = read(dest / "grade.json")
        if not grade["complete"]:
            raise ValueError("S5 tournament incomplete")
    elif task == "s7":
        from tasks.s7.district3 import EDITION
        from tasks.s7.formal import run
        assets = Path(os.environ["LWM_S7_ASSETS"])
        run(dest, assets, key, False, district_v3=True, model=MODEL, url=url)
        grade = read(dest / "grade.json")
        if grade.get("edition") != EDITION or grade.get("complete") is not True:
            raise ValueError("S7 requires a closed, replayed sealed inquiry")
    elif task == "s6":
        from tasks.s6.run import run
        run(dest, model=MODEL, upstream=url, key=key)
        grade = read(dest / "grade.json")
        if not grade["complete"]:
            raise ValueError("S6 season incomplete")
    save(dest / "grade.json", grade)
    points = grade.get("total", grade.get("score"))
    if not valid_score(grade):
        raise ValueError("No valid score")
    print(f"{task.upper()} score={points}", flush=True)


def jobs(tasks=TASKS):
    for repeat in range(1, 17):
        for i in range(len(tasks)):
            task = tasks[(i + repeat - 1) % len(tasks)]
            yield task, repeat


def read_job(root, task, repeat):
    dest = root / task / f"{repeat:02}"
    repaired = root / "recovery" / task / dest.name
    if repaired.with_suffix(".json").is_file():
        dest = repaired
    state = read(dest.with_suffix(".json"), {})
    grade = read(dest / "grade.json", {})
    manifest = read(dest / "manifest.json", {})
    status = state.get("status", "queued")
    if task == "s1":
        # The legacy Claude runner nested a single session under each slot.
        # Never count a 48-window Codex grade as an 80-turn Qwen result.
        sessions = list(dest.glob("*/manifest.json"))
        manifest = read(sessions[0], {}) if len(sessions) == 1 else {}
        if status == "scored" and (
            (dest / "manifest.json").exists() or manifest.get("score_version") != 3
            or manifest.get("model") != MODEL or manifest.get("status") != "complete"
            or len(manifest.get("calls", ())) != TURNS["s1"]
            or not isinstance(grade, dict) or "scoring" in grade
        ):
            status = "invalid"
    if status == "scored" and not valid_score(grade):
        status = "invalid"
    score = grade.get("total", grade.get("score")) if status == "scored" else None
    turns = len(manifest.get("turns", manifest.get("calls", [])))
    if task == "s4":
        turns = sum("last_request" in row for row in manifest.get("blocks", []))
    if task == "s5":
        turns = read(dest / "partial.json", {}).get("completed", manifest.get("completed", 0))
    if task == "s6":
        turns = read(dest / "partial.json", {}).get("completedWindows", 0)
    if task == "s7" and status == "running" and (dest / "receipts.sqlite").is_file():
        import sqlite3
        from contextlib import closing
        try:
            uri = (dest / "receipts.sqlite").resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=0.05)) as receipts:
                row = receipts.execute("SELECT state FROM district WHERE id=1").fetchone()
            if row:
                game = json.loads(row[0])
                turns = {"closed": 7, "verdict": 6}.get(game["stage"], game["wave"])
        except sqlite3.OperationalError:
            pass  # The first sample can precede the host's initial transaction.
    if status == "scored":
        turns = TURNS[task]
    return dict(task=task.upper(), repeat=repeat, status=status,
                score=score,
                turns=turns, plannedTurns=TURNS[task],
                compactWindow=state.get("compactWindow"), revision=state.get("revision"),
                start=state.get("start"), end=state.get("end"),
                **({"failureKind": state["failureKind"], "error": state.get("error")}
                   if "failureKind" in state else {}))


def report(root):
    historical = (root / "s1").is_dir() or (root / "recovery/s1").is_dir()
    tasks = HISTORICAL_TASKS if historical else TASKS
    rows = [read_job(root, *job) for job in jobs(tasks)]
    summary = []
    for task in tasks:
        task_rows = [r for r in rows if r["task"].lower() == task]
        scores = [r["score"] for r in task_rows if r["status"] == "scored"]
        mean = statistics.mean(scores) if scores else None
        summary.append(dict(task=task.upper(), n=len(scores), mean=mean,
                            **({"historical": True, "plannedTurns": TURNS[task]} if task == "s1" else {}),
                            low=min(scores) if scores else None, high=max(scores) if scores else None,
                            minus=mean-min(scores) if scores else None,
                            plus=max(scores)-mean if scores else None,
                            variance=statistics.variance(scores) if len(scores)>1 else None,
                            sd=statistics.stdev(scores) if len(scores)>1 else None))
    return dict(batch=root.name, revision=read(root/"batch.json", {}).get("revision"),
                model=MODEL, language="en", concurrency=8, repeats=16,
                updated=stamp(), summary=summary, runs=rows)


def window_failure(dest):
    log = dest.with_suffix(".log")
    if not log.exists():
        return False
    with log.open("rb") as stream:
        stream.seek(max(0, log.stat().st_size - 4096))
        tail = stream.read().decode(errors="replace")
    return ("API Error: 400" in tail and "maximum context length of 262144 tokens" in tail
            and "tokens for the completion" in tail)


def supervise(root, retry_setup=False, recover_window=False, handoff=False, append_c3=False, max_run_seconds=None):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if handoff and not recover_window:
        raise ValueError("Live handoff requires window recovery")
    snapshot = root / ("extended-status.json" if append_c3 else "recovery-status.json" if handoff else "status.json")
    with ExitStack() as opened:
        if append_c3:
            # Publish the added slots immediately. Both predecessor locks must be
            # held before starting a model process, including during handoff.
            owner = opened.enter_context((root / "c3-extension.lock").open("a"))
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for filename in ("recovery.lock", "batch.lock"):
                lease = opened.enter_context((root / filename).open("a"))
                while True:
                    try:
                        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        save(snapshot, report(root))
                        time.sleep(10)

        if recover_window:
            recovery_lock = opened.enter_context((root / "recovery.lock").open("a"))
            fcntl.flock(recovery_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not handoff and not append_c3:
            lock = opened.enter_context((root / "batch.lock").open("a"))
            fcntl.flock(lock, fcntl.LOCK_EX if retry_setup or recover_window else fcntl.LOCK_EX | fcntl.LOCK_NB)
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        batch = root / "batch.json"
        if batch.exists() and read(batch)["revision"] != revision and not (retry_setup or recover_window or append_c3):
            raise ValueError("Existing batch was started with a different revision")
        if not batch.exists():
            save(batch, dict(revision=revision, start=stamp()))
        if retry_setup or recover_window:
            save(batch, {**read(batch), "recovery_revision":revision})
        work = [job for job in jobs() if not append_c3 or job[0] == "c3"]
        if handoff:
            # Only the six-task predecessor may still own workers. All other old
            # slots must already be terminal or explicitly deferred by its owner.
            active = []
            for task, repeat in work:
                if task in ("s5", "c3", "s6", "w2", "w5", "w6", "s7", "c7"):
                    continue
                state = read(root / task / f"{repeat:02}.json", {})
                status = state.get("status")
                if status == "running":
                    active.append((task, repeat))
                elif status not in ("scored", "failed", "interrupted") and not (
                    status == "queued" and state.get("handoff") is True
                ):
                    raise ValueError(f"Predecessor has not deferred {task}/{repeat:02}")
            work = active + [job for job in work if job not in active]
        def run(job):
            task, repeat = job
            if task == "c7":
                from tasks.c7.native_cpu import ready
                if not ready(os.environ.get("LWM_C7_CONTROLS")):
                    return  # Leave all uncalibrated slots queued.
            folder = root / task
            folder.mkdir(exist_ok=True)
            dest = folder / f"{repeat:02}"
            state_path = dest.with_suffix(".json")
            previous = read(state_path, {})
            if handoff:
                while previous.get("status") == "running":
                    time.sleep(1)
                    previous = read(state_path, {})
            if recover_window:
                status = previous.get("status")
                if status == "failed" and not window_failure(dest):
                    return
                if status not in (None, "failed", "queued"):
                    return
                folder = root / "recovery" / task
                folder.mkdir(parents=True, exist_ok=True)
                dest = folder / dest.name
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
            metadata = dict(start=started, revision=revision, compactWindow=COMPACT_WINDOW)
            save(state_path, dict(status="running", **metadata))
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
                         end=stamp(), exit=code, **metadata)
            if reason:
                state.update(failureKind="timeout", error=f"BENCHMARK_TIMEOUT {reason}",
                             maximumSeconds=max_run_seconds)
            save(state_path, state)

        with ThreadPoolExecutor(max_workers=8) as pool:
            pending = [pool.submit(run, job) for job in work]
            while not all(future.done() for future in pending):
                save(snapshot, report(root))
                time.sleep(5)
            for future in pending:
                future.result()
        save(snapshot, report(root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "status", "one"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--task", choices=TASKS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--retry-setup-failures", action="store_true")
    mode.add_argument("--recover-window", action="store_true",
                      help="Wait for the current supervisor, retain completed slots and retry window failures in fresh directories")
    mode.add_argument("--append-c3", action="store_true", help="Append sixteen C3 slots after the existing batch releases its workers")
    parser.add_argument("--handoff", action="store_true", help="Reserve worker slots for active jobs from a drained six-task predecessor")
    parser.add_argument("--max-run-seconds", type=int, help="Optional wall-clock limit per execution")
    args = parser.parse_args()
    if args.max_run_seconds is not None and (args.command != "run" or args.max_run_seconds <= 0):
        parser.error("--max-run-seconds requires the run command and a positive integer")
    if args.command == "run":
        supervise(args.path.resolve(), args.retry_setup_failures, args.recover_window, args.handoff, args.append_c3, max_run_seconds=args.max_run_seconds)
    elif args.command == "one":
        from scripts.queue_extension import before_session
        before_session(args.task, args.path.resolve())
        run_task(args.task, args.path.resolve())
    else:
        print(json.dumps(report(args.path.resolve()), ensure_ascii=False))
