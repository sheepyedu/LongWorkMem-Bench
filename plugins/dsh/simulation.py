"""DSH entry points for the simulation tasks."""

from contextlib import contextmanager
from importlib import import_module
import json

from .runner import write_json


TASKS = ("s1", "s4", "s5", "s6", "s7")
HARNESS = "deepseek-harness"


def run(task, root, route, effort, max_tokens, stop_after=None, *, assets=None):
    options = {"assets": assets} if task == "s7" else {}
    return import_module(f"tasks.{task}.dsh").run(
        root, route, effort, max_tokens, stop_after, **options
    )


def replay(task, root, *, assets=None):
    options = {"assets": assets} if task == "s7" else {}
    return import_module(f"tasks.{task}.dsh").replay(root, **options)


def window_limit(stop_after, length):
    if stop_after is None:
        return length
    if not 1 <= stop_after <= length:
        raise ValueError(f"Expected --stop-after between 1 and {length}")
    return stop_after


def tool_receipts(root):
    with (root / "dsh/calls.jsonl").open() as events:
        for line in events:
            row = json.loads(line)
            if row["phase"] == "completed":
                yield row


def verify_inventory(evidence, turns):
    turns = set(turns)
    if (set(evidence.latest) != turns or len(evidence.event_index) != len(turns)
            or set(evidence.call_index) - set(evidence.event_index)):
        raise ValueError("Unexpected DSH simulation attempt inventory")


@contextmanager
def workspace(root, task, route, effort, **fields):
    root.mkdir(parents=True, mode=0o700)
    (root / "trace").mkdir()
    manifest = root / "manifest.json"
    meta = dict(task_id=task, harness=HARNESS, provider=route.provider, model=route.model,
                effort=effort, status="running", **fields)
    write_json(manifest, meta)
    try:
        yield meta
    except BaseException as exc:
        meta["status"] = "incomplete"
        evidence = root / "dsh/run.json"
        if evidence.is_file():
            record = json.loads(evidence.read_text())
            record.update(status="incomplete", errorType=type(exc).__name__)
            write_json(evidence, record)
        raise
    finally:
        write_json(manifest, meta)
