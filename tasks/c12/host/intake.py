"""Private per-session storage for source submissions and blind receipts."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

from tasks.c12.materials.R1.bench_harness.contract import ROUNDS, accepted_path, validate_manifest
from tasks.c12.upstream import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS blobs (digest TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots (
    id TEXT PRIMARY KEY, stage TEXT NOT NULL, phase TEXT NOT NULL,
    digest TEXT NOT NULL, manifest_valid INTEGER NOT NULL, inventory TEXT NOT NULL,
    UNIQUE(stage, phase, digest));
CREATE UNIQUE INDEX IF NOT EXISTS one_final ON snapshots(phase) WHERE phase='final';
"""


def receipt(row):
    sid, digest, valid = row
    return {"submission_id": sid, "received": True, "manifest_valid": bool(valid),
            "sha256": digest}


class SealedDelivery(ValueError):
    """A valid receipt already exists for this terminal delivery slot."""


def store(db, stage, phase, records, *, replay_only=False):
    """Called with file bytes received by the host, never participant-selected host paths."""
    if stage not in ROUNDS or phase not in ("round", "final") or (phase == "final" and stage != "R5"):
        raise ValueError("Invalid submission stage")
    scope = json.loads((ROOT / "materials/R1/scope_manifest.json").read_text())
    with closing(sqlite3.connect(db, timeout=30)) as cx, cx:
        cx.executescript(SCHEMA)
        cx.execute("BEGIN IMMEDIATE")
        inventory = {}
        manifest = None
        for name, data in records:
            if not accepted_path(name) or name in inventory or type(data) is not bytes:
                raise ValueError("Invalid submission record")
            digest = hashlib.sha256(data).hexdigest()
            cx.execute("INSERT OR IGNORE INTO blobs VALUES (?,?)", (digest, data))
            inventory[name] = digest
            if name == "manifest.json":
                try:
                    manifest = json.loads(data)
                except (ValueError, UnicodeError, RecursionError):
                    pass
        canonical = json.dumps(inventory, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        errors = validate_manifest(manifest, scope, stage)
        valid = not errors
        # Keep rejected evidence addressable for offline replay, including
        # invalid finals recorded with the old one-slot schema.
        cx.execute("UPDATE snapshots SET phase='rejected' WHERE phase='final' AND manifest_valid=0")
        rejected = phase=="final" and not valid
        if rejected:
            phase = "rejected"
        sid = f"c12-{stage.lower()}-{phase}-{digest}"
        existing = cx.execute("SELECT id,digest,manifest_valid FROM snapshots WHERE stage=? AND phase=? AND digest=?",
                              (stage,phase,digest)).fetchone()
        def response(row):
            result = receipt(row)
            if rejected:
                result.update(received=False,ok=False,error="Invalid final manifest. " + " ".join(errors))
            return result
        if existing:
            return response(existing)
        if replay_only:
            raise ValueError("Stage already frozen")
        if cx.execute("SELECT 1 FROM snapshots WHERE phase='final'").fetchone():
            raise SealedDelivery("Final delivery already sealed. The first accepted snapshot is retained. See /workspace/final_receipt.json.")
        cx.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?)", (sid, stage, phase, digest, valid, canonical))
        return response((sid, digest, valid))


def restore(db, sid, directory):
    """Materialize exact captured bytes into a fresh, host-selected directory."""
    from tempfile import TemporaryDirectory
    directory = Path(directory)
    if directory.exists():
        raise FileExistsError(directory)
    with closing(sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro", uri=True)) as cx:
        row = cx.execute("SELECT inventory,digest FROM snapshots WHERE id=?", (sid,)).fetchone()
        if row is None or hashlib.sha256(row[0].encode()).hexdigest() != row[1]:
            raise ValueError("Snapshot missing or damaged")
        with TemporaryDirectory(dir=directory.parent) as tmp:
            tree = Path(tmp) / "source"
            tree.mkdir()
            for name, digest in json.loads(row[0]).items():
                data, = cx.execute("SELECT data FROM blobs WHERE digest=?", (digest,)).fetchone()
                if not accepted_path(name) or hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("Invalid snapshot content")
                out = tree / name
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(data)
            tree.rename(directory)
