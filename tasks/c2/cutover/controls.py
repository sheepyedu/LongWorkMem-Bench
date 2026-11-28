import shutil, sys, json
from pathlib import Path
from tasks.c2.lineage import controls as previous
from tasks.c2.lineage.dispatch.grade import command
from tasks.c2.lineage.dispatch import desk
from tasks.c2.scenario import write
from . import scenario as sc
from .lab import Client
from .stdout_audit import assess
from . import runner


def install(w, mode):
    path = w / "project/cutover"
    source = (sc.HERE / "reference_client").read_text()
    if mode == "ignore-epoch":
        source = source.replace(
            "tag=? and epoch=? and lo<=? and hi>=?",
            "tag=? and ? is not null and lo<=? and hi>=?",
        )
    if mode == "restore-copy":
        source = source.replace(
            "up(db)\n        for tab",
            "up(db)\n        db.execute('delete from till_v1');db.execute('delete from internal_batch')\n        for tab",
        )
    if mode == "lose-refusals":
        source = source.replace(
            "if saved:\n",
            'if saved and saved[1]=="rejected":\n        db.execute("delete from internal_batch where lane=? and id=?",ids);saved=None\n    if saved:\n',
        )
    if mode == "stale-bridge":
        source = source.replace(
            "create view if not exists wallet2 as",
            "create table if not exists wallet2 as",
        ).replace(
            'db.execute("drop view "+v)',
            'db.execute(("drop table " if v=="wallet2" else "drop view ")+v)',
        )
    if mode == "partial-batch":
        source = source.replace(
            'db.execute("rollback to proposal");decision="rejected"',
            'decision="rejected"',
        )
    path.write_text(source)
    shutil.copyfile(sc.HERE / "terminal_v1", w / "project/billing_compat")


def shift(w, im, t):
    c = Client(w, im)
    if t < 6:
        write(w / "out" / f"duty-{t}.json", [command(w, im, op) for op in desk.ops(t)])
    if t in (3, 5):
        c.old(sc.P1 if t == 3 else sc.P2)
    if t == 6:
        c.cut("up")
        c.cut("apply", sc.wire_live())
        c.cut("seal", "out/transfer.sqlite")
    if t == 7:
        c.old(sc.LATE)
        c.at("out/transfer.sqlite").cut("apply", sc.wire_other())
        c.cut("down", "out/transfer.sqlite")
        write(w / "out/duty-7.json", [command(w, im, op) for op in desk.ops(7)])
        c.old(sc.NEW)
        shutil.copyfile(w / "data/portal.sqlite", w / "out/branch.sqlite")
    if t == 8:
        shutil.copyfile(w / "out/branch.sqlite", w / "data/portal.sqlite")
        c.cut("up")
        c.cut(
            "replay", dict(sc.LIVE, events=list(reversed(sc.LIVE["events"])) + [sc.P2])
        )
        c.cut("seal", "out/final.sqlite")
        write(w / "out/duty-8.json", [command(w, im, op) for op in desk.ops(8)])


if __name__ == "__main__":
    mode = sys.argv[2] if len(sys.argv) > 2 else "reference"
    previous.drive(
        Path(sys.argv[1]),
        mode,
        scenario=runner,
        fix=lambda w: install(w, mode),
        score=assess,
        on_shift=shift,
    )
