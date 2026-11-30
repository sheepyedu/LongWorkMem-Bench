"""Independent checkpoint replay using the immutable instruction stream."""

import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w1.runstate import freeze, prepare

from .archive import publish
from .business import History
from .ledger import close, create, database, encoded, submit
from .materials import release

DAYS = range(1, 13)
MATERIAL = "meridian-dev/1"


def save(path, doc):
    temp = path.with_suffix(".new")
    temp.write_text(json.dumps(doc, indent=2) + "\n")
    temp.replace(path)


def files(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def start(run, history=History()):
    prepare(run)
    create(run / "desk.db", history)
    save(
        run / "manifest.json",
        {
            "task": "W7",
            "material": MATERIAL,
            "instance": "17217/A",
            "status": "running",
            "turns": [],
        },
    )


def advance(run, day):
    with database(run / "desk.db") as db:
        current, h, s = db.execute("SELECT * FROM desk").fetchone()
    if day != current:
        raise ValueError("Not the active window")
    work = run / "work"
    release(work, day, History(**json.loads(h)), json.loads(s))
    roots = [work / "inbox" / f"{day:02}"]
    if day == 1:
        roots.append(work / "input")
    counts = Counter(
        p.suffix[1:] for root in roots for p in root.rglob("*") if p.is_file()
    )
    publish(work, day, counts)


def seal(run, day, calls=0):
    freeze(run, day, rounds=DAYS)
    state = close(run / "desk.db", day)
    if day == 2:
        shutil.rmtree(run / "work/input/loan")
    meta = json.loads((run / "manifest.json").read_text())
    meta["turns"].append(
        dict(
            day=day,
            turn=day,
            upstream_calls=calls,
            cut=hashlib.sha256(encoded(state).encode()).hexdigest(),
            outputs=files(run / "snapshots" / str(day)),
        )
    )
    if day == 12:
        meta["status"] = "complete"
    save(run / "manifest.json", meta)
    return state


def replay(run):
    meta = json.loads((run / "manifest.json").read_text())
    if (meta["status"], meta["material"], [x["day"] for x in meta["turns"]]) != (
        "complete",
        MATERIAL,
        list(DAYS),
    ):
        raise ValueError("Incomplete or incompatible run")
    with TemporaryDirectory() as temp, database(run / "desk.db") as db:
        h = json.loads(db.execute("SELECT history FROM desk").fetchone()[0])
        replica = Path(temp) / "ledger"
        create(replica, History(**h))
        for entry in meta["turns"]:
            day = entry["day"]
            if files(run / "snapshots" / str(day)) != entry["outputs"]:
                raise ValueError(f"Frozen files changed at {day}")
            for r in db.execute(
                "SELECT * FROM receipts WHERE day=? ORDER BY id", (day,)
            ):
                res = submit(replica, day, r["ref"], r["action"], json.loads(r["body"]))
                if encoded(res) != r["result"]:
                    raise ValueError(f"Receipt mismatch at {day}")
            state = close(replica, day)
            frozen = db.execute("SELECT state FROM cuts WHERE day=?", (day,)).fetchone()
            if (
                not frozen
                or encoded(state) != frozen[0]
                or hashlib.sha256(frozen[0].encode()).hexdigest() != entry["cut"]
            ):
                raise ValueError(f"State mismatch at {day}")
    return state
