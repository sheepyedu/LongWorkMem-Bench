"""Identify the immutable candidate inputs consumed by a host replay."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from .cluster import Cluster
from .provenance import canonical
from .release import file_sha


def read(path):
    return json.loads(path.read_bytes())


def verify_archive(path, expected):
    actual = file_sha(path)
    if actual != expected:
        raise ValueError(f"frozen artifact digest mismatch for {path.name}")
    return actual


def submission(root):
    releases = {}
    for n in range(1, 6):
        name = f"r{n}"
        folder = root / "releases" / name
        sealed = folder / "receipt.json"
        missing = root / "incomplete" / name / "receipt.json"
        if sealed.is_file() == missing.is_file():
            raise ValueError(f"expected exactly one terminal record for {name}")
        if missing.exists():
            record = read(missing)
            if record.get("stage") != n:
                raise ValueError(f"incorrect missing-stage record for {name}")
            releases[name] = {"missing": record}
            continue
        rec = read(sealed)
        releases[name] = {
            "source": verify_archive(folder / "source.tar.gz", rec["source_sha"]),
            "deployment": verify_archive(folder / "deployment.tar.gz", rec["deployment_sha"]),
            "image": rec["image"],
        }
    history = None
    if "missing" not in releases["r1"]:
        folder = root / "historical" / "r1"
        history = read(folder / "manifest.json")
        required=set() if history.get("state")=="application_unavailable" else {*Cluster.names,"partner"}
        if history["image"] != releases["r1"]["image"] or set(history["volumes"])!=required:
            raise ValueError("historical manifest does not describe the sealed R1 fleet")
        for role, digest in history["volumes"].items():
            verify_archive(folder / (role + ".tar.gz"), digest)
    db_path = (root / "operations" / "desk.sqlite").resolve()
    # Hash logical records in one SQLite snapshot, including committed WAL entries.
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        tables = {table: canonical(db.execute("SELECT * FROM " + table + " ORDER BY rowid").fetchall())
                  for table in ("actions", "refusals", "seals", "phase", "observations")}
    return {"releases": releases, "history": history, "desk": tables}


def bind_submission(root):
    root = Path(root)
    expected = submission(root)
    lock = root / "grade-submission.json"
    if lock.exists():
        if read(lock) != expected:
            raise ValueError("cached grade inputs differ from the submitted work")
    else:
        if any((root / d).exists() for d in ("grades", "stage-grades", "performance.json", "scores.json")):
            raise ValueError("existing observations lack a submission fingerprint; replay in a fresh directory")
        with lock.open("x") as out:
            json.dump(expected, out, indent=2)
    return expected
