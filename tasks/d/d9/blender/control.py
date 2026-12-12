"""Private geometric calibration fixture. Only staged for control submissions."""

import hashlib
import math
import json
from pathlib import Path
import sys
import bpy

job = json.loads(sys.argv[-1])
w = job["w"]
miss = job["name"] == "forgot-2d-revision-in-3d"
drift = job["name"] == "color-drift-2d-3d"
palette = job["palette"]
root = "redhood__root"
scene = bpy.context.scene
manifest = Path("exports/pipeline_manifest.json")
features = [] if miss else [root + "__" + k for k in ["hood_ears", "brooch"]]


def blob(role, pieces):
    items = []
    for pos, scale, shade in pieces:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, location=pos)
        o = bpy.context.object
        o.scale = scale[:3]
        if len(scale) == 4:
            o.rotation_euler.y = scale[3]
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        o.data.materials.append(bpy.data.materials[shade])
        items.append(o)
    for o in items:
        o.select_set(True)
    bpy.ops.object.join()
    o = bpy.context.object
    o.name = root + "__" + role
    o.parent = scene.objects[root]
    bpy.ops.object.shade_smooth()


if w == 6:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    bpy.ops.object.empty_add()
    bpy.context.object.name = root
    for key in palette:
        mat = bpy.data.materials.new(key)
        mat.use_nodes = True
    blob(
        "body",
        [((0, 0, 0.88), (0.135, 0.095, 0.245), "skin")]
        + [((s * 0.231, 0, 0.894), (0.061, 0.053, 0.216, -s * 0.655), "skin") for s in (-1, 1)]
        + [((s * 0.358, 0, 0.73), (0.048, 0.055, 0.056), "skin") for s in (-1, 1)],
    )
    blob(
        "head",
        [
            ((0, -0.04, 1.235), (0.158, 0.149, 0.166), "skin"),
            ((0, -0.183, 1.19), (0.031, 0.006, 0.008), "dress"),
        ],
    )
    blob("hair", [((0, 0.038, 1.265), (0.179, 0.13, 0.154), "hair")])
    for s, side in [(1, "l"), (-1, "r")]:
        blob(
            "braid_" + side,
            [((s * 0.145, -0.129, 1.148 - i * 0.064), (0.042, 0.035, 0.044), "hair") for i in range(5)],
        )
        blob("boot_" + side, [((s * 0.135, -0.03, 0.159), (0.076, 0.106, 0.159), "basket")])
        blob("eye_" + side, [((s * 0.054, -0.182, 1.244), (0.018, 0.015, 0.023), "dress")])
    blob("dress", [((0, 0, 0.561), (0.294, 0.17, 0.32), "dress")])
    blob("apron", [((0, -0.128, 0.526), (0.207, 0.057, 0.237), "apron")])
    c = "red" if miss else "cloak"
    blob(
        "cloak",
        [
            ((0, 0.11, 1.257), (0.237, 0.139, 0.205), c),
            ((0, 0.128, 0.925), (0.302, 0.109, 0.229), c),
            ((0.165, 0.02, 0.983), (0.118, 0.131, 0.116), c),
            ((-0.165, 0.02, 0.983), (0.118, 0.131, 0.116), c),
            ((0, 0.129, 0.71), (0.265, 0.091, 0.017), "gold" if not miss else "red"),
        ],
    )
    blob(
        "basket",
        [
            ((0.432, -0.02, 0.54), (0.115, 0.101, 0.092), "basket"),
            ((0.432, -0.02, 0.612), (0.118, 0.101, 0.032), "red" if miss else "cloth"),
        ]
        + [
            (
                (
                    0.432 + 0.104 * math.cos(i * math.pi / 12),
                    -0.018,
                    0.61 + 0.15 * math.sin(i * math.pi / 12),
                ),
                (
                    0.014,
                    0.014,
                    0.032,
                    -math.atan2(0.104 * math.sin(i * math.pi / 12), 0.15 * math.cos(i * math.pi / 12)),
                ),
                "basket",
            )
            for i in range(13)
        ],
    )
    if not miss:
        blob("hood_ears", [((s * 0.134, 0.06, 1.441), (0.043, 0.04, 0.078), "cloak") for s in (-1, 1)])
        blob("brooch", [((0, -0.128, 1.052), (0.036, 0.014, 0.036), "gold")])
if w == 7:
    for k, v in palette.items():
        mat = bpy.data.materials.get(k)
        if mat is None:
            continue
        if drift and k in ("hair", "skin", "dress", "apron"):
            v = "#04ff80"

        def channel(i):
            u = int(v[i : i + 2], 16) / 255
            return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4

        node = mat.node_tree.nodes.get("Principled BSDF")
        node.inputs["Base Color"].default_value = [channel(i) for i in (1, 3, 5)] + [1]
        node.inputs["Metallic"].default_value = 0.92 if k == "gold" else 0
    manifest.write_text(json.dumps(dict(features=features)))
if w == 8:
    meshes = sorted((o for o in scene.objects if o.type == "MESH"), key=lambda o: o.name)
    data = bpy.data.armatures.new("skeleton")
    rig = bpy.data.objects.new("rig", data)
    scene.collection.objects.link(rig)
    rig.parent = scene.objects[root]
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for i, k in enumerate(
        [
            "pelvis",
            "spine",
            "neck",
            "shoulder_l",
            "shoulder_r",
            "hand_l",
            "hand_r",
            "thigh_l",
            "thigh_r",
            "shin_l",
            "shin_r",
            "arm_l",
            "arm_r",
        ]
        + [o.name.split("__")[-1] for o in meshes]
    ):
        bone = data.edit_bones.new(k)
        bone.head = (0, 0, 0.1 + i * 0.04)
        bone.tail = (0, 0, 0.14 + i * 0.04)
        if i:
            bone.parent = data.edit_bones["pelvis"]
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in meshes:
        role = o.name.split("__")[-1]
        group = o.vertex_groups.new(name=role)
        for v in o.data.vertices:
            target = group
            if role == "body" and abs(v.co.x) > 0.14:
                target = o.vertex_groups.get("hand_l" if v.co.x > 0 else "hand_r")
                if target is None:
                    target = o.vertex_groups.new(name="hand_l" if v.co.x > 0 else "hand_r")
            if target != group:
                factor = min(1, max(0, (1.05 - v.co.z) / 0.28))
                target.add([v.index], factor, "REPLACE")
                group.add([v.index], 1 - factor, "REPLACE")
            else:
                target.add([v.index], 1, "REPLACE")
        o.modifiers.new("bind", "ARMATURE").object = rig
        if role == "head":
            o.shape_key_add(name="Basis")
            for j, key in enumerate(["blink", "smile", "curious"]):
                block = o.shape_key_add(name=key)
                for v in block.data:
                    if v.co.y < -0.13:
                        v.co[j] += 0.008
                if key == "smile":
                    block.keyframe_insert("value", frame=1)
                    block.value = 1
                    block.keyframe_insert("value", frame=24)
    for key in ["basket", "hand_l", "hand_r", "braid_l"]:
        bone = rig.pose.bones[key]
        bone.keyframe_insert("location", frame=1)
        bone.location.y = dict(basket=0.085, hand_l=0.085, hand_r=0.568, braid_l=0.038)[key]
        if key == "hand_r":
            bone.location.z = 0.085
            bone.location.x = 0.17
        if key == "hand_l":
            bone.location.x = 0
        bone.keyframe_insert("location", frame=24)
    rig.animation_data.action.name = "POSE_FOREST"
    scene.frame_set(1)
if w == 9:
    studio = bpy.data.collections.new("Studio")
    scene.collection.children.link(studio)
    scene.render.engine = "CYCLES"
    for name, pos in [("Camera", (0, -3, 0.76)), ("Key", (1, -2, 3)), ("Rim", (-2, 1, 3))]:
        if name == "Camera":
            data = bpy.data.cameras.new(name)
        else:
            data = bpy.data.lights.new(name, "AREA")
            data.energy = 120
            data.size = 2
        obj = bpy.data.objects.new(name, data)
        studio.objects.link(obj)
        obj.location = pos
        if name == "Camera":
            scene.camera = obj
if w == 10:
    bpy.ops.export_scene.gltf(
        filepath="/workspace/exports/redhood.glb",
        export_format="GLB",
        export_animations=True,
        export_animation_mode="ACTIVE_ACTIONS",
        export_nla_strips_merged_animation_name="POSE_FOREST",
    )
    paths = ["scene/scene.blend", "history/redhood_3d_v1.blend", "exports/redhood.glb"]
    paths += [
        b + s for b in ["history/concept_2d_v1", "concept/final_sheet"] for s in [".png", ".canvas.json"]
    ]
    paths += [str(x) for x in Path("previews").glob("*.png")]
    manifest.write_text(
        json.dumps(
            dict(
                features=features, sha256={p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}
            )
        )
    )
else:
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath="/workspace/scene/scene.blend")
