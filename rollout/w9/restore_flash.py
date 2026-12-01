"""Restore the pinned W9 v4.1 Flash bundle and verify each reconstructed provider file."""

import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

EXPECTED_ARCHIVE = "76c1791e099f28362dd1f7c0edbba6e843b06639eb420c18507c3bde9ff6a9d0"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(record):
    return json.dumps(record, ensure_ascii=False).encode()


def restore(archive, dest):
    if sha(archive.read_bytes()) != EXPECTED_ARCHIVE:
        raise ValueError("Archive differs from the published W9 Flash trial.")
    if dest.exists():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        unpacked = folder / "unpacked"
        stage = folder / "run"
        stage.mkdir()
        with tarfile.open(archive) as t:
            names = set()
            for m in t:
                p = Path(m.name)
                if (
                    not m.isfile()
                    or p.is_absolute()
                    or ".." in p.parts
                    or m.name in names
                ):
                    raise ValueError("Invalid member")
                names.add(m.name)
                out = unpacked / p
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(t.extractfile(m).read())

        def load(h):
            if not re.fullmatch("[a-f0-9]{64}", h):
                raise ValueError("Invalid object key")
            raw = (unpacked / "objects" / h).read_bytes()
            if sha(raw) != h:
                raise ValueError("Invalid wire object")
            return json.loads(raw)

        index = json.loads((unpacked / "manifest.json").read_bytes())
        for name, info in index.items():
            rel = Path(name)
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError("Invalid output path")
            if info.get("pooled"):
                rec = json.loads((unpacked / "wire" / rel.name).read_bytes())
                q = rec.get("request", {})
                if "messages" in q:
                    q["messages"] = [load(h) for h in q["messages"]]
                if "tools" in q:
                    q["tools"] = load(q["tools"])
                data = encode(rec)
            else:
                data = (unpacked / "files" / rel).read_bytes()
            if sha(data) != info["sha256"] or len(data) != info["bytes"]:
                raise ValueError("Output checksum mismatch: " + name)
            out = stage / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
        stage.rename(dest)
    return len(index)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("destination", type=Path)
    args = p.parse_args()
    print(restore(args.archive, args.destination))
