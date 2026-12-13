"""Build Petit Four in the unmodified ten-window D12 Blender desk, then isolate W08."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from tasks.creation import desk, live, run
from tasks.d.d4 import runtime

HERE = Path(__file__).resolve().parent
FORM = "porcelain millinery bonbons"


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n")


def source(parts, call):
    return (
        "\n".join((HERE / "src" / (name + ".py")).read_text() for name in ("clay " + parts).split())
        + "\n"
        + call
        + "\n"
    )


def commission(folder, prefix=None):
    config = dict(case="d12", mode="progressive", variant="single", images=True)
    if prefix:
        config.update(mode="isolated-turn", start=8)
    m = run.prepare(
        folder,
        "d4",
        config,
        dict(harness="gold", provider=None, model=None, effort=None),
        prefix=prefix,
        resolve_image=True,
    )
    work = folder / "work"

    def tool(name, **args):
        result = live.dispatch(folder, m, name, args)
        if result.get("error") or result.get("status", 0):
            raise RuntimeError(str(result)[-1400:])
        return result

    def edit(parts, call, reset=False):
        return tool("execute_bpy", code=source(parts, call), open_existing=not reset)

    def act(w, prompt):
        print(folder.name, "W%02d" % w, flush=True)
        if w in (1, 2, 3, 5):
            ids = {1: [1], 2: [2, 3], 3: [4, 5], 5: [6]}[w]
            cmd = (["start()"] if w == 1 else []) + [f"make({i})" for i in ids] + ["save()"]
            edit(FORM + (" studio" if w == 1 else ""), "\n".join(cmd), reset=w == 1)
            for i in ids:
                info = tool("inspect_mesh_stats", root=f"FIG-{i:02d}")
                if not info.get("parts") or info["triangles"] > 3500:
                    raise ValueError("Check authored meshes")
        elif w == 4:
            edit("accept", "sign()")
            assert digest(work / runtime.ARCHIVE) == digest(work / runtime.SCENE)
        elif w == 6:
            edit("accept", "glaze()")
            for i in (1, 3, 6):
                tool("inspect_mesh_stats", root=f"FIG-{i:02d}")
        elif w == 7:
            edit("articulation", "promote()")
            tool("get_scene_hierarchy")
        elif w == 8:
            edit("articulation", "withdraw()")
            tool("inspect_mesh_stats", root="FIG-03")
        elif w == 9:
            edit(
                "studio accept",
                """inspect_roster(6)
s=bpy.context.scene
s.render.engine='CYCLES'
camera(s.camera,(0,.15,.103),.90,4,39)
s.render.resolution_x=s.render.resolution_y=1280
save()""",
            )
            sha = digest(work / runtime.SCENE)
            for subject, n in runtime.VIEWS.items():
                for view in range(n):
                    print("Cycles", subject, view, flush=True)
                    tool("render_multiview", subject=subject, view=view, resolution=256)
                    preview = tool("read_preview", subject=subject, view=view)
                    if preview.get("type") != "image" or preview.get("mimeType") != "image/png":
                        raise ValueError("Missing inspection frame")
                    tool("render_multiview", subject=subject, view=view, resolution=1024)
                    path = work / runtime.view_path(subject, view)
                    receipt = desk.read(folder / "receipts/renders" / (path.stem + ".json"))
                    assert desk.file_digest(path) == receipt["sha256"]
                    assert receipt["scene"] == "sha256:" + sha
        elif w == 10:
            sha = digest(work / runtime.SCENE)
            edit("transfer", "export_series()")
            edit("transfer", "reload_all()")
            assert digest(work / runtime.SCENE) == sha
        else:
            raise ValueError(w)
        return dict(builder="d12-gold", order_digest=desk.digest(prompt.encode()))

    with desk.lock(folder):
        try:
            outcome = run.play(folder, m, act)
        except (Exception, KeyboardInterrupt) as exc:
            run.end_after_error(folder, m, exc)
            raise
        report = run.finish(folder, m, outcome)
    desk.verify(folder, m)
    print(folder.name, report["terminal_status"], report["observed_points"], flush=True)
    log = desk.read(folder / "audit.json")["integrity"]
    assert not log["faults"] and not log["private_marker_requests"]
    assert report["terminal_status"] == "complete" and report["scope_complete"]
    assert m["targets"] == ([8] if prefix else list(range(1, 11))) and (prefix or report["valid"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--only", choices=["long", "short"])
    args = parser.parse_args()
    out = args.base.resolve()
    out.mkdir(exist_ok=True, parents=True)
    long = out / "d12-long"
    if args.only != "short":
        commission(long)
    if args.only != "long":
        commission(out / "d12-short", long)
