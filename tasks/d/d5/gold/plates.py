"""Studio stills and joint clearance checks on a read-only copy of the Blender scene."""

from pathlib import Path
import json
import sys
import bpy as b
from mathutils import Vector
from mathutils.bvhtree import BVHTree

output = Path(sys.argv[-1])
scene = b.context.scene
obj = b.data.objects
prefix = "char__root__"
rig = obj[prefix + "rig"]
face = obj[prefix + "head"].data.shape_keys
camera = scene.camera


def inspect():
    result = {}

    def tree(name):
        o = obj[prefix + name].evaluated_get(b.context.evaluated_depsgraph_get())
        v = [o.matrix_world @ x.co for x in o.data.vertices]
        f = [tuple(t.vertices) for t in o.data.loop_triangles]
        return BVHTree.FromPolygons(v, f, all_triangles=True)

    hair = tree("hair")
    for role in ["head", "eye_l", "eye_r", "body", "obi", "outfit_top"]:
        result["hair/" + role] = len(hair.overlap(tree(role)))
    result["tail/body"] = len(tree("tail").overlap(tree("body")))
    return result


def render(name, loc, target, width):
    camera.location = loc
    camera.rotation_euler = (
        (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    camera.data.ortho_scale = width
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.cycles.samples = 32
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.063
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.render.filepath = str(output / (name + ".png"))
    b.ops.render.render(write_still=True)


def plates():
    # A darker wisteria backdrop separates the pale hands from the paper tone.
    ramp = next(
        n.color_ramp for n in scene.world.node_tree.nodes if n.type == "VALTORGB"
    )
    ramp.elements[0].color = (0.265, 0.225, 0.39, 1)
    ramp.elements[1].color = (0.405, 0.355, 0.565, 1)
    ramp.elements.new(0.53).color = (0.68, 0.558, 0.645, 1)
    scene.view_settings.exposure -= 0.18
    scan = {"neutral": inspect()}
    render("portrait", (0.76, -4, 1.39), (0, -0.01, 1.291), 0.597)
    for key in ("blink", "smile", "mouth_a"):
        face.key_blocks[key].value = 1
        b.context.view_layer.update()
        render(key, (0, -4, 1.333), (0, 0, 1.333), 0.303)
        face.key_blocks[key].value = 0
    top = obj[prefix + "outfit_top"]
    top.hide_render = True
    obj[prefix + "obi"].hide_render = True
    render("underlayer", (0.45, -4, 1.28), (0, 0, 1.028), 1.14)
    top.hide_render = False
    obj[prefix + "obi"].hide_render = False
    render("obi", (-0.86, 4, 1.33), (0, 0.1, 0.966), 0.69)
    rig.animation_data_create().action = b.data.actions["POSE_SHOWCASE"]
    face.animation_data_create().action = b.data.actions["POSE_SHOWCASE_face"]
    scene.frame_set(1)
    scan["showcase"] = inspect()
    (output / "clearance.json").write_text(json.dumps(scan, indent=2))
    render("greeting", (-0.95, -4, 1.41), (-0.05, 0, 1.105), 1.03)
    render("full", (0.68, -4, 1.16), (-0.014, 0, 0.79), 1.736)


plates()
