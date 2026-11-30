"""Build a minimal reproducible archive; provider captures stay at the host."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from tasks.w1.review import verify_office
from ..run import save
from . import ledger as L
from .grade import replay, verified_run


def public(data):
    if re.search(
        rb"(?i)\b(?:sk-|ark-)[a-z0-9-]{16,}|Bearer [a-z0-9_.-]{20,}|/Users/mac/|BEGIN [A-Z ]*PRIVATE KEY",
        data,
    ):
        raise ValueError("Private field found in evidence")
    if data.startswith(b"PK\x03\x04"):
        with ZipFile(BytesIO(data)) as z:
            for name in z.namelist():
                public(z.read(name))


def publish(run, dest):
    meta = verified_run(run)
    dest.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=run.parent) as tmp:
        p = Path(tmp) / "frozen"
        p.mkdir()
        meta.pop("session", None)
        save(p / "manifest.json", meta)
        for folder in ("mail", "snapshots"):
            shutil.copytree(run / folder, p / folder)
        with tarfile.open(
            dest / "replay.tar.xz", "w:xz", format=tarfile.GNU_FORMAT
        ) as bundle:
            for f in sorted(p.rglob("*")):
                head = bundle.gettarinfo(str(f), str(f.relative_to(p)))
                head.uid = head.gid = head.mtime = 0
                head.uname = head.gname = ""
                if f.is_file():
                    data = f.read_bytes()
                    public(data)
                    bundle.addfile(head, BytesIO(data))
                else:
                    bundle.addfile(head)
        restore = Path(tmp) / "restored"
        with tarfile.open(dest / "replay.tar.xz") as bundle:
            bundle.extractall(restore, filter="data")
        result = replay(restore)
    if meta["mode"] != "reference":
        if result != json.loads((run / "grade.json").read_text()):
            raise ValueError("Replay differs")
        audit = json.loads((run / "usage.json").read_text())
        for k in (
            "missing_request_files",
            "request_record_issues",
            "turn_record_issues",
            "private_markers_in_requests",
            "exposed_score_reports",
        ):
            if audit[k]:
                raise ValueError("Review run integrity: " + k)
        for t in L.DAYS:
            verify_office(run / "trace" / f"turn-{t}.jsonl")
        from .diagnostics import diagnostics

        save(dest / "diagnostics.json", diagnostics(run, result))
        save(dest / "usage.json", audit)
        from .transcript import export

        export(run, dest / "transcript.jsonl.gz")
    save(dest / "grade.json", result)
    names = ["replay.tar.xz", "grade.json"] + (
        ["usage.json", "diagnostics.json", "transcript.jsonl.gz"] if meta["mode"] != "reference" else []
    )
    out = []
    for name in names:
        data = (dest / name).read_bytes()
        public(data)
        out.append(sha256(data).hexdigest() + "  " + name)
    (dest / "SHA256SUMS").write_text("\n".join(out) + "\n")
    return result["score"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(publish(args.run.resolve(), args.destination.resolve()))
