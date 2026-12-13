import json
import math
import sys
import bpy
from mathutils import Vector

job = json.loads(sys.argv[-1])
scene = bpy.context.scene
subject = job["subject"]
pose = subject == "pose"
scene.frame_set(24 if pose else 1)
center = Vector((0, 0, 0.76))
cam = bpy.data.objects.new("Turnaround", bpy.data.cameras.new("Orthographic"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = 1.95
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 4
scene.cycles.seed = 17217
scene.cycles.use_denoising = False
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
    angle = (i - 0.5 if pose else i) * math.radians(60 if pose else 90)
    cam.location = center + Vector((3 * math.sin(angle), -3 * math.cos(angle), 0.12 if pose else 0))
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"/output/{subject}-{i:02d}.png"
    bpy.ops.render.render(write_still=True)
