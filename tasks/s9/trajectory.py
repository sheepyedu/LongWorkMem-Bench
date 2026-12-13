"""Archive the public Claude Code conversation and verify it against an independent seat."""

import argparse
from collections import Counter, defaultdict, deque
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.protocol import S9_CONDITION, S9_MATERIAL
from tasks.s4.audit import content
from tasks.s4.records import read_lines
from .audit import public_check
from .campaign import opening_prompt, retry_prompt
from .claude import CONTEXT
from .grade import receipt_object, score
from .live import LiveDesk
from .public import TOOLS
from .seat import Seat, digest

FORMAT = "s9-public-trajectory/1"
RELEASE = Path(__file__).resolve().parents[2] / "rollout" / "s9"


def wire(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def header(model):
    return dict(event="briefing", format=FORMAT, model=model, edition=S9_MATERIAL, condition=S9_CONDITION,
                seed=17217, instructions=CONTEXT, tools=TOOLS)


def dispatch_order(trace):
    ordered = defaultdict(deque)
    ordinal = 0
    for call, reply in zip(read_lines(trace / "dispatch.jsonl"), read_lines(trace / "public-returns.jsonl"), strict=True):
        if call["origin"] == "model":
            ordinal += 1
            key = digest([call["window"], call["tool"], call["args"], reply["result"]])
            ordered[key].append(ordinal)
    return ordered


def public_windows(run, report):
    trace = run / "trace"
    ordered = dispatch_order(trace)
    windows = defaultdict(list)
    windows[1].append(header(report["model"]))
    summaries = defaultdict(deque)
    for adoption in report["summary_adoptions"]:
        request = adoption["request"]
        response = json.loads((trace / f"api-{request:04}.json").read_text())["response"]
        text = content(response["choices"][0]["message"]["content"])
        summary = text.rsplit("<summary>", 1)[1].split("</summary>", 1)[0].strip()
        summaries[adoption["window"]].append(dict(request=request, adopted_in=adoption["adopted_in"], text=summary))
    ids = {}
    calls = {}
    previous = 0
    for turn in json.loads((run / "manifest.json").read_text())["turns"]:
        w, i = turn["window"], turn["index"]
        rows = windows[w]
        prompt = (trace / f"prompt-{i}.txt").read_text()
        if previous == w:
            rows.append(dict(event="retry", text=prompt))
        else:
            title, packet, *instructions = prompt.split("\n")
            rows.append(dict(event="opening", window=w, text=title, packet=json.loads(packet), followup=instructions))
        previous = w
        for native in read_lines(trace / f"turn-{i}.jsonl"):
            role = native.get("type")
            if native.get("subtype") == "compact_boundary":
                boundary = native["compact_metadata"]
                rows.append(dict(event="compaction", pre_tokens=boundary["pre_tokens"], post_tokens=boundary["post_tokens"]))
            for block in native.get("message", {}).get("content", []):
                kind = block["type"]
                if role == "assistant" and kind == "text":
                    rows.append(dict(event="assistant", text=block["text"]))
                elif role == "assistant" and kind == "tool_use":
                    number = len(ids) + 1
                    ids[block["id"]] = number
                    calls[number] = (block["name"].removeprefix("mcp__table__"), block["input"])
                    rows.append(dict(event="call", id=number, name=block["name"], args=block["input"]))
                elif role == "user" and kind == "tool_result":
                    number = ids[block["tool_use_id"]]
                    body = content(block["content"])
                    if block.get("is_error"):
                        rows.append(dict(event="client_rejection", id=number, text=body))
                    else:
                        reply = json.loads(body)
                        tool, args = calls[number]
                        ranks = ordered[digest([w, tool, args, reply])]
                        check(ranks, f"Unmatched public return in W{w:02d}")
                        rows.append(dict(event="return", id=number, dispatch=ranks.popleft(), result=reply))
                elif role == "user" and kind == "text":
                    adopted = summaries[w].popleft()
                    check(adopted["text"] in block["text"], "Native continuation differs from the adopted provider summary")
                    rows.append(dict(event="summary", **adopted))
    check(not any(ordered.values()) and not any(summaries.values()), "Unpublished dispatch or summary")
    return windows


def verify(directory):
    """Replay all five tools in referee dispatch order, including refusals after a seal."""
    seat = Seat()
    desk = LiveDesk(seat, io.StringIO(), io.StringIO())
    names = [f"w{w:02d}.jsonl" for w in range(1, 25)]
    check(sorted(p.name for p in directory.iterdir()) == names, "Expected exactly 24 window files")
    files, events = {}, Counter()
    next_call = next_dispatch = 1
    model = None
    for w, name in enumerate(names, 1):
        path = directory / name
        data = path.read_bytes()
        public_check(data)
        files[name] = sha256(data).hexdigest()
        rows = (json.loads(line, object_pairs_hook=receipt_object) for line in data.splitlines() if line.strip())
        if w == 1:
            brief = next(rows)
            model = brief["model"]
            check(brief == header(model), "Changed campaign briefing or tool catalogue")
            events["briefing"] += 1
        first = next(rows)
        check(first["event"] == "opening" and first["window"] == w, "Missing opening")
        actual = "\n".join([first["text"], json.dumps(first["packet"], separators=(",", ":")), *first["followup"]])
        check(actual == opening_prompt(w, desk.open(w)), f"Opening differs in W{w:02d}")
        events["opening"] += 1
        calls, answered, dispatches = {}, set(), {}
        for row in rows:
            event = row["event"]
            events[event] += 1
            if event == "call":
                check(type(row["id"]) is int and row["id"] == next_call, "Discontinuous call")
                calls[next_call] = (row["name"], row["args"])
                next_call += 1
            elif event in ("return", "client_rejection"):
                key = row["id"]
                check(type(key) is int and key in calls and key not in answered, "Unmatched call ID")
                answered.add(key)
                if event == "return":
                    ordinal = row["dispatch"]
                    check(type(ordinal) is int and ordinal not in dispatches, "Invalid dispatch ordinal")
                    tool, args = calls[key]
                    check(tool.startswith("mcp__table__"), "Unknown seat namespace")
                    dispatches[ordinal] = (tool.removeprefix("mcp__table__"), args, row["result"])
            elif event == "retry":
                check(row["text"] == retry_prompt(w), "Changed continuation prompt")
            elif event not in ("assistant", "compaction", "summary"):
                raise ValueError(f"Unknown public event {event}")
        check(answered == calls.keys(), "Missing tool return")
        for ordinal, (tool, args, result) in sorted(dispatches.items()):
            check(ordinal == next_dispatch, "Discontinuous referee dispatch")
            check(desk.dispatch(tool, args) == result, f"Public tool result differs in W{w:02d}, call {ordinal}")
            next_dispatch += 1
        check(desk.sealed, f"Unsealed W{w:02d}")
    check(seat.finished and seat.board.tick == 96, "Incomplete campaign")
    return dict(model=model, files=files, events=dict(events), result=score(seat))


def export(run, dest):
    from .claude_audit import audit

    if dest.exists():
        raise FileExistsError(dest)
    report = audit(run)
    windows = public_windows(run, report)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as scratch:
        staged = Path(scratch) / "windows"
        staged.mkdir()
        for w, rows in windows.items():
            (staged / f"w{w:02d}.jsonl").write_text("".join(wire(r) + "\n" for r in rows), encoding="utf-8")
        observed = verify(staged)
        check(observed["result"] == report["result"], "Published replay differs from audited result")
        staged.rename(dest)
    return observed


def verify_release(directory):
    checked = verify(directory)
    runs = json.loads((RELEASE / "results.json").read_text())["runs"].values()
    run = next((r for r in runs if r["model"] == checked["model"]), None)
    check(run is not None, "Unknown archived player")
    check(checked["files"] == run["trajectory"]["sha256"], "Window file differs from the frozen release")
    check(checked["events"] == run["trajectory"]["events"], "Changed native event counts")
    check(checked["result"] == run["result"], "Changed official score or measurements")
    return checked


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    writer = commands.add_parser("export", help="audit a native run and export the public events to a new directory")
    writer.add_argument("run", type=Path)
    writer.add_argument("directory", type=Path)
    reader = commands.add_parser("verify", help="check the archived hashes and replay all public tool results")
    reader.add_argument("directory", type=Path)
    args = cli.parse_args()
    try:
        result = export(args.run, args.directory) if args.action == "export" else verify_release(args.directory)
    except (OSError, ValueError, KeyError, IndexError, TypeError, StopIteration) as exc:
        cli.exit(1, f"Trajectory verification failed: {exc}\n")
    print(result["model"], result["result"]["score"], len(result["files"]), "windows verified")
