"""Render a photograph from one of the named cameras without saving the scene."""

import sys, json, bpy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

job = json.loads(sys.argv[-1])
if job.get("design"):
    from postoffice import setup

    setup()
sc = bpy.context.scene
sc.frame_set(job.get("frame", 1))
sc.camera = bpy.data.objects[job["camera"]]
sc.cycles.samples = job["samples"]
sc.render.resolution_x = job["width"]
sc.render.resolution_y = job["height"]
sc.render.filepath = "/output/" + job["camera"].lower() + ".png"
bpy.ops.render.render(write_still=True)
