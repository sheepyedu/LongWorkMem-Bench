"""Check the original seven-task Qwen batch, optionally replaying a working copy."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil
import statistics
import tempfile

from scripts import variance_batch as batch

BATCH = "en-qwen-20261129"
TASKS = ("w1", "w4", "c1", "c2", "s1", "s4", "s5")
SLOTS = tuple(f"{task}/{i:02}" for task in TASKS for i in range(1, 17))
DOCS = Path(__file__).resolve().parents[1] / "docs/results/qwen-flash-variance-20261129"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def incident(docs=DOCS):
    report = batch.read(docs / "window-failures.json")
    check(report["batch"] == BATCH, "wrong incident")
    failures = {}
    for row in report["failures"]:
        slot = row["slot"]
        excess = row["input"] + row["reserved_output"] - row["window"]
        check(slot in SLOTS and slot not in failures and excess > 0
              and row["window"] == 262144 and row["reserved_output"] == 32000
              and row["reason"] == "context_window_http_400"
              and re.fullmatch("[0-9a-f]{64}", row["log_sha256"]), f"invalid incident {slot}")
        failures[slot] = dict(overBy=excess, logSha256=row["log_sha256"])
    check(Counter(k.split("/")[0] for k in failures) == dict(w1=9, w4=8, c1=9, c2=8, s4=2)
          and len({r["logSha256"] for r in failures.values()}) == 36, "incident count mismatch")
    live = batch.read(docs / "s5-live-compaction.json")
    summary, continuation = live["requests"][-2:]
    check(live["slot"] == "recovery/s5/01" and live["model"] == batch.MODEL
          and live["window"] == batch.COMPACT_WINDOW and live["seed"] == 17217
          and live["native_event"]["trigger"] == "auto" and live["summary_text_matched"] is True
          and live["native_event"]["turn"] == summary["turn"] == continuation["turn"] == 22
          and summary["file"] == "api-0323.json" and continuation["file"] == "api-0324.json"
          and continuation["includes_continuation"] is True and continuation["input"] < summary["input"]
          and summary["status"] == continuation["status"] == 200, "S5 continuation not verified")
    return failures


def index(snapshot):
    check(snapshot["batch"] == BATCH and snapshot["model"] == batch.MODEL
          and snapshot["language"] == "en" and snapshot["repeats"] == 16, "unrelated snapshot")
    rows = {}
    for row in snapshot["runs"]:
        task, repeat = row["task"].lower(), row["repeat"]
        if task not in TASKS:
            continue
        check(type(repeat) is int and 1 <= repeat <= 16, "invalid repeat")
        key = f"{task}/{repeat:02}"
        check(key not in rows, f"duplicate {key}")
        rows[key] = row
    return rows


def replay(task, run):
    if task == "w1":
        from tasks.w1.advanced import grade
        return grade(run, details=True)
    if task == "w4":
        from tasks.w4.grade import grade
    elif task == "c1":
        from tasks.c1.settlement_grade import grade
    elif task == "c2":
        from tasks.c2.grade import grade
    elif task == "s1":
        from tasks.s1.circuit import audit as grade
        (manifest,) = run.glob("*/manifest.json")
        run = manifest.parent
    elif task == "s4":
        from tasks.s4.runtime import replay as grade
    elif task == "s5":
        from tasks.s5.run import replay as grade
    else:
        raise ValueError(task)
    return grade(run)


def verify(root, row):
    """Select the exact attempt recorded by the supervisor. Never rerun the model."""
    slot = row["slot"]
    task = slot.split("/")[0]
    for folder in ("rerun-1130", "recovery", ""):
        run = root / folder / slot
        if run.with_suffix(".json").exists():
            break
    state = batch.read(run.with_suffix(".json"), {})
    saved = batch.read(run / "grade.json")
    check(state.get("status") == "scored" and batch.valid_score(saved)
          and state.get("compactWindow") == row["compactWindow"]
          and state.get("revision") == row["revision"]
          and saved.get("total", saved.get("score")) == row["score"], "unmatched attempt")
    if task == "s1":
        check(not (run / "manifest.json").exists() and "scoring" not in saved,
              "expected a historical S1 Qwen slot")
        (path,) = run.glob("*/manifest.json")
    else:
        path = run / "manifest.json"
    manifest = batch.read(path, {})
    check(manifest.get("model") == batch.MODEL and manifest.get("seed", 17217) == 17217
          and manifest.get("language", "en") == "en" and manifest.get("variant", "A") == "A",
          "unrelated manifest")
    with tempfile.TemporaryDirectory(prefix="variance-replay-") as tmp:
        copied = shutil.copytree(run, Path(tmp) / run.name)
        result = replay(task, copied)
    check(batch.valid_score(result) and result.get("total", result.get("score")) == row["score"],
          "replay mismatch")
    if task == "s5":
        check(result.get("complete") is True and result.get("completed") == 38
              and result == saved, "incomplete S5 replay")
    return dict(attempt=str(run.relative_to(root)), gradeSha256=sha(run / "grade.json"),
                manifestSha256=sha(path))


def accept(snapshot=None, root=None):
    failures = incident()
    rows = index(snapshot) if snapshot is not None else {}
    if root is not None:
        check(snapshot is not None and root.name == BATCH, "expected original batch and snapshot")
    ledger = []
    cohorts = defaultdict(list)
    for slot in SLOTS:
        task = slot.split("/")[0]
        item = dict(slot=slot, status="missing", replayed=False)
        ledger.append(item)
        if slot in failures:
            item.update(failures[slot])
            if root is not None:
                log = (root / slot).with_suffix(".log")
                item["originalIntact"] = log.is_file() and sha(log) == item["logSha256"]
        row = rows.get(slot)
        if not row:
            continue
        status = row.get("status")
        if status != "scored":
            item["status"] = status if status in ("failed", "interrupted", "queued", "running") else "invalid"
            if row.get("failureKind") == "timeout":
                item["status"] = "timeout"
            continue
        window = row.get("compactWindow")
        if "score" not in row or not batch.valid_score({**row, "total": row["score"]}) or row.get("turns") != batch.TURNS[task] or (
                row.get("plannedTurns") != batch.TURNS[task] or window not in (None, batch.COMPACT_WINDOW)
                or (slot in failures and window != batch.COMPACT_WINDOW)):
            item["status"] = "invalid"
            continue
        item.update(status="scored", score=row["score"], compactWindow=window, revision=row.get("revision"))
        if root is not None:
            try:
                item.update(verify(root, item))
            except Exception as exc:
                item.update(status="replay_failed", errorType=type(exc).__name__)
                continue
            item["replayed"] = True
        cohorts[(task, window)].append(item["score"])
    summary = []
    for task in TASKS:
        vs = [v for v in ledger if v["slot"].startswith(task + "/")]
        groups = []
        for window in (None, batch.COMPACT_WINDOW):
            scores = cohorts[task, window]
            if scores:
                groups.append(dict(compactWindow=window, n=len(scores), mean=statistics.mean(scores),
                                   variance=statistics.variance(scores) if len(scores) > 1 else None))
        summary.append(dict(task=task, counts=dict(Counter(v["status"] for v in vs)), groups=groups))
    n = sum(v["status"] == "scored" for v in ledger)
    intact = sum(v.get("originalIntact") is True for v in ledger)
    verified = sum(v["replayed"] for v in ledger)
    return dict(batch=BATCH, slots=len(ledger), failures=len(failures), originalLogsMatched=intact,
                scored=n, replayed=verified, accepted=verified == len(SLOTS) and intact == len(failures),
                summary=summary, runs=ledger)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--root", type=Path, help="original batch directory, enables offline replay")
    parser.add_argument("--require-complete", action="store_true")
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_bytes()) if args.snapshot else None
    result = accept(snapshot, args.root)
    print(json.dumps(result, indent=2, allow_nan=False))
    if args.require_complete and not result["accepted"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
