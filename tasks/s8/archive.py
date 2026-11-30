"""Export a portable, sanitized transcript for independent replay and native audit."""

import argparse
import io
import json
import os
import re
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

PRIVATE = re.compile(
    rb"sk-[\w-]{16,}|Bearer [\w.-]{20,}|/Users/mac/|/private/var/folders/|/mount-data/|ANTHROPIC_API_KEY|127\.0\.0\.1:\d{4,}"
)


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def native_event(e):
    if e["type"] == "system" and e.get("subtype") == "init":
        obj = {k: e[k] for k in ("type", "subtype", "model", "tools", "session_id")}
        obj["mcp_servers"] = [
            {k: r[k] for k in ("name", "status")} for r in e["mcp_servers"]
        ]
        return obj
    if e["type"] == "system" and e.get("subtype") == "compact_boundary":
        return {k: e[k] for k in ("type", "subtype", "compact_metadata") if k in e}
    if e["type"] in ("user", "assistant"):
        return {
            "type": e["type"],
            "uuid": e.get("uuid"),
            "message": {"content": e["message"]["content"]},
        }
    if e["type"] == "result":
        return {
            "type": "result",
            "result": e.get("result"),
            "is_error": e.get("is_error", False),
        }
    return None


def pack(root, dest):
    if dest.exists():
        raise FileExistsError(dest)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        pending = Path(tmp) / "replay.tar.xz"
        _write_archive(root, pending)
        os.link(pending, dest)


def _write_archive(root, dest):
    with tarfile.open(dest, "x:xz", preset=2) as ta:

        def put(name, data):
            if PRIVATE.search(data):
                raise ValueError("Private metadata in " + name)
            info = tarfile.TarInfo(name)
            info.size = len(data)
            ta.addfile(info, io.BytesIO(data))

        put("manifest.json", (root / "manifest.json").read_bytes())
        for p in sorted((root / "trace").iterdir()):
            if (
                p.name == "mcp.jsonl"
                or p.name.startswith("prompt-")
                and p.suffix == ".txt"
            ):
                data = p.read_bytes()
            elif p.name.startswith("api-") and p.suffix == ".json":
                obj = json.loads(p.read_text())
                data = encode(
                    {
                        k: obj[k]
                        for k in (
                            "n",
                            "turn",
                            "status",
                            "request",
                            "response",
                            "failure_kind",
                        )
                        if k in obj
                    }
                )
            elif p.name.startswith("turn-") and p.suffix == ".jsonl":
                data = b"".join(
                    encode(v)
                    for line in p.read_text().splitlines()
                    if (v := native_event(json.loads(line))) is not None
                )
            else:
                continue
            put("trace/" + p.name, data)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run", type=Path)
    ap.add_argument("archive", type=Path)
    a = ap.parse_args()
    pack(a.run, a.archive)
