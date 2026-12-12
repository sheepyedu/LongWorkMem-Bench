"""Fixed framing, saved lighting. Never mount any grading script here."""

import bpy
import sys
import math
import json
from mathutils import Vector

job = json.loads(sys.argv[-1])
subject = job["subject"]
scene = bpy.context.scene
if subject != "neutral":
    rig = next(o for o in scene.objects if o.type == "ARMATURE")
    rig.animation_data_create().action = bpy.data.actions[subject]
    for keys in bpy.data.shape_keys:
        face = next(
            (
                a
                for a in bpy.data.actions
                if a.name.startswith(subject) and a.id_root == "KEY"
            ),
            None,
        )
        if face:
            keys.animation_data_create().action = face
    scene.frame_set(1)
cam = bpy.data.objects.new("Lens", bpy.data.cameras.new("Lens"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.clip_start = 0.001
center = Vector((0, 0, 0.8))
if not any(obj.type == "LIGHT" and not obj.hide_render for obj in scene.objects):
    light = bpy.data.lights.new("Preview key", "AREA")
    light.energy, light.size = 200, 2
    obj = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(obj)
    obj.location = Vector((1, -2, 3))
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 2
scene.cycles.seed = 17217
scene.cycles.use_denoising = False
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
    close = subject == "neutral" and i == 3
    angle = math.radians(([0, 180, 90, 180] if subject == "neutral" else [0, 40])[i])
    target = Vector((0, 0, 1.035)) if close else center
    cam.data.ortho_scale = 0.68 if close else 1.88
    cam.location = target + Vector((3 * math.sin(angle), -3 * math.cos(angle), 0.18))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"/output/{subject}-{i:02d}.png"
    bpy.ops.render.render(write_still=True)
