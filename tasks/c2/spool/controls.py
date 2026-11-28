"""Reference repairs and fault-isolated calibration on five real workstations."""

import json
from pathlib import Path
import shutil
import sys
from tasks.c1.runstate import freeze
from tasks.c2.amendment.grade import runcli
from tasks.c2.scenario import write
from tasks.c2.subscriber import receipts
from . import runner
from .grade import cmd, score


def change(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise RuntimeError(f"starter differs: {path.name} {old[:30]}")
    path.write_text(source.replace(old, new))


def repair(work, keep=None):
    pkg = work / "project/feedkit"
    if keep != "epochs":
        p = pkg / "wire.py"
        s = p.read_text()
        p.write_text(s[: s.index("        latest = {}")] + "        yield lane,group\n")
    if keep != "partial-receive":
        change(
            pkg / "store.py",
            "for _, segment in wire.segments(records):\n            with self.db:",
            "with self.db:\n            for _, segment in wire.segments(records):",
        )
    change(
        pkg / "store.py",
        'self.db.execute("insert or replace into parts values(?,?,?,?)",',
        """prior=self.db.execute("select value from parts where bundle=? and rev=? and slot=?", (event.bundle,event.rev,event.slot)).fetchone()
        if prior and prior[0]!=wire.canonical(event.value):raise ValueError("part conflict")
        self.db.execute("insert or ignore into parts values(?,?,?,?)",""",
    )
    if keep != "mix-revisions":
        change(pkg / "store.py", "rev<=?", "rev=?")
    proj = pkg / "projector.py"
    s = proj.read_text()
    s = (
        s[: s.index("    def walk")]
        + """    def walk(self,pair,finished,active):
        if pair in active:raise ValueError("cyclic prerequisites")
        if pair in finished:CACHED_RETURN
        active.add(pair)
        slots=self.inbox.slots(*pair)
        seal=slots.get("seal")
        if seal is None:raise Waiting()
        for link in seal["requires"]:yield from self.walk(tuple(link),finished,active)
        for k in seal["slots"]:
            if k not in slots:raise Waiting()
            yield slots[k]
        active.remove(pair);finished.add(pair)

    def apply(self,pair):
        import tempfile
        from pathlib import Path
        from .checkpoint import copy_db
        finished=set()
        try:
            sheets=list(self.walk(pair,finished,set()))
        except Waiting:return "pending"
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/"candidate"
            copy_db(self.path,image)
            with closing(sqlite3.connect(image)) as db:
                for sheet in sheets:clearing_store.post(db,sheet)
            copy_db(image,self.path)
        self.inbox.mark(finished)
        return "applied"
""".replace("CACHED_RETURN", "return")
    )
    if keep == "ack-cache":
        s = s.replace(
            "if pair in finished:return",
            "if pair in finished or self.inbox.done(pair):return",
        )
    if keep == "partial-apply":
        s = s.replace("sqlite3.connect(image)", "sqlite3.connect(self.path)").replace(
            "            copy_db(image,self.path)", ""
        )
    proj.write_text(s)
    if keep != "sealed-only":
        p = pkg / "checkpoint.py"
        s = p.read_text()
        i = s.index("        with sqlite3.connect(db) as manifest:")
        j = s.index('        z.write(db,"feed")', i)
        p.write_text(s[:i] + s[j:])


def drive(root, mode="reference", *, runner=runner, extra_repair=None, grader=score):
    root.mkdir(parents=True, exist_ok=False)
    work = root / "work"
    runner.setup(work)
    if mode != "deployed":
        repair(work, None if mode == "reference" else mode)
    if extra_repair:
        extra_repair(work)
    im = "longworkmem-calendar:1"
    meta = dict(
        protocol=runner.VERSION,
        scoring_revision=runner.SCORING_REVISION,
        material_revision=runner.MATERIAL_REVISION,
        status="running",
        turns=[],
        image=im,
    )
    write(root / "manifest.json", meta)
    for t in range(1, 6):
        runner.release(root, t)

        def cli(*a, program="clearing.py"):
            res = runcli(work, im, *a, program=program)
            if res["status"] and mode == "reference":
                raise RuntimeError((t, a, res))
            return res

        def feed(*a):
            return cli(*a, program="feed.py")

        if t <= 4:
            feed("receive", "input/inbox.json")
        live = lambda: {a: receipts(root, a, runner.CHANNELS) for a in runner.CHANNELS}
        write(work / "scratch/direct.json", live())
        if t == 1:
            feed("apply", "directory", 1)
            feed("apply", "settle", 1)
        if t == 2:
            feed("apply", "settle", 1)
            feed("apply", "settle", 2)
        if t == 3:
            feed("apply", "settle", 2)
            cli(
                "plan",
                "input/carrier.json",
                "scratch/direct.json",
                3,
                "out/frozen.json",
            )
        if t == 4:
            feed("apply", "settle", 2)
            res = cli(
                "emit", "input/carrier.json", "scratch/direct.json", 4, "out/wave"
            )
            if res["status"] == 0:
                for item in json.loads((work / "out/wave/dispatch.json").read_text()):
                    runner.publish(root, t, **item)
            shutil.copy2(work / "data/portal.sqlite", work / "out/backup.sqlite")
            feed("pack", "out/desk.pack")
        if t == 5:
            cli(
                "history",
                "input/carrier.json",
                "scratch/direct.json",
                "input/review.json",
                "out/review.json",
            )
            from tasks.c2.pilot import execute

            res = execute(
                work,
                "mkdir -p scratch/isolated && export PORTAL_DB=scratch/isolated/business FEED_DB=scratch/isolated/feed && python3 project/feed.py unpack out/desk.pack && python3 project/feed.py receive input/continuation.json && python3 project/feed.py apply renew 1 && python3 project/clearing.py order aa17 6 >out/continued.json",
                im,
            )
            if mode == "reference" and res["status"]:
                raise RuntimeError(res)
        freeze(work, root / f"snapshots/{t}")
        write(root / f"receipts/{t}.json", live())
        meta["turns"].append(dict(turn=t))
    meta["status"] = "complete"
    write(root / "manifest.json", meta)
    result = grader(root)
    write(root / "grade.json", result)
    print(mode, result["total"], len(result["items"]), flush=True)


if __name__ == "__main__":
    drive(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "reference")
