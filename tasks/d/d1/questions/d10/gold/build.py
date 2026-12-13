"""Seal a D10 commission from scratch. Run with the repository on PYTHONPATH."""

import argparse
import json
from pathlib import Path
from tasks.creation import desk
from tasks.creation.run import prepare, play, finish
from tasks.d.d1 import blender_runtime as br
from tasks.d.d1.scenario import BREEDS, CAT_SLOTS, target

HERE = Path(__file__).resolve().parent


def require(label, r):
    if r["status"]:
        raise RuntimeError(f"{label} failed ({r['status']})\n{r['output'][-1600:]}")


def build(run, variant):
    m = prepare(
        run,
        "d2",
        dict(mode="progressive", case="d10", variant=variant, backend="b0", images=True, control="gold"),
        {"harness": "control", "authoring": "tasks/d/d1/questions/d10/gold/src/author.py"},
        resolve_image=True,
    )
    items = [dict(id=k, label=BREEDS[c.breed].label, seat=xy) for k, (c, xy) in CAT_SLOTS.items()]

    def act(i, prompt):
        print(f"{variant} W{i:02d}", flush=True)
        job = dict(steps=[i], items=items, lead=target(variant))
        require(
            i,
            br._run(
                m["image"],
                run / "work",
                HERE / "src/author.py",
                scene=br.NO_SCENE if i == 1 else br.SCENE,
                writable=br.WRITABLE,
                timeout=600,
                prefix="d10-author",
                args=[json.dumps(job)],
            ),
        )

    with desk.lock(run):
        report = finish(run, m, play(run, m, act))
        desk.verify(run, m)
    print(json.dumps(report, indent=2))
    if not report["valid"] or report["terminal_status"] != "complete" or not report["scope_complete"]:
        raise RuntimeError("Incomplete run")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--variant", choices=["A", "B"], default="A")
    a = p.parse_args()
    build(a.run.resolve(), a.variant)
