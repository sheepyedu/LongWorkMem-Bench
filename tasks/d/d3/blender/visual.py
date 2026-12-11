"""Standard CPU turntable views for the lamp's work and storage states."""

from math import cos, pi, sin
from pathlib import Path

import bpy
from mathutils import Vector

from assembly import choose_pose, lamp, pack_pose, signature


def point_at(obj, point):
    obj.rotation_euler = (point-obj.location).to_track_quat("-Z", "Y").to_euler()


def render(action, resolution, views, destination):
    root, rig, parts = lamp()
    if root is None or not choose_pose(rig, action):
        raise ValueError("Save an armature with the requested Action first")
    pose, _ = pack_pose(rig, parts, public=True)
    if pose.get("bounds") is None:
        raise ValueError("The requested Action contains no lamp geometry")
    low, high = map(Vector, pose["bounds"])
    center = (low+high)/2
    width = max((high-low).length, .1)
    scene = bpy.context.scene
    visible = set(parts.values()) - {parts.get("prop_plaque")}
    for obj in scene.objects:
        if obj not in visible:
            obj.hide_render = True
    world = bpy.data.worlds.new("Standard Lamp Studio")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (.38, .38, .38, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = .40
    scene.world = world
    lens = bpy.data.cameras.new("Standard Lens")
    lens.type = "ORTHO"
    lens.ortho_scale = width * 1.16
    camera = bpy.data.objects.new("Standard Camera", lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    for name, offset, strength, size in (
        ("key", (-1.3, -1.6, 2), 410, 1.5),
        ("fill", (1.5, -.5, 1), 230, 2),
        ("rim", (.8, 1.1, 1.6), 350, 1.3),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = strength*width*width
        data.size = size*width
        light = bpy.data.objects.new(name, data)
        scene.collection.objects.link(light)
        light.location = center + width*Vector(offset)
        point_at(light, center)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.seed = 17217
    scene.cycles.use_denoising = True
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.render.use_compositing = scene.render.use_sequencer = scene.render.use_border = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    label = "work" if action == "POSE_WORK" else "storage"
    for view in views:
        angle = view * (pi/2 if label == "work" else pi/4)
        camera.location = center + width*Vector((2*sin(angle), -2*cos(angle), .55))
        point_at(camera, center)
        scene.render.filepath = str(Path(destination) / f"{label}-{view:02d}.png")
        bpy.ops.render.render(write_still=True)
    lamp_pose = pose | {"parts": {name: part for name, part in pose["parts"].items() if name != "prop_plaque"}}
    return signature(lamp_pose)
