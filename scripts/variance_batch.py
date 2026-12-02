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

TASKS = ("w1", "w4", "c1", "c2", "s1", "s4")
TURNS = dict(zip(TASKS, (9, 12, 7, 10, 80, 40)))
CREATION_TASKS = ("g1", "d1", "d2")
CREATION_TURNS = dict(zip(CREATION_TASKS, (10, 8, 10)))
SUITES = {"legacy": TASKS, "game-3d": CREATION_TASKS}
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
    if task in CREATION_TASKS:
        from tasks.creation.run import run_live

        profile = os.environ.get("LWM_CREATION_PROVIDERS")
        grade = run_live(
            dest, task, dict(
                mode="progressive", variant="A",
                case="campaign" if task == "g1" else None,
                image=os.environ.get(f"LWM_{task.upper()}_IMAGE"),
                game_grader_image=os.environ.get("LWM_G1_GRADER_IMAGE") if task == "g1" else None,
            ),
            harness=os.environ.get("LWM_CREATION_HARNESS", "dsh"),
            model=os.environ["LWM_CREATION_MODEL"],
            effort=os.environ.get("LWM_CREATION_EFFORT", "low"),
            provider=os.environ.get("LWM_CREATION_PROVIDER", "deepseek-official"),
            providers=Path(profile).resolve() if profile else None,
        )
        if not grade["valid"]:
            raise ValueError(f"No valid score: {grade['terminal_status']}")
        print(f"{task.upper()} score={grade['total']}", flush=True)
        return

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


def jobs(tasks=TASKS):
    for repeat in range(1, 17):
        for i in range(len(tasks)):
            task = tasks[(i + repeat - 1) % len(tasks)]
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
    planned = TURNS.get(task)
    if task in CREATION_TASKS:
        turns = len(manifest.get("blocks", []))
        planned = CREATION_TURNS[task]
        terminal = read(dest / "status.json", {}).get("status")
        if status == "failed" and terminal in (
            "budget_stopped", "early_exit", "interrupted", "invalid_evidence"
        ):
            status = terminal
        if status == "scored" and (grade.get("valid") is not True or turns != planned
                                   or type(score) not in (int, float) or not math.isfinite(score)):
            status = "invalid_evidence"
    if status == "scored":
        turns = planned
    return dict(task=task.upper(), repeat=repeat, status=status,
                score=score if status == "scored" else None,
                turns=turns, plannedTurns=planned,
                start=state.get("start"), end=state.get("end"))


def report(root, suite="legacy"):
    tasks = SUITES[suite]
    batch = read(root / "batch.json", {})
    rows = [read_job(root, *job) for job in jobs(tasks)]
    summary = []
    for task in tasks:
        task_rows = [r for r in rows if r["task"].lower() == task]
        scores = [r["score"] for r in task_rows if r["status"] == "scored"]
        mean = statistics.mean(scores) if scores else None
        summary.append(dict(task=task.upper(), n=len(scores), mean=mean,
                            low=min(scores) if scores else None, high=max(scores) if scores else None,
                            minus=mean-min(scores) if scores else None,
                            plus=max(scores)-mean if scores else None,
                            variance=statistics.variance(scores) if len(scores)>1 else None,
                            sd=statistics.stdev(scores) if len(scores)>1 else None))
    result = dict(batch=root.name, revision=batch.get("revision"),
                  model=MODEL if suite == "legacy" else batch.get("model"),
                  language="en", concurrency=8, repeats=16,
                  updated=stamp(), summary=summary, runs=rows)
    if suite != "legacy":
        result.update(suite=suite, harness=batch.get("harness"))
    return result


def creation_settings():
    from tasks.creation import desk

    images = {}
    for task in CREATION_TASKS:
        variable = f"LWM_{task.upper()}_IMAGE"
        adapter = desk.suite(task)
        images[variable] = desk.image_id(os.environ.get(variable) or adapter.IMAGE)
    variable = "LWM_G1_GRADER_IMAGE"
    images[variable] = desk.image_id(os.environ.get(variable) or desk.suite("g1").GRADER_IMAGE)
    return dict(
        suite="game-3d", model=os.environ["LWM_CREATION_MODEL"], images=images,
        harness=os.environ.get("LWM_CREATION_HARNESS", "dsh"),
        provider=os.environ.get("LWM_CREATION_PROVIDER", "deepseek-official"),
        effort=os.environ.get("LWM_CREATION_EFFORT", "low"),
    )


def supervise(root, retry_setup=False, suite="legacy"):
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / "batch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if retry_setup else fcntl.LOCK_EX | fcntl.LOCK_NB)
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        batch = root / "batch.json"
        previous_batch = read(batch, {})
        if previous_batch.get("suite", "legacy") != suite and batch.exists():
            raise ValueError("Existing batch belongs to a different suite")
        if batch.exists() and previous_batch["revision"] != revision and not retry_setup:
            raise ValueError("Existing batch was started with a different revision")
        settings = {}
        if suite == "game-3d":
            settings = creation_settings()
            if previous_batch and any(previous_batch.get(k) != v for k, v in settings.items()):
                raise ValueError("Existing creation batch uses different model, harness or image settings")
        if not batch.exists():
            save(batch, dict(revision=revision, start=stamp(), **settings))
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
                native_activity = any(path.is_file() and path.stat().st_size for path in (
                    dest / "dsh/requests.jsonl", dest / "trace/mcp.jsonl",
                )) if suite != "legacy" else False
                if previous.get("status") != "failed" or next(dest.rglob("api-*.json"), None) or native_activity:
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
            argv = [sys.executable, "-u", "-m", "scripts.variance_batch",
                    "one", str(dest), "--task", task]
            env = None
            if suite != "legacy":
                argv.extend(("--suite", suite))
                env = dict(os.environ) | settings["images"]
            with dest.with_suffix(".log").open("x") as log:
                run_result = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, env=env)
            save(state_path, dict(status="scored" if run_result.returncode == 0 else "failed",
                                  start=started, end=stamp(), exit=run_result.returncode))

        with ThreadPoolExecutor(max_workers=8) as pool:
            pending = [pool.submit(run, job) for job in jobs(SUITES[suite])]
            while not all(future.done() for future in pending):
                save(root / "status.json", report(root, suite))
                time.sleep(5)
            for future in pending:
                future.result()
        save(root / "status.json", report(root, suite))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "status", "one"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--suite", choices=SUITES, default="legacy")
    parser.add_argument("--task", choices=(*TASKS, *CREATION_TASKS))
    parser.add_argument("--retry-setup-failures", action="store_true")
    args = parser.parse_args()
    if args.command == "run":
        supervise(args.path.resolve(), args.retry_setup_failures, args.suite)
    elif args.command == "one":
        if args.task not in SUITES[args.suite]:
            parser.error("Select a task from the requested suite")
        run_task(args.task, args.path.resolve())
    else:
        print(json.dumps(report(args.path.resolve(), args.suite), ensure_ascii=False))
