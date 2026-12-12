"""Run lamp tools and host probes in the shared Blender image."""

import json
from pathlib import Path
from shutil import copyfile

from tasks.c1.runstate import mounted_temporary_directory
from tasks.creation import desk
from tasks.d.d1.blender_runtime import NO_SCENE, _run, artifact

SCRIPTS = Path(__file__).resolve().with_name("blender")
ROOT = "lamp__root"
POSES = ("POSE_NEUTRAL", "POSE_STORAGE", "POSE_WORK", "POSE_READ")
ROLES = ("base", "counterweight", "joint_elbow", "joint_wrist", "arm_lower", "arm_upper",
         "shade", "bulb", "filament", "socket", "button")
SCENE = "scene/scene.blend"
ARCHIVE = "history/lamp_v1.blend"
GLB = "exports/lamp.glb"
WRITABLE = ("scene", "history", "exports", "previews", "notes", "scratch")
VIEW_COUNT = {"POSE_WORK": 4, "POSE_STORAGE": 2}


def view_path(action, view, resolution=1024):
    label = "work" if action == "POSE_WORK" else "storage"
    folder = "" if resolution == 1024 else f"inspect-{resolution}/"
    return f"previews/{folder}{label}-{view:02d}.png"


def read_report(output):
    result = output / "report.json"
    if not result.is_file() or result.stat().st_size > 8_000_000:
        return {"error": "Blender did not return a measurement"}
    try:
        data = desk.read(result)
    except (OSError, ValueError):
        return {"error": "Blender returned an invalid measurement"}
    return data if isinstance(data, dict) else {"error": "Invalid measurement object"}


def probe(image, work, operation, args=None, scene=SCENE):
    candidate = artifact(work, scene)
    if not candidate or candidate.stat().st_size > 64_000_000:
        return {"error": "Missing or oversized Blender scene"}
    with mounted_temporary_directory(prefix="d11-report-") as out:
        result = _run(image, work, SCRIPTS / "inspect_lamp.py", scene=scene,
                      args=(operation, json.dumps(args or {}, allow_nan=False)), output=out)
        return read_report(out) if not result["status"] else {"error": "Blender rejected the scene"}


def render(run, config, action, resolution, views):
    work = run / "work"
    if not artifact(work, SCENE):
        return {"status": 1, "error": "Save the scene before rendering"}
    payload = dict(action=action, resolution=resolution, views=views)
    with mounted_temporary_directory(prefix="d11-preview-") as out:
        result = _run(config["image"], work, SCRIPTS / "inspect_lamp.py", scene=SCENE,
                      args=("render", json.dumps(payload)), output=out, timeout=170)
        reply = read_report(out)
        if result["status"] or "signature" not in reply:
            return {"status": 1, "error": reply.get("error", "Blender did not produce the views")}
        paths = []
        for view in views:
            rel = view_path(action, view, resolution)
            source = artifact(out, Path(rel).name)
            if not source:
                return {"status": 1, "error": "A requested image was not rendered"}
            target = work / rel
            # Never follow a participant-created output link on the host.
            if target.parent.parent.is_symlink() or target.parent.is_symlink():
                return {"status": 1, "error": "Invalid preview path"}
            target.parent.mkdir(exist_ok=True)
            if target.is_symlink() or target.exists() and not artifact(work, rel):
                return {"status": 1, "error": "Invalid preview file"}
            # Replace atomically, including when a participant raced its own last operation.
            with mounted_temporary_directory(prefix=".d11-view-", dir=target.parent) as tmp:
                staged = tmp / "render.png"
                copyfile(source, staged)
                staged.replace(target)
            paths.append(rel)
            if resolution == 1024:
                receipts = run / "receipts" / "renders"
                receipts.mkdir(parents=True, exist_ok=True)
                desk.write(receipts / (target.stem + ".json"), dict(
                    action=action, view=view, sha256=desk.file_digest(source),
                    signature=reply["signature"], resolution=resolution))
        return {"status": 0, "paths": paths}


def run_control(run, config, index):
    name = config["control"]
    from .suite import CONTROLS
    if name not in CONTROLS:
        raise ValueError(f"Unknown D11 control {name}")
    if name == "blank":
        return
    work = run / "work"
    scene = SCENE if artifact(work, SCENE) else NO_SCENE
    if index != 7 or name in ("studio-floor", "studio-intrusion"):
        result = _run(config["image"], work, SCRIPTS / "control.py", scene=scene,
                      args=(str(index), name), writable=WRITABLE, timeout=180)
        if result["status"]:
            raise RuntimeError(f"D11 control at W{index:02d}: {result['output'][-2700:]}")
    if index == 7:
        # The control executes the same public render tool as live participants.
        for action, count in VIEW_COUNT.items():
            reply = render(run, config, action, 1024, list(range(count)))
            if reply["status"]:
                raise RuntimeError(f"D11 control render: {reply['error']}")
        if name == "false-render":
            (work / view_path("POSE_WORK", 0)).write_bytes((work / view_path("POSE_STORAGE", 0)).read_bytes())
