"""Render the display plates separately, never changing the signed previews."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json
import subprocess
import fcntl

from tasks.d.d1 import blender_runtime as runtime

PLATES = {
    "nightwatch": (1, (0.60, -1.57, 0.515), (0.007, 0, 0.26), 66, True),
    "acquired": (31, (-0.32, -1.65, 0.51), (0.009, 0, 0.26), 66, True),
    "portrait": (1, (0.20, -1.04, 0.475), (0, -0.108, 0.401), 85, False),
    "profile": (1, (1.63, -0.32, 0.67), (0, 0.0, 0.211), 70, False),
    "back": (1, (-0.84, 1.53, 0.654), (0.003, 0, 0.265), 65, True),
    "overhead": (1, (0.41, -0.88, 1.81), (0.016, 0, 0.052), 80, False),
    "front": (1, (0, -1.73, 0.433), (0.0, 0.0, 0.253), 68, True),
    "neutral": (1, (-0.52, -1.34, 0.517), (0.03, -0.047, 0.265), 72, False),
}
PLATES["glb"] = PLATES["neutral"]


def render(work, folder, name, image):
    from build import source as scripts

    frame, pos, aim, lens, meridian = PLATES[name]
    setup = scripts("sculpt", "paint", "studio")
    if name == "glb":
        setup += """
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath='/workspace/exports/cat.glb',disable_bone_shape=True)
studio()
"""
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
frame_gate({meridian})
s.render.filepath='/output/{name}.png'
bpy.ops.render.render(write_still=True)
"""
    )
    # The independent GLB plate can render concurrently with the gallery.
    # Coordinate duplicate requests by input, camera script, image ID and output hash.
    asset = work / ("exports/cat.glb" if name == "glb" else "scene/scene.blend")
    picture = folder / (name + ".png")
    receipt = folder / ("." + name + ".json")
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True
    ).strip()
    request = dict(
        image=image_id,
        asset=sha256(asset.read_bytes()).hexdigest(),
        script=sha256(source.encode()).hexdigest(),
    )
    with receipt.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lock.seek(0)
        if picture.exists() and lock.read() == json.dumps(
            [request, sha256(picture.read_bytes()).hexdigest()]
        ):
            print(name, "verified", flush=True)
            return
        with TemporaryDirectory(prefix="d09-print-") as tmp:
            script = Path(tmp) / "print.py"
            script.write_text(source)
            scene = runtime.NO_SCENE if name == "glb" else runtime.SCENE
            result = runtime._run(
                image_id, work, script, scene=scene, output=folder, timeout=1200, prefix="d09-print"
            )
            if result["status"]:
                raise RuntimeError(result["output"][-1000:])
        lock.truncate(0)
        lock.write(json.dumps([request, sha256(picture.read_bytes()).hexdigest()]))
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
