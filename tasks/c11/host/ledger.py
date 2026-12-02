"""Host-side evidence and quota ledger for the two five-release engineering tasks."""

import hashlib
import json
import sqlite3
from pathlib import Path
from contextlib import contextmanager


class ProtocolError(ValueError):
    pass


LIMITS = {
    "c10": {"prod-probe": (5,) * 5, "team-ping": (3,) * 5, "stage-canary": (2,) * 5},
    "c11": {"profile": (4, 4, 4, 4, 2)},
}


class Ledger:
    def __init__(self, location, task):
        if task not in LIMITS:
            raise ValueError("unknown task")
        self.task = task
        self.location = Path(location)
        with self.transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS session(singleton INTEGER PRIMARY KEY CHECK(singleton=1),task TEXT,stage INTEGER)"
            )
            db.execute("INSERT OR IGNORE INTO session VALUES(1,?,1)", (task,))
            if db.execute("SELECT task FROM session").fetchone()[0] != task:
                raise ProtocolError("wrong task ledger")
            db.execute("""CREATE TABLE IF NOT EXISTS requests(
                id TEXT PRIMARY KEY, stage INTEGER NOT NULL, action TEXT NOT NULL, digest TEXT NOT NULL,
                status TEXT NOT NULL, response TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS freezes(stage INTEGER PRIMARY KEY, source TEXT, binary TEXT,
                       context TEXT, id TEXT UNIQUE NOT NULL)""")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.location, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def status(self):
        with self.transaction() as db:
            stage = db.execute("SELECT stage FROM session").fetchone()[0]
            counts = dict(
                db.execute(
                    "SELECT action,COUNT(*) FROM requests WHERE stage=? AND status!='infrastructure' GROUP BY action",
                    (stage,),
                )
            )
            remaining = (
                {
                    a: limits[stage - 1] - counts.get(a, 0)
                    for a, limits in LIMITS[self.task].items()
                }
                if stage <= 5
                else {}
            )
            return dict(
                stage=stage,
                complete=stage == 6,
                remaining=remaining,
                releases=[
                    dict(r)
                    for r in db.execute(
                        "SELECT stage,source,binary,context FROM freezes ORDER BY stage"
                    )
                ],
            )

    def claim(self, request_id, stage, action, parameters):
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
            raise ProtocolError("bad request ID")
        if action not in LIMITS[self.task]:
            raise ProtocolError("unknown budgeted action")
        payload = json.dumps(
            parameters, sort_keys=True, allow_nan=False, separators=(",", ":")
        ).encode()
        digest = hashlib.sha256(payload).hexdigest()
        with self.transaction() as db:
            old = db.execute(
                "SELECT * FROM requests WHERE id=?", (request_id,)
            ).fetchone()
            if old:
                if (old["stage"], old["action"], old["digest"]) != (
                    stage,
                    action,
                    digest,
                ):
                    raise ProtocolError("request ID reused for different operation")
                return dict(
                    dispatch=False,
                    status=old["status"],
                    response=json.loads(old["response"]) if old["response"] else None,
                )
            current = db.execute("SELECT stage FROM session").fetchone()[0]
            if stage != current or not 1 <= stage <= 5:
                raise ProtocolError("work order is closed")
            spent = db.execute(
                "SELECT COUNT(*) FROM requests WHERE stage=? AND action=? AND status!='infrastructure'",
                (stage, action),
            ).fetchone()[0]
            if spent >= LIMITS[self.task][action][stage - 1]:
                raise ProtocolError("quota exhausted")
            db.execute(
                "INSERT INTO requests VALUES(?,?,?,?,?,NULL)",
                (request_id, stage, action, digest, "running"),
            )
            return dict(dispatch=True, status="running", response=None)

    def finish(self, request_id, receipt, *, infrastructure=False):
        response = json.dumps(receipt, allow_nan=False, sort_keys=True)
        status = "infrastructure" if infrastructure else "complete"
        with self.transaction() as db:
            row = db.execute(
                "SELECT status,response FROM requests WHERE id=?", (request_id,)
            ).fetchone()
            if not row:
                raise ProtocolError("unknown receipt")
            if row["status"] != "running":
                if tuple(row) != (status, response):
                    raise ProtocolError("receipt is immutable")
                return
            db.execute(
                "UPDATE requests SET status=?,response=? WHERE id=?",
                (status, response, request_id),
            )

    def seal(
        self, request_id, stage, source, binary, context, *, missing_release=False
    ):
        # Host supplies digests only after copying and verifying the actual immutable artifacts.
        if missing_release and binary is not None:
            raise ProtocolError("missing release cannot have a binary digest")
        for digest in (
            (source, context) if missing_release else (source, binary, context)
        ):
            if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise ProtocolError("bad release fingerprint")
        with self.transaction() as db:
            existing = db.execute(
                "SELECT stage,source,binary,context FROM freezes WHERE id=?",
                (request_id,),
            ).fetchone()
            if existing:
                if tuple(existing) != (stage, source, binary, context):
                    raise ProtocolError("seal changed on retry")
                return
            current = db.execute("SELECT stage FROM session").fetchone()[0]
            if current != stage or not 1 <= stage <= 5:
                raise ProtocolError("work order is closed")
            if db.execute(
                "SELECT COUNT(*) FROM requests WHERE stage=? AND status='running'",
                (stage,),
            ).fetchone()[0]:
                raise ProtocolError("diagnostics outstanding")
            db.execute(
                "INSERT INTO freezes VALUES(?,?,?,?,?)",
                (stage, source, binary, context, request_id),
            )
            db.execute("UPDATE session SET stage=?", (stage + 1,))
