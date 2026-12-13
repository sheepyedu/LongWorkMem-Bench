"""High-sample exhibition plates, distinct from the immutable official receipts."""

from pathlib import Path
import sys
import json

sys.path.insert(0, str(Path(__file__).parent))
from math import cos, radians, sin
import bpy
from form import V, obj
from finish import aim, crystal, studio


def photograph(job):
    sc = bpy.context.scene
    if not sc.camera:
        sc = studio()
    cam = sc.camera
    if job.get("ballroom"):
        crystal()
    if job.get("pose"):
        rig = obj("rig")
        rig.animation_data_create().action = bpy.data.actions["POSE_CURTSY"]
        obj("head").data.shape_keys.animation_data_create().action = bpy.data.actions[
            "POSE_CURTSY • face"
        ]
        sc.frame_set(1)
    if job.get("expression"):
        obj("head").data.shape_keys.key_blocks[job["expression"]].value = 1
    sc.render.resolution_x = sc.render.resolution_y = job.get("size", 1024)
    sc.cycles.samples = job.get("samples", 128)
    sc.cycles.adaptive_min_samples = min(24, sc.cycles.samples)
    sc.cycles.adaptive_threshold = 0.012
    sc.cycles.use_denoising = True
    for spec in job["views"]:
        name, az, el, height, scale = spec
        a, b = map(radians, (az, el))
        target = V((0, 0, height))
        cam.location = target + V(
            (4 * sin(a) * cos(b), -4 * cos(a) * cos(b), 4 * sin(b))
        )
        cam.data.ortho_scale = scale
        aim(cam, target)
        sc.render.filepath = "/output/" + name + ".png"
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    photograph(json.loads(sys.argv[-1]))
