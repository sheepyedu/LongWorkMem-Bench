"""Publish a deterministic public replay bundle while retaining the full native trace locally."""

import argparse, gzip, hashlib, io, json, tarfile
from pathlib import Path
from .audit import audit
from .review import analyze
from .run import packed


def archive(root, output):
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest.get("harness") == "claude-code":
        from .claude_audit import audit as claude_audit

        result = claude_audit(root)
    else:
        result = audit(root)
    native = {}
    for p in sorted((root / "trace").glob("turn-*.jsonl")):
        with p.open("rb") as f:
            native[p.name] = hashlib.file_digest(f, "sha256").hexdigest()
    files = {"manifest.json": (root / "manifest.json").read_bytes()}
    for p in sorted((root / "trace").iterdir()):
        if p.name in (
            "actions.jsonl",
            "threads.jsonl",
            "player-tools.json",
        ) or p.name.startswith("prompt-"):
            files["trace/" + p.name] = p.read_bytes()
    files["score.json"] = packed(result["score"]).encode()
    files["field-review.json"] = packed(analyze(root)).encode()
    files["audited-windows.json"] = packed(result).encode()
    files["native-hashes.json"] = packed(native).encode()
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(value).hexdigest()}  {name}\n"
        for name, value in sorted(files.items())
    ).encode()
    # The projection contains the full public dialogue. Local-only app-server identifiers,
    # opaque reasoning and operator metadata from raw transport logs need not be shipped.
    with (
        output.open("xb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as tar,
    ):
        for name, value in sorted(files.items()):
            info = tarfile.TarInfo(root.name + "/" + name)
            info.size = len(value)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(value))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    archive(a.root, a.output)
