"""Run the eight public D06 tickets and repeat delivery from the exact W07 seal."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from tasks.creation import desk, live, run

HERE = Path(__file__).resolve().parent
SCULPT = "coat face furniture"
ROOT = "cat__root"


def source(modules, code):
    files = [HERE / "src" / (m + ".py") for m in ("mesh " + modules).split()]
    return "\n".join(p.read_text() for p in files) + "\n" + code + "\n"


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def make_run(folder, prefix=None):
    config = dict(mode="progressive", case="d06", variant="A", backend="b0", images=True)
    if prefix:
        config.update(mode="isolated-turn", start=8)
    manifest = run.prepare(
        folder,
        "d1",
        config,
        dict(harness="gold", model=None, provider=None),
        prefix=prefix,
        resolve_image=True,
    )
    work = folder / "work"

    def tool(name, **params):
        result = live.dispatch(folder, manifest, name, params)
        if result.get("status", 0) or result.get("error"):
            raise RuntimeError(str(result)[-1600:])
        return result

    def edit(modules, code, *, fresh=False):
        return tool("execute_bpy", code=source(modules, code), open_existing=not fresh)

    def release(index, prompt):
        print(folder.name, f"W{index:02d}", flush=True)
        if index == 1:
            edit(SCULPT, "model(False)", fresh=True)
            tool("get_scene_hierarchy")
        elif index == 2:
            edit(
                "",
                """
root=bpy.data.objects[ROOT]
root.matrix_world=Matrix.Identity(4)
bpy.context.view_layer.update()
assert bpy.context.scene.unit_settings.system=='METRIC'
def points(label):
    o=bpy.data.objects[N+label]
    return [o.matrix_world@v.co for v in o.data.vertices]
floor=max(p.z for p in points('support'))
for foot in ('fl','fr','bl','br'):
    assert abs(min(v.z for v in points('paw_'+foot))-floor)<.00001
body,head=points('body'),points('head')
assert min(p.y for p in head)<min(p.y for p in body)
assert .35<=max(p.z for p in body)-floor<=.42
assert .52<=max(p.y for p in body)-min(p.y for p in head)<=.76
save()""",
            )
            tool("inspect_mesh_stats", root=ROOT)
        elif index == 3:
            edit("", "assert topology()<=8000\nsave()")
        elif index == 4:
            edit(
                SCULPT,
                """import shutil
model(True)
assert topology()<=8000
shutil.copyfile(SCENE, '/workspace/history/ash_v1.blend')""",
            )
            tool("inspect_mesh_stats", root=ROOT)
        elif index == 5:
            edit("face finish", "paint()\nsave()")
            tool("inspect_mesh_stats", root=ROOT)
        elif index == 6:
            edit("coat rig", "rigging()\nsave()")
            tool("get_scene_hierarchy")
        elif index == 7:
            edit("studio", "studio()\nsave()")
            # D1's read_preview reads 256 px inspection frames only. Gold runs
            # receive a path. Sign the separate full-size originals on disk.
            receipts = {}
            scene = digest(work / "scene/scene.blend")
            for view in range(8):
                name = f"view-{view:02d}.png"
                print("Cycles", name, flush=True)
                tool("render_multiview", root=ROOT, resolution=256, view=view)
                preview = tool("read_preview", view=view)
                small = work / "previews" / "inspect-256" / name
                if work / preview["path"] != small:
                    raise RuntimeError(preview)
                tool("render_multiview", root=ROOT, resolution=1024, view=view)
                receipts[name] = dict(
                    png=digest(work / "previews" / name), preview=digest(small), scene=scene
                )
            save(folder / "d06-frames.json", receipts)
        elif index == 8:
            before = digest(work / "scene/scene.blend")
            edit("handoff", "export_cat()")
            edit("handoff", "reopen()")
            assert digest(work / "scene/scene.blend") == before
        else:
            raise ValueError(index)
        return dict(builder="d06-gold", order_digest=desk.digest(prompt.encode()))

    with desk.lock(folder):
        try:
            outcome = run.play(folder, manifest, release)
        except (Exception, KeyboardInterrupt) as exc:
            run.end_after_error(folder, manifest, exc)
            raise
        report = run.finish(folder, manifest, outcome)
    desk.verify(folder, manifest)
    print(folder.name, report["terminal_status"], report["observed_points"], flush=True)
    audit = desk.read(folder / "audit.json")["integrity"]
    if (
        report["terminal_status"] != "complete"
        or not report["scope_complete"]
        or audit["faults"]
        or audit["private_marker_requests"]
        or manifest["targets"] != ([8] if prefix else list(range(1, 9)))
        or (not prefix and not report["valid"])
    ):
        raise RuntimeError("Check the D06 audit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--only", choices=["long", "short"])
    args = parser.parse_args()
    base = args.destination.resolve()
    base.mkdir(parents=True, exist_ok=True)
    long = base / "d06-long"
    if args.only != "short":
        make_run(long)
    if args.only != "long":
        make_run(base / "d06-short", long)


if __name__ == "__main__":
    main()
