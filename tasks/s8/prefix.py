"""Resume a byte-identical survey prefix through Claude's native session log."""

import hashlib
import json
import os
import re
import shutil

from .orders import CONTEXT
from .world import fingerprint


def restore(source, native, meta, desk, client, gw, d):
    from .run import order

    original = json.loads((source / "manifest.json").read_text())
    if (
        original["model"] != meta["model"]
        or original["history"] != meta["history"]
        or original["short"]
        or meta["short"]
    ):
        raise ValueError("Incompatible session prefix")
    blocks = original["blocks"][:48]
    if len(blocks) != 48 or any(
        b["index"] != i or b["phase"] != str(i) or "last_request" not in b
        for i, b in enumerate(blocks, 1)
    ):
        raise ValueError("Need the entire 48-watch survey prefix")
    seq = blocks[-1]["last_tool"]
    requests = blocks[-1]["last_request"]
    sid = blocks[0]["session"]
    trace = d / "trace"
    old = source / "trace"
    with (old / "mcp.jsonl").open() as stream:
        for i, b in enumerate(blocks, 1):
            panel = desk.start(i)
            frozen = (old / f"prompt-{i}.txt").read_text()
            if (
                order(i, meta["history"], False, panel) != frozen
                or b["panel_hash"] != fingerprint(panel)
                or b["first_tool"] != desk.seq + 1
            ):
                raise ValueError("Public prefix differs")
            for _ in range(b["last_tool"] - desk.seq):
                item = json.loads(next(stream))
                value = desk.dispatch(item["tool"], item["args"])
                if (
                    item["seq"] != desk.seq
                    or item["phase"] != str(i)
                    or fingerprint(value) != fingerprint(item["result"])
                ):
                    raise ValueError("Restored tool or observation differs")
            for filename in (f"prompt-{i}.txt", f"turn-{i}.jsonl", f"turn-{i}.stderr"):
                os.link(old / filename, trace / filename)
    for n in range(1, requests + 1):
        filename = f"api-{n:04d}.json"
        if n == 1:
            q = json.loads((old / filename).read_text())["request"]
            if not any(
                msg["role"] == "system" and CONTEXT in msg["content"]
                for msg in q["messages"]
            ):
                raise ValueError("Base instructions differ")
        os.link(old / filename, trace / filename)
    # Native store is an exact byte prefix ending before the next user message.
    body = native.read_bytes()
    prompt48 = (old / "prompt-48.txt").read_text()
    seen = False
    for line in body.splitlines():
        obj = json.loads(line)
        msg = obj.get("message", {})
        c = msg.get("content")
        if obj.get("type") == "user" and (
            c == prompt48
            or isinstance(c, list)
            and any(a.get("text") == prompt48 for a in c)
        ):
            seen = True
    if not seen:
        raise ValueError("Missing native watch 48")
    proj = re.sub(r"[^A-Za-z0-9]", "-", str((client / "desk").resolve()))
    dest = client / "config" / "projects" / proj / (sid + ".jsonl")
    dest.parent.mkdir(parents=True)
    shutil.copyfile(native, dest)
    gw.count = requests
    meta["blocks"].extend(blocks)
    meta["shared_prefix"] = {
        "protocol": original["protocol"],
        "revision": original["revision"],
        "watches": 48,
        "requests": requests,
        "tools": seq,
        "native_sha256": hashlib.sha256(body).hexdigest(),
        "original_start": original["start"],
    }
    return sid
