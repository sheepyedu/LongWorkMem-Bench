"""Render the display plates separately, never changing the signed previews."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.d.d1 import blender_runtime as runtime

PLATES = {
    "night-mail": (1, (0.51, -1.51, 0.612), (-0.020, -0.03, 0.221), 74),
    "listening": (25, (0.30, -1.43, 0.525), (-0.024, -0.041, 0.23), 72),
    "portrait": (1, (-0.152, -1.00, 0.48), (0, -0.165, 0.379), 77),
    "profile": (1, (1.65, -0.27, 0.85), (0, 0, 0.217), 74),
    "return-address": (1, (-0.71, 1.52, 0.794), (-0.004, 0.008, 0.207), 74),
    "overhead": (1, (-0.42, -0.82, 1.75), (-0.018, 0, 0.151), 74),
    "front": (1, (0, -1.57, 0.539), (-0.017, -0.012, 0.225), 76),
    "unboxed": (1, (0.52, -1.24, 0.464), (0.042, -0.047, 0.228), 72),
}
PLATES["glb"] = PLATES["unboxed"]


def render(work, folder, name, image):
    frame, pos, aim, lens = PLATES[name]
    setup = ""
    if name == "glb":
        from build import source as scripts

        setup = (
            scripts("sculpt", "paint", "studio")
            + """
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath='/workspace/exports/cat.glb',disable_bone_shape=True)
studio()
"""
        )
    source = (
        setup
        + f"""
import bpy
from mathutils import Vector
s=bpy.context.scene
s.frame_set({frame})
s.camera.location={pos}
s.camera.data.lens={lens}
s.camera.rotation_euler=(Vector({aim})-s.camera.location).to_track_quat('-Z','Y').to_euler()
s.cycles.samples=64
s.cycles.adaptive_threshold=.023
if {name == "unboxed"}:
    for obj in s.objects:
        if obj.name.startswith('cat__root__support'):
            obj.hide_render=True
s.render.filepath='/output/{name}.png'
bpy.ops.render.render(write_still=True)
"""
    )
    with TemporaryDirectory(prefix="d07-print-") as tmp:
        script = Path(tmp) / "print.py"
        script.write_text(source)
        result = runtime._run(image, work, script, output=folder, timeout=650, prefix="d07-print")
        if result["status"]:
            raise RuntimeError(result["output"][-1000:])
        print(name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--image", default=runtime.IMAGE)
    parser.add_argument("--plate", action="append", choices=PLATES)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    args.dest.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(lambda n: render(args.workspace, args.dest, n, args.image), args.plate or PLATES))
