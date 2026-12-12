"""Shared world-space projection and deterministic surface sampling (Blender)."""

import math

import bpy
import numpy as np
from mathutils import Vector

VIEWS = ("front", "back", "left", "right", "three_quarter", "face_closeup")
ANGLES = (0, 180, 90, -90, 45, 0)
SCALE = 1.8
CENTER = 0.78


def geometry(objects):
    deps = bpy.context.evaluated_depsgraph_get()
    verts, faces, offset = [], [], 0
    for obj in objects:
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        v = np.array([ev.matrix_world @ x.co for x in mesh.vertices], dtype=float)
        f = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype=int)
        ev.to_mesh_clear()
        if v.size and f.size:
            verts.append(v)
            faces.append(f + offset)
            offset += len(v)
    return np.concatenate(verts), np.concatenate(faces)


def camera(i, scene, collection):
    cam = bpy.data.cameras.new(VIEWS[i])
    obj = bpy.data.objects.new(cam.name, cam)
    collection.objects.link(obj)
    a = math.radians(ANGLES[i])
    target = Vector((0, 0, 1.406 if i == 5 else CENTER))
    obj.location = target + Vector((math.sin(a), -math.cos(a), 0)) * 4
    obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()
    cam.type = "PERSP" if i == 4 else "ORTHO"
    cam.lens = 76
    cam.ortho_scale = 0.39 if i == 5 else SCALE
    scene.camera = obj
    return obj


def render(scene, path, resolution=1024, samples=4):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.seed = 13
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(path)
    scene.render.use_stamp = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    bpy.ops.render.render(write_still=True)
