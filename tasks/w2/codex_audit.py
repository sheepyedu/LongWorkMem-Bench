"""Validate the native thread and project only business-visible events for publication."""

import json
from collections import Counter

from tasks.codex_trace import native_usage, recorded_turn

from . import office
from .calloffs.audit import inspect as inspect_orders
from .calloffs.records import ADDITIONS
from .calloffs.records import CONTEXT as SATELLITE_CONTEXT
from .revisions.audit import inspect as inspect_tender
from .revisions.casebook import CONTEXT, PROMPTS


def completed_items(run, t):
    with (run / "trace" / f"turn-{t}.jsonl").open() as f:
        for line in f:
            msg = json.loads(line)["message"]
            if msg.get("method") == "item/completed":
                yield msg["params"]["item"]


def public_transcript(run, t, out):
    for item in completed_items(run, t):
        kind = item["type"]
        if kind == "dynamicToolCall":
            fields = ["tool", "arguments", "success", "contentItems"]
        elif kind == "agentMessage":
            fields = ["text"]
        elif kind == "contextCompaction":
            fields = []
        else:
            continue
        print(json.dumps({"type": kind, **{k: item[k] for k in fields}}), file=out)


def audit(run, meta):
    threads = [
        json.loads(l) for l in (run / "trace/threads.jsonl").read_text().splitlines()
    ]
    allowed = ["office_" + x["name"] for x in office.tool_definitions(meta)]
    if len(threads) != 1 or any(
        threads[0].get(k) != v
        for k, v in {
            "thread": meta["session"],
            "model": meta["model"],
            "effort": meta["effort"],
            "environments": [],
            "tools": allowed,
            "context": CONTEXT + SATELLITE_CONTEXT,
        }.items()
    ):
        raise ValueError("Codex thread differs from the task boundary")
    turns = []
    boundaries = []
    previous = {}
    for e, core, extra in zip(meta["turns"], PROMPTS, ADDITIONS, strict=True):
        t = e["turn"]
        prompt = core + " " + extra
        if (run / "trace" / f"prompt-{t}.txt").read_text() != prompt:
            raise ValueError(f"Unexpected shift {t} prompt")
        recorded_turn(run, t, meta["session"], prompt, allowed)
        tools = Counter()
        for item in completed_items(run, t):
            if item["type"] == "contextCompaction":
                boundaries.append(t)
            if item["type"] == "dynamicToolCall":
                tools[item["tool"]] += 1
        cumulative = e["session_usage_total"]
        delta = (
            {k: v - previous.get(k, 0) for k, v in cumulative.items()}
            if cumulative and previous is not None
            else None
        )
        previous = cumulative
        turns.append(
            {
                "turn": t,
                "tools": tools,
                "usage": delta,
                "compactions": boundaries.count(t),
            }
        )
    events = json.loads((run / "desk.json").read_text())
    return {
        "harness": meta["harness"],
        "model": meta["model"],
        "effort": meta["effort"],
        "rounds": turns,
        "usage": native_usage(run, meta),
        "revisions": inspect_tender(events, boundaries, bonded=True),
        "satellite": inspect_orders(events),
    }
