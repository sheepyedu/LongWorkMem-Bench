"""Export participant-visible office actions from a frozen Claude Code run."""

import gzip
import json
from pathlib import Path
import re

from tasks.w1.review import events, verify_office
from .ledger import DAYS


# Native CLI responses can echo the private HOME it used for this session.
HOST_PATH = re.compile(r"/(?:tmp/tmp[a-zA-Z0-9_-]+|private/tmp|private/var/folders|var/folders|Users/[^/\s]+)(?:/[^\s\"'`<>)]*)?")


def redact(value):
    if isinstance(value, str):
        return HOST_PATH.sub("[host-path]", value)
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        return {key: redact(item) for key, item in value.items()}
    return value


def segment(path):
    verify_office(path)
    for line, event in events(path):
        if event is None:
            raise ValueError(f"Invalid event at {path.name} line {line}")
        role = event["type"]
        if role in ("user", "assistant"):
            blocks = event.get("message", {}).get("content", [])
            if not isinstance(blocks, list):
                continue
            for block in blocks:
                kind = block["type"]
                if kind == "text":
                    yield dict(role=role, text=block["text"])
                elif kind == "tool_use":
                    yield dict(tool=block["name"], id=block["id"], arguments=block["input"])
                elif kind == "tool_result":
                    yield dict(tool_result=block["tool_use_id"], content=block["content"],
                               is_error=block.get("is_error", False))
        elif event.get("subtype") == "compact_boundary":
            yield dict(event="compact_boundary")


def export(run: Path, dest: Path):
    from .evidence import public

    def record(out, shift, phase, data):
        line = json.dumps(dict(shift=shift, segment=phase, **redact(data)), ensure_ascii=False)
        raw = (line + "\n").encode()
        public(raw)
        out.write(raw)

    with dest.open("wb") as f, gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as out:
        for t in DAYS:
            prompt = (run / "trace" / f"prompt-{t}.txt").read_text()
            partial = run / "native-recovery/partial9/turn-9.jsonl"
            if t == 9 and partial.exists():
                record(out, t, "interrupted", dict(role="prompt", text=prompt))
                for data in segment(partial):
                    record(out, t, "interrupted", data)
            record(out, t, "frozen", dict(role="prompt", text=prompt))
            for data in segment(run / "trace" / f"turn-{t}.jsonl"):
                record(out, t, "frozen", data)
