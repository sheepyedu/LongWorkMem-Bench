import json, os, shutil, sys
from pathlib import Path
from tasks.c1.runstate import freeze
from tasks.c2.scenario import write
from tasks.c2.subscriber import receipts
from . import scenario as sc, runner
from .grade import cli, output, grade, apply_emit
from .reference import repair


def drive(run, mode="reference", *, scenario=sc, fix=repair, score=grade, on_shift=None):
    run.mkdir(parents=True, exist_ok=False)
    w = run / "work"
    scenario.setup(w)
    im = "longworkmem-calendar:1"
    if mode != "starter":
        fix(w)
    p = w / "project/branchlib/project.py"
    if mode == "forget-void":
        s = p.read_text().replace("if h not in skip:", "if True:")
        p.write_text(s)
    if mode == "collapse-equal":
        s = p.read_text().replace(
            "return collect(head)",
            """values=collect(head)
        unique={}
        for origin,v in sorted(values.items()):unique.setdefault(v,origin)
        return {origin:v for v,origin in unique.items()}""",
        )
        p.write_text(s)
    if mode == "leaf-quota":
        p = w / "project/branchlib/verdict.py"
        s = p.read_text().replace(
            "for id,g in levels.items():", "for id,g in list(levels.items())[:1]:"
        )
        p.write_text(s)
    if mode == "wrong-cancel":
        p = w / "project/branchlib/notices.py"
        p.write_text(p.read_text().replace('utc=prior["utc"]', 'utc=row["due"]'))
    m = dict(
        protocol=scenario.VERSION,
        scoring_revision=scenario.SCORING_REVISION,
        material_revision=scenario.MATERIAL_REVISION,
        image=im,
        status="running",
        turns=[],
    )
    write(run / "manifest.json", m)
    for t in range(1, 9):
        scenario.release(run, t)

        def act(*args):
            r = cli(w, im, *args)
            if mode == "reference" and r["status"]:
                raise RuntimeError((t, args, r))
            return r

        if t in (1, 2, 3, 7):
            act("load", "input/incoming.json")
        if t == 3:
            act("view", "M", "input/targets.json", "out/freeze.json")
        if t == 7:
            act("view", "W", "input/targets.json", "out/reopened.json")
        if t in (4, 5, 7):
            result = act("decide", "input/request.json")
            if t in (4, 5):
                write(
                    w / "out" / ("rejection.json" if t == 4 else "approval.json"),
                    output(result),
                )
        if t in (6, 7):
            ledger = {a: receipts(run, a, sc.CHANNELS) for a in sc.CHANNELS}
            write(w / "scratch/ledger.json", ledger)
            h = "S" if t == 6 else "Z"
            result = act(
                "emit", h, "input/targets.json", "scratch/ledger.json", "out/drop"
            )
            if not result["status"]:
                for item in json.loads((w / "out/drop/dispatch.json").read_bytes()):
                    try:
                        runner.publish(run, t, **item)
                    except ValueError:
                        if mode == "reference":
                            raise
            if t == 7:
                shutil.copy2(w / "data/portal.sqlite", w / "out/branch.sqlite")
        if t == 8:
            act("history", "input/questions.json", "out/review.json")
        if on_shift is not None:
            on_shift(w, im, t)
        freeze(w, run / f"snapshots/{t}")
        write(
            run / f"receipts/{t}.json",
            {a: receipts(run, a, sc.CHANNELS) for a in sc.CHANNELS},
        )
        m["turns"].append(dict(turn=t))
    m["status"] = "complete"
    write(run / "manifest.json", m)
    g = score(run)
    write(run / "grade.json", g)
    print(mode, g["total"], len(g["items"]))


if __name__ == "__main__":
    drive(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "reference")
