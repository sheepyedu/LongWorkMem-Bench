"""Replay a manual eight-window D07 submission through the repository desk."""

import argparse
import base64
from pathlib import Path

from tasks.creation import desk, live
from tasks.creation.grading import checkpoint
from tasks.creation.run import prepare, play, finish, end_after_error

SRC = Path(__file__).resolve().parent / "src"
SAVE = """
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'scene/scene.blend'),compress=True)
"""
STEPS = [
    "model()",
    "normalize()",
    "topology()",
    "refine()\ntopology()",
    "paint()",
    """rigging()
fit_data, _ = fit()
assert not fit_data['collisions']
assert min(fit_data['excursion_mm'].values())>5
(OUT/'notes/motion.json').write_text(json.dumps(fit_data,indent=2))
""",
    "studio()",
    "export()",
]


def source(*names):
    return "\n".join((SRC / (name + ".py")).read_text() for name in names) + "\n"


def build(run, prefix=None, start=8):
    config = dict(case="d07", mode="progressive", backend="b0", images=True)
    if prefix:
        config.update(mode="isolated-turn", start=start)
    m = prepare(run, "d1", config, dict(harness="manual"), prefix=prefix, resolve_image=True)

    def call(tool, **args):
        result = live.dispatch(run, m, tool, args)
        if result.get("status") or result.get("error"):
            raise RuntimeError(result)
        return result

    def make(index, prompt):
        print("W%02d" % index, prompt.splitlines()[0], flush=True)
        if index == 5:
            from src.post import panels

            for name, data in panels():
                b64 = base64.b64encode(data).decode()
                code = f"import base64, pathlib\npathlib.Path('assets/{name}.png').write_bytes(base64.b64decode('{b64}'))"
                call("execute_bpy", code=code, open_existing=False)
        listing = source("sculpt", "paint", "rig", "fit", "studio")
        code = listing + STEPS[index - 1] + "\n" + (SAVE if index < 8 else "")
        call("execute_bpy", code=code, open_existing=(index > 1))
        if index == 7:
            for i in range(8):
                print("  Cycles %02d" % i, flush=True)
                call("render_multiview", root="cat__root", resolution=1024, view=i)
        if index == 8:
            call(
                "execute_bpy",
                code=listing
                + """
report=verify_asset()
accept(report)
(OUT/'notes/roundtrip.json').write_text(json.dumps(report,indent=2))
""",
            )

    with desk.lock(run):
        try:
            outcome = play(run, m, make, on_seal=checkpoint)
        except (Exception, KeyboardInterrupt) as exc:
            end_after_error(run, m, exc)
            raise
        report = finish(run, m, outcome)
        print(report, flush=True)
        assert report["scope_complete"] if prefix else report["valid"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--prefix-run", type=Path)
    parser.add_argument("--start", type=int, choices=(6, 8), default=8)
    a = parser.parse_args()
    build(a.run.resolve(), a.prefix_run.resolve() if a.prefix_run else None, a.start)
