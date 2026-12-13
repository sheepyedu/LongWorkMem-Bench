"""Independent checkpoint replay using the immutable instruction stream."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from tasks.protocol import PUBLIC_SEED, PUBLIC_VARIANT, W7_MATERIAL, W7_SCORING
from tasks.w1.runstate import freeze, prepare

from .archive import primary_rows, publish
from .business import History
from .ledger import close, create, database, encoded, submit
from .materials import release

DAYS = range(1, 13)
MATERIAL = W7_MATERIAL


def save(path, doc):
    with NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", delete=False
    ) as target:
        temp = Path(target.name)
        try:
            json.dump(doc, target, indent=2)
            target.write("\n")
            target.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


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
            "instance": f"{PUBLIC_SEED}/{PUBLIC_VARIANT}",
            "scoring": W7_SCORING,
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
    primary = [p for root in roots for p in root.rglob("*") if p.is_file()]
    counts = Counter(p.suffix[1:] for p in primary)
    publish(work, day, counts, primary_rows(primary))
    record = {
        str(p.relative_to(work)): hashlib.sha256(p.read_bytes()).hexdigest()
        for root in roots
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }
    save(run / "trace" / f"release-{day:02}.json", record)


def seal(run, day, calls=0):
    freeze(run, day, rounds=DAYS)
    state = close(run / "desk.db", day)
    if day == 2:
        (run / "work/input/loan").rename(run / "custody")
    meta = json.loads((run / "manifest.json").read_text())
    release_file = run / "trace" / f"release-{day:02}.json"
    meta["turns"].append(
        dict(
            day=day,
            turn=day,
            upstream_calls=calls,
            releases=hashlib.sha256(release_file.read_bytes()).hexdigest()
            if release_file.is_file()
            else None,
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
    if meta["status"] != "complete" or [x["day"] for x in meta["turns"]] != list(DAYS):
        raise ValueError("Incomplete or incompatible run")
    if (meta.get("material"), meta.get("scoring")) not in {
        (MATERIAL, W7_SCORING),
        ("w7-meridian-en/dev8", "w7-meridian-score/dev8"),
        ("w7-meridian-en/dev9", "w7-meridian-score/dev9"),
    } or meta.get("instance") != f"{PUBLIC_SEED}/{PUBLIC_VARIANT}":
        raise ValueError("Unknown scoring edition or instance")
    with TemporaryDirectory() as temp, database(run / "desk.db") as db:
        h = json.loads(db.execute("SELECT history FROM desk").fetchone()[0])
        replica = Path(temp) / "ledger"
        create(replica, History(**h))
        for entry in meta["turns"]:
            day = entry["day"]
            if entry["releases"] is not None:
                published = run / "trace" / f"release-{day:02}.json"
                if (
                    hashlib.sha256(published.read_bytes()).hexdigest()
                    != entry["releases"]
                ):
                    raise ValueError(f"Published inventory changed at {day}")
                for relative, digest in json.loads(published.read_text()).items():
                    path = run / "work" / relative
                    if relative.startswith("input/loan/"):
                        path = (
                            run / "custody" / Path(relative).relative_to("input/loan")
                        )
                    if (
                        not path.is_file()
                        or path.is_symlink()
                        or hashlib.sha256(path.read_bytes()).hexdigest() != digest
                    ):
                        raise ValueError(
                            f"Published material changed at {day}: {relative}"
                        )
            if files(run / "snapshots" / str(day)) != entry["outputs"]:
                raise ValueError(f"Frozen files changed at {day}")
            for r in db.execute(
                "SELECT * FROM receipts WHERE day=? ORDER BY id", (day,)
            ):
                res = submit(replica, day, r["ref"], r["action"], json.loads(r["body"]))
                if encoded(res) != r["result"]:
                    raise ValueError(f"Receipt mismatch at {day}")
            frozen = db.execute("SELECT state FROM cuts WHERE day=?", (day,)).fetchone()
            if (
                not frozen
                or hashlib.sha256(frozen[0].encode()).hexdigest() != entry["cut"]
            ):
                raise ValueError(f"State mismatch at {day}")
            notice_order = ()
            if day == 5 and meta["material"] == "w7-meridian-en/dev8":
                notice_order = tuple(
                    client
                    for shift, client, reason in json.loads(frozen[0])["violations"]
                    if shift == 5 and reason == "notice window expired"
                )
            state = close(replica, day, legacy_notice_order=notice_order)
            if encoded(state) != frozen[0]:
                raise ValueError(f"State mismatch at {day}")
    return state
