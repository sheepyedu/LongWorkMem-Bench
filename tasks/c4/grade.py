"""Replay static releases in isolated Chromium. Keep each attempt's evidence."""

import argparse
import hashlib
import json
import os
from pathlib import Path


def fingerprint(root):
    h = hashlib.sha256()
    for file in sorted(root.rglob("*")):
        if file.is_symlink():
            body = os.readlink(file).encode()
        elif file.is_file():
            body = file.read_bytes()
        else:
            continue
        h.update(
            str(file.relative_to(root)).encode() + b"\0" + hashlib.sha256(body).digest()
        )
    return h.hexdigest()


def grade(run, out, scoring=None):
    from .v54.host_replay import grade as replay
    from .v55 import scenario as desk

    manifest = json.loads((run / "manifest.json").read_bytes())
    if manifest.get("protocol") != desk.VERSION or scoring not in (None, desk.SCORING):
        raise ValueError("Incompatible Crossport protocol or scoring version")
    if any(manifest.get(key) != value for key, value in desk.edition_hashes().items()):
        raise ValueError(
            "Material or evaluator fingerprint differs from the enrolled edition"
        )
    return replay(run, out, manifest, desk)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--scoring", choices=["5.3"])
    a = p.parse_args()
    print(json.dumps(grade(a.run.resolve(), a.out.resolve(), a.scoring), indent=2))
