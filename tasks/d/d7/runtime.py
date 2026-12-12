"""Stage only the requested Blender program and its measurement library."""

import json
from pathlib import Path
from shutil import copyfile

from tasks.c1.runstate import mounted_temporary_directory
from tasks.creation import desk
from tasks.d.d1.blender_runtime import NO_SCENE, SCRIPTS, _run, artifact

SCENE = "scene/scene.blend"
ARCHIVE = "history/yukino_v1.blend"
WRITABLE = ("scene", "history", "exports", "previews", "notes", "scratch")
PROGRAMS = Path(__file__).with_name("blender")
VIEWS = {"neutral": 4, "POSE_CURTSY": 2}


def view_path(subject, view, resolution=1024):
    subdir = "" if resolution == 1024 else f"inspect-{resolution}/"
    return f"previews/{subdir}{subject}-{view:02d}.png"


def invoke(image, work, program, output, payload, *, scene=SCENE, writable=()):
    with mounted_temporary_directory(prefix="d15-script-") as folder:
        script = folder / program
        copyfile(PROGRAMS / program, script)
        if program in ("inspect_blend.py", "public.py"):
            copyfile(SCRIPTS / "inspect_blend.py", folder / "measure.py")
        return _run(
            image,
            work,
            script,
            scene=scene,
            output=output,
            prefix="d15-blender",
            writable=writable,
            args=(json.dumps(payload, allow_nan=False),),
        )


def probe(image, work, payload, *, scene=SCENE, public=False):
    if scene is not NO_SCENE:
        path = artifact(work, scene)
        if not path or path.stat().st_size > 128_000_000:
            return {"error": "Missing or oversized scene"}
    with mounted_temporary_directory(prefix="d15-output-") as out:
        result = invoke(
            image,
            work,
            "public.py" if public else "inspect_blend.py",
            out,
            payload,
            scene=scene,
        )
        path = artifact(out, "report.json")
        return measurement(path, result["status"])


def measurement(path, status):
    """Apply the same output validation to independent and host probes."""
    if status or not path or path.stat().st_size > 8_000_000:
        return {"error": "Blender could not read this submission"}
    try:
        data = desk.read(path)
        json.dumps(data, allow_nan=False)
        if isinstance(data, dict):
            return data
    except (ValueError, OSError, RecursionError):
        pass
    return {"error": "Invalid Blender measurement"}


def render(run, config, subject, views, resolution):
    work = run / "work"
    scene = artifact(work, SCENE)
    if not scene:
        return {"status": 1, "error": "Save scene/scene.blend first"}
    paths = []
    with mounted_temporary_directory(prefix="d15-render-") as out:
        result = invoke(
            config["image"],
            work,
            "render.py",
            out,
            dict(subject=subject, views=views, resolution=resolution),
        )
        if result["status"]:
            return {
                "status": 1,
                "error": "Unable to render the saved scene. Check camera, lights and subject.",
            }
        for view in views:
            rel = view_path(subject, view, resolution)
            target = work / rel
            source = artifact(out, target.name)
            if (
                not source
                or target.parent.is_symlink()
                or (work / "previews").is_symlink()
            ):
                raise ValueError("Invalid image path")
            target.parent.mkdir(exist_ok=True)
            if target.is_symlink() or target.exists() and not artifact(work, rel):
                raise ValueError("Invalid image destination")
            with mounted_temporary_directory(
                prefix="d15-image-", dir=target.parent
            ) as tmp:
                copyfile(source, tmp / "frame.png")
                (tmp / "frame.png").replace(target)
            if resolution in (256, 512, 1024):
                folder = (
                    run
                    / "receipts/renders"
                    / ("" if resolution == 1024 else str(resolution))
                )
                folder.mkdir(parents=True, exist_ok=True)
                desk.write(
                    folder / (target.stem + ".json"),
                    dict(
                        subject=subject,
                        view=view,
                        sha256=desk.file_digest(source),
                        scene_sha256=desk.file_digest(scene),
                        resolution=resolution,
                    ),
                )
            paths.append(rel)
    return {"status": 0, "paths": paths}
