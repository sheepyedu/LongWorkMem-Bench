"""Build a public workbench trace without provider request bodies or hidden reasoning."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import json
from pathlib import Path
import re


SENSITIVE = re.compile(
    r"(?<![a-zA-Z0-9])(?:sk-[a-zA-Z0-9_-]{25,}|ark-[a-zA-Z0-9-]{28,}|"
    r"gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[a-zA-Z0-9_]{30,}|omnitax-local-[a-f0-9]{32,})"
    r"|(?:Authorization:[ \t]*Bearer[ \t]+)[a-zA-Z0-9._-]+"
    r"|w17-private-eval-canary|W17-PRIVATE-CONTROLS", re.IGNORECASE,
)
GATEWAY_FIELDS = ("id", "window", "time", "route", "status", "upstream", "duration_s", "usage",
                  "provider_model", "completed_response", "request_bytes", "terminal_type", "error")


def rows(path):
    with path.open(encoding="utf-8") as stream:
        for line, raw in enumerate(stream, 1):
            if raw.strip():
                yield line, json.loads(raw)


def projection(event):
    kind = event.get("type")
    if kind in ("assistant", "user"):
        copied = []
        message = event.get("message", {})
        body = message.get("content", ()) if isinstance(message, dict) else message
        if isinstance(body, str):
            body = [{"type": "text", "text": body}]
        for part in body if isinstance(body, list) else ():
            part_type = part.get("type")
            if part_type == "text":
                copied.append({"type": "text", "text": part.get("text", "")})
            if part_type in ("tool_use", "tool_result"):
                copied.append({k: part[k] for k in ("type", "id", "name", "tool_use_id", "is_error") if k in part})
        return {"type": kind, "content": copied} if copied else None
    if kind in ("item.started", "item.completed", "item.updated"):
        item = event["item"]
        item_kind = item.get("type")
        if item_kind == "agent_message":
            return {"type": kind, "item": item_kind, "text": item.get("text", "")}
        if item_kind in ("mcp_tool_call", "command_execution"):
            return {"type": kind, "item": item_kind, **{key: item[key]
                    for key in ("id", "server", "tool", "status") if key in item}}
        return None
    if kind == "system" and event.get("subtype") == "thinking_tokens":
        return None
    if kind in ("system", "result", "thread.started", "turn.started", "turn.completed", "turn.failed", "error"):
        extra = {key: event[key] for key in ("subtype", "written_at", "duration_ms", "num_turns", "usage",
                                            "stop_reason", "message") if key in event and
                 (key != "message" or isinstance(event[key], str))}
        return {"type": kind, **extra}
    return None


def export(run, output):
    totals = Counter()

    def emit(stream, kind, index, row):
        literal = json.dumps({"stream": kind, "index": index, **row}, ensure_ascii=False,
                             sort_keys=True, separators=(",", ":"))
        redacted, count = SENSITIVE.subn("[redacted]", literal)
        totals[kind] += 1
        totals["redactions"] += count
        stream.write((redacted + "\n").encode())

    with output.open("wb") as encoded, gzip.GzipFile(filename="", fileobj=encoded, mode="wb", mtime=0) as stream:
        for f in sorted((run / "native").glob("r*.jsonl")):
            for line, event in rows(f):
                data = projection(event)
                if data:
                    emit(stream, "native", line, {"capture": f.name, **data})
        for line, event in rows(run / "shell.jsonl"):
            emit(stream, "workbench", line, event)
        for line, event in rows(run / "gateway.jsonl"):
            emit(stream, "gateway", line, {key: event[key] for key in GATEWAY_FIELDS if key in event})
        for line, event in rows(run / "turns.jsonl"):
            emit(stream, "attendance", line, {key: event[key] for key in ("attempt", "exit", "filed", "round")})
    return dict(totals)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(export(args.run, args.output), sort_keys=True))


if __name__ == "__main__":
    main()
