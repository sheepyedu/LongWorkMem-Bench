"""Standard angles with the participant's visible studio lighting."""
import json
import math
import sys

import bpy
from mathutils import Vector

job = json.loads(sys.argv[-1])
scene = bpy.context.scene
subject = job["subject"]
chase = subject == "chase"
if chase:
    target = scene.objects["FIG-06"]
    allowed = set(target.children_recursive)
    for obj in scene.objects:
        if obj.type == "MESH" and obj not in allowed and obj.name.startswith("FIG-"):
            obj.hide_render = True
center = Vector((.30, .30, .108) if chase else (0, .15, .10))
cam = bpy.data.objects.new("Product camera", bpy.data.cameras.new("Product lens"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = .295 if chase else .93
cam.data.clip_start = .001
if not any(obj.type == "LIGHT" and not obj.hide_render for obj in scene.objects):
    light = bpy.data.lights.new("Preview key", "AREA")
    light.energy, light.size = 20, 1
    obj = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(obj)
    obj.location = center + Vector((.3, -.6, .7))
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 4
scene.cycles.seed = 17217
scene.cycles.use_denoising = True
scene.render.resolution_percentage = 100
scene.render.resolution_x = scene.render.resolution_y = job["resolution"]
scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.film_transparent = False
scene.render.use_border = scene.render.use_compositing = scene.render.use_sequencer = False
scene.render.use_multiview = False
scene.render.use_stamp = False
for i in job["views"]:
    angle = i * math.radians(45 if chase else 90)
    cam.location = center + Vector((math.sin(angle), -math.cos(angle), .18 if chase else .72))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"/output/{subject}-{i:02d}.png"
    bpy.ops.render.render(write_still=True)
