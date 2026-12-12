"""Standard angles with the participant's visible studio lighting."""

import json
import math
import sys

import bpy
from mathutils import Vector

job = json.loads(sys.argv[-1])
scene = bpy.context.scene
subject = job["subject"]
display = subject != "neutral"
if display:
    rig = next(o for o in scene.objects if o.type == "ARMATURE")
    rig.animation_data_create().action = bpy.data.actions[subject]
    scene.frame_set(1)
center = Vector((0, 0, 0.785))
cam = bpy.data.objects.new("Product camera", bpy.data.cameras.new("Product lens"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 1.82
cam.data.clip_start = 0.001
if not any(obj.type == "LIGHT" and not obj.hide_render for obj in scene.objects):
    light = bpy.data.lights.new("Preview key", "AREA")
    light.energy, light.size = 140, 2
    obj = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(obj)
    obj.location = center + Vector((0.3, -0.6, 0.7))
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 4
scene.cycles.seed = 17217
scene.cycles.use_denoising = False
scene.cycles.use_animated_seed = False
scene.cycles.max_bounces = 3
scene.render.resolution_percentage = 100
scene.render.resolution_x = scene.render.resolution_y = job["resolution"]
scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.film_transparent = False
scene.render.use_border = scene.render.use_compositing = scene.render.use_sequencer = (
    False
)
scene.render.use_multiview = False
scene.render.use_stamp = False
for i in job["views"]:
    angle = math.radians(([0, 38] if display else [0, 180, 90, -90])[i])
    cam.location = center + Vector(
        (4 * math.sin(angle), -4 * math.cos(angle), 0.32 if display else 0)
    )
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"/output/{subject}-{i:02d}.png"
    bpy.ops.render.render(write_still=True)
