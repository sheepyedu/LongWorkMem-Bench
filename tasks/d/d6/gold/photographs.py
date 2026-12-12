"""Render the exhibition plates from the sealed .blend, without resaving it."""

from math import cos, radians, sin
from pathlib import Path

# Action, azimuth, field width, target (m), elevation from the horizontal.
PLATES = {
    "hero-00": ("HERO", -16, 1.436, (-0.072, 0.092, 0.582), 0.112),
    "hero-01": ("HERO", 26, 1.421, (-0.064, 0.114, 0.581), 0.174),
    "portrait": ("HERO", 5, 0.788, (0.006, 0.01, 0.85), 0.052),
    "sweep": ("TAIL_SWEEP", 130, 1.48, (-0.092, 0.15, 0.57), 0.22),
    "neutral-00": ("NEUTRAL", 0, 1.408, (-0.071, 0, 0.585), 0.075),
    "neutral-01": ("NEUTRAL", 90, 1.445, (0, 0.205, 0.576), 0.126),
    "neutral-02": ("NEUTRAL", 180, 1.443, (-0.067, 0.05, 0.573), 0.102),
    "neutral-03": ("NEUTRAL", -49, 1.446, (-0.089, 0.151, 0.589), 0.092),
}


def photograph(name):
    import bpy
    from mathutils import Vector

    action, angle, width, center, pitch = PLATES[name]
    scene = bpy.context.scene
    camera = scene.camera
    rig = bpy.data.objects["kiki__root__rig"]
    rig.animation_data.action = bpy.data.actions["POSE_" + action]
    scene.frame_set(1)
    azimuth = radians(angle)
    offset = Vector((sin(azimuth), -cos(azimuth), pitch))
    camera.data.type = "ORTHO"
    camera.data.clip_start = 0.001
    camera.data.ortho_scale = width
    camera.location = Vector(center) + offset * 1.45
    camera.rotation_euler = (-offset).to_track_quat("-Z", "Y").to_euler()
    scene.cycles.device = "CPU"
    scene.cycles.seed = 17217
    scene.render.filepath = "/output/" + name + ".png"
    bpy.ops.render.render(write_still=True)


def render(directory, jobs=2, plates=()):
    from concurrent.futures import ThreadPoolExecutor
    from shutil import copyfile
    from tasks.c1.runstate import mounted_temporary_directory
    from tasks.creation import desk
    from tasks.d.d1.blender_runtime import _run
    from tasks.d.d6.runtime import SCENE

    run = directory / "d14-long"
    manifest = desk.load(run, "d6")
    desk.verify(run, manifest)
    sealed = run / "snapshots/8"
    out = directory / "d14-showcase"
    out.mkdir(exist_ok=True)
    if desk.file_digest(sealed / SCENE) != desk.file_digest(run / "snapshots/7" / SCENE):
        raise RuntimeError("Scene changed since photography")

    def take(name):
        with mounted_temporary_directory(prefix="d14-plate-") as folder:
            script = folder / "photographs.py"
            copyfile(Path(__file__), script)
            response = _run(
                manifest["image"], sealed, script, args=(name,), output=out, timeout=900, prefix="d14-plate"
            )
            if response["status"] or not (out / (name + ".png")).is_file():
                raise RuntimeError(response["output"][-1100:])
            print("Finished", name, flush=True)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(take, plates or PLATES))
    desk.verify(run, manifest)


if __name__ == "__main__":
    import sys

    if "--" in sys.argv and Path(__file__).parent == Path("/scripts"):
        photograph(sys.argv[-1])
    else:
        import argparse

        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("output", type=Path, help="Existing build directory")
        parser.add_argument("--jobs", type=int, default=2)
        parser.add_argument("--plates", nargs="+", choices=PLATES)
        args = parser.parse_args()
        render(args.output.resolve(), args.jobs, args.plates)
