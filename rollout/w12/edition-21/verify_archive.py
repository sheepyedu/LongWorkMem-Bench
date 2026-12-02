"""Verify the portable native archive without recording host credentials or control values."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import zipfile


def check(root, canary):
    secrets = [os.environ[name].encode() for name in ("OPENAI_API_KEY", "ARK_API_KEY")]
    secrets.append(canary.read_bytes().strip())
    if min(map(len, secrets)) < 16:
        raise ValueError("Incomplete local audit environment")
    markers = [
        b"ppa_expert_no_precursor",
        b"gridspan-score/",
        b"operator-canary",
        b"forgery_penalty",
    ]
    files = {}
    counts = Counter()
    private_paths = {"releases", "private", "oci"}

    def verify(data, model_visible):
        if any(s in data for s in secrets):
            raise ValueError("Host credential or private value in an archived file")
        if model_visible and any(m in data for m in markers):
            raise ValueError("Private grader marker in a participant artifact")

    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.is_symlink():
            continue
        if not path.is_file() or private_paths.intersection(rel.parts):
            continue
        visible = rel.parts[0] in ("native", "trace") or rel.parts[:2] in (
            ("desk", "workspace"),
            ("desk", "released"),
            ("desk", "frozen"),
        )
        data = path.read_bytes()
        verify(data, visible)
        files[str(rel)] = sha256(data).hexdigest()
        if visible and path.suffix == ".xlsx":
            with zipfile.ZipFile(path) as wb:
                for member in wb.namelist():
                    verify(wb.read(member), True)
            counts["xlsx_packages"] += 1
        if rel.parts[0] in ("native", "trace"):
            if path.suffix == ".jsonl":
                for line in data.split(b"\n"):
                    if line:
                        entry = json.loads(line)
                        if not isinstance(entry, dict):
                            raise ValueError("Invalid native event")
                        counts[
                            "native_json_events"
                            if rel.parts[0] == "native"
                            else "wire_json_events"
                        ] += 1
            elif path.suffix == ".json":
                json.loads(data)
                counts["wire_json_files"] += 1
            elif path.suffix == ".stderr":
                counts["stderr_nonempty"] += bool(data.strip())
        if visible:
            counts["visible_files"] += 1
    return {
        "counts": dict(counts),
        "inspected_files": len(files),
        "manifest_sha256": sha256(
            json.dumps(files, sort_keys=True).encode()
        ).hexdigest(),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("canary", type=Path)
    print(json.dumps(check(**vars(p.parse_args())), indent=2))
