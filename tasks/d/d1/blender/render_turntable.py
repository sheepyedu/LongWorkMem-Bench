"""Regenerate turntable evidence without relying on a submitted camera or lighting."""

import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def render_turntable(root_name, output, resolution=1024, samples=16, view=None):
    scene = bpy.context.scene
    root = scene.objects.get(root_name) if root_name else None
    if root_name and root is None:
        raise ValueError("Unknown cat root")
    members = {root, *root.children_recursive} if root else set(scene.objects)
    shapes = [obj for obj in members if obj.type == "MESH" and not obj.hide_render]
    if not shapes:
        raise ValueError("No visible mesh to render")
    graph = bpy.context.evaluated_depsgraph_get()
    vertices = [list(obj.matrix_world @ Vector(corner)) for original in shapes
                for obj in [original.evaluated_get(graph)] for corner in obj.bound_box]
    minimum = Vector([min(point[i] for point in vertices) for i in range(3)])
    maximum = Vector([max(point[i] for point in vertices) for i in range(3)])
    center = (minimum + maximum) / 2
    diameter = (maximum - minimum).length

    for obj in scene.objects:
        if obj not in members or obj.type == "LIGHT":
            obj.hide_render = True
    for collection in scene.collection.children_recursive:
        if not collection.hide_render:
            continue
        if any(obj in members for obj in collection.all_objects):
            collection.hide_render = False

    rig = bpy.data.collections.new("Host Turntable")
    scene.collection.children.link(rig)
    lens = bpy.data.cameras.new("Host Orthographic Camera")
    camera = bpy.data.objects.new(lens.name, lens)
    rig.objects.link(camera)
    scene.camera = camera
    lens.type = "ORTHO"
    lens.ortho_scale = max(diameter * 1.12, .1)

    def light(name, offset, power, size, color):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = power * diameter * diameter
        data.shape = "DISK"
        data.size = size * diameter
        data.color = color
        obj = bpy.data.objects.new(name, data)
        rig.objects.link(obj)
        obj.location = center + Vector(offset) * diameter
        point_at(obj, center)

    light("Host Key", (-1.3, -1.6, 2.1), 330, 2.0, (1, .91, .82))
    light("Host Fill", (1.6, -.7, .9), 180, 1.6, (.79, .88, 1))
    light("Host Rim", (.3, 1.3, 1.65), 310, 1.1, (1, .96, .9))

    world = bpy.data.worlds.new("Host Neutral World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (.42, .42, .42, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = .28
    scene.world = world
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.seed = 17217
    scene.cycles.use_denoising = True
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.use_border = False
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1

    for i in range(8) if view is None else (view,):
        angle = i * math.tau / 8
        camera.location = center + Vector((math.sin(angle) * 2, -math.cos(angle) * 2, .46)) * diameter
        point_at(camera, center)
        scene.render.filepath = str(output / f"view-{i:02d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    settings = json.loads(sys.argv[sys.argv.index("--") + 1])
    render_turntable(settings.get("root"), Path("/output"), settings.get("resolution", 1024),
                     settings.get("samples", 16), settings.get("view"))
