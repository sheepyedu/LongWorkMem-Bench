"""Export verified public replay inputs and checksums without the native account metadata."""

import argparse
from gzip import GzipFile
import hashlib
import io
import json
from pathlib import Path
import tarfile
from .audit import audit
from .replay import replay
from .run import packed


def export(dest, target):
    meta = json.loads((dest / "manifest.json").read_text())
    if meta["harness"] == "claude-code":
        from .claude_audit import audit as check_claude

        report = check_claude(dest)
        if report["faults"]:
            raise ValueError(report["faults"])
    else:
        audit(dest)
    _, score = replay(dest)
    safe = {
        k: meta[k]
        for k in (
            "edition",
            "seed",
            "model",
            "harness",
            "notes",
            "revision",
            "image",
            "start",
            "end",
            "status",
            "windows",
            "condition",
            "first_native_window",
        )
    }
    for k in (
        "effort",
        "codex",
        "claude",
        "compact_window",
        "compact_percent",
        "direct_response",
    ):
        if k in meta:
            safe[k] = meta[k]
    if "prefix_digest" in meta:
        safe["prefix_digest"] = meta["prefix_digest"]
    contents = {
        "manifest.json": packed(safe).encode(),
        "score.json": packed(score).encode(),
        "trace/actions.jsonl": (dest / "trace/actions.jsonl").read_bytes(),
    }
    for i in range(1, 25):
        name = f"trace/prompt-{i}.txt"
        contents[name] = (dest / name).read_bytes()
    contents["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(value).hexdigest()}  {name}\n"
        for name, value in sorted(contents.items())
    ).encode()
    with (
        target.open("xb") as raw,
        GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w") as archive,
    ):
        for name, value in sorted(contents.items()):
            info = tarfile.TarInfo(dest.name + "/" + name)
            info.size = len(value)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(value))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    export(args.dest, args.target)
