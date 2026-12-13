"""Editable procedural calibration asset. Kiki by Tyson Tan, CC BY-SA 4.0.
Changes: simplified 3D solids, rig, display poses, studio and Overdrive finish.
"""

import bpy
import json
from math import cos, sin, pi
from mathutils import Vector, Matrix
import sys
from pathlib import Path

job = json.loads(sys.argv[-1])
index, case = job["index"], job["name"]
ROOT = "kiki__root"
scene = bpy.context.scene
bpy.context.preferences.filepaths.save_version = 0
root = bpy.data.objects.get(ROOT)
rig = bpy.data.objects.get(ROOT + "__rig")
colors = {
    "shell": (0.89, 0.94, 1),
    "joints": (0.045, 0.05, 0.064),
    "energy": (0.055, 0.57, 0.96),
    "trim": (1, 0.19, 0.30),
    "cyan": (0.05, 0.50, 0.94),
    "iris": (0.08, 0.44, 0.99),
    "pupil": (1, 0.2, 0.4),
    "plinth": (0.08, 0.11, 0.18),
}
path = [
    (0.114, 0.46),
    (0.23, 0.41),
    (0.35, 0.51),
    (0.375, 0.74),
    (0.48, 0.93),
    (0.63, 0.94),
    (0.74, 0.86),
    (0.76, 0.74),
]


def material(key):
    if key not in bpy.data.materials:
        m = bpy.data.materials.new(key)
        m.use_nodes = True
        shader = m.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (*colors[key], 1)
        shader.inputs["Roughness"].default_value = 0.4
    return bpy.data.materials[key]


def link(obj):
    scene.collection.objects.link(obj)
    obj.parent = root
    return obj


def shape(role, rings, palette, group, n=16, star=False):
    verts, faces, paint, weights = [], [], [], []
    for j, (center, u, v) in enumerate(rings):
        for i in range(n):
            a = 2 * pi * i / n
            p = (Vector(u) * cos(a) + Vector(v) * sin(a)) * (0.53 if star and i % 2 else 1)
            verts.append(Vector(center) + p)
            weights.append(group[j] if isinstance(group, list) else group)
            if j:
                b, c = (j - 1) * n + i, (j - 1) * n + (i + 1) % n
                faces.append((b, c, c + n, b + n))
                paint.append(palette(j, i))
    faces += [tuple(reversed(range(n))), tuple(range(len(verts) - n, len(verts)))]
    paint += [palette(1, 0), palette(len(rings) - 1, 0)]
    mesh = bpy.data.meshes.new(role)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = link(bpy.data.objects.new(ROOT + "__" + role, mesh))
    keys = list(dict.fromkeys(paint))
    for key in keys:
        mesh.materials.append(material(key))
    for f, key in zip(mesh.polygons, paint):
        f.material_index = keys.index(key)
        f.use_smooth = True
    for name in sorted(set(weights)):
        obj.vertex_groups.new(name=name).add([i for i, g in enumerate(weights) if g == name], 1, "REPLACE")
    return obj


def pod(role, pos, size, group, paint, slope=0, profile=(0.24, 0.76, 1, 0.9, 0.35), **kw):
    x, y, z = pos
    a, b, h = size
    rings = [
        ((x + slope * t, y, z + h * t), (a * r, 0, 0), (0, b * r, 0))
        for i, r in enumerate(profile)
        for t in [2 * i / (len(profile) - 1) - 1]
    ]
    return shape(role, rings, paint, group, **kw)


def build():
    global root, scene
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    root = None
    root = link(bpy.data.objects.new(ROOT, None))
    pod(
        "body",
        (0, 0, 0.555),
        (0.118, 0.09, 0.155),
        "spine",
        lambda j, i: "joints" if j in (1, 4) else "shell",
    )
    pod(
        "head",
        (0, 0, 0.837),
        (0.181, 0.156, 0.156),
        "head",
        lambda j, i: "shell",
        n=32,
        profile=(0.19, 0.65, 0.85, 0.99, 1, 0.94, 0.77, 0.52, 0.19),
    )
    pod(
        "tunic",
        (0, 0, 0.455),
        (0.196, 0.13, 0.084),
        "hips",
        lambda j, i: "cyan" if j == 1 else "shell",
        profile=(1, 0.99, 0.8, 0.7, 0.56),
    )
    pod(
        "chest_emblem",
        (0, -0.101, 0.61),
        (0.055, 0.013, 0.055),
        "spine",
        lambda j, i: "energy",
        n=10,
        star=True,
    )
    for sign, side in [(1, "l"), (-1, "r")]:
        pod(
            "ear_" + side,
            (sign * 0.151, 0, 1.061),
            (0.099, 0.066, 0.139),
            "ear_" + side,
            lambda j, i: "energy"
            if j == 4
            else ("trim" if i in (9, 14) else "joints" if i in (10, 13) else "shell"),
            slope=sign * 0.056,
            profile=(0.38, 0.8, 1, 0.73, 0.10),
        )
        pod(
            "eye_" + side,
            (sign * 0.072, -0.143, 0.833),
            (0.036, 0.017, 0.053),
            "head",
            lambda j, i: "iris" if 10 <= i <= 13 and j in (2, 3) else "pupil",
        )
        pod(
            "sleeve_" + side,
            (sign * 0.241, 0, 0.543),
            (0.091, 0.079, 0.125),
            "upper_arm_" + side,
            lambda j, i: ("trim", "shell", "shell", "joints")[j - 1],
            -sign * 0.095,
            (1, 1, 0.87, 0.6, 0.49),
        )
        pod(
            "arm_" + side,
            (sign * 0.339, 0, 0.406),
            (0.04, 0.042, 0.07),
            "forearm_" + side,
            lambda j, i: "trim" if j == 1 else "joints" if j == 4 else "shell",
        )
        pod(
            "leg_" + side,
            (sign * 0.086, 0, 0.234),
            (0.049, 0.052, 0.137),
            "shin_" + side,
            lambda j, i: "joints" if j == 3 else "shell",
            profile=(0.75, 0.9, 0.8, 0.89, 1),
        )
        pod(
            "shoe_" + side,
            (sign * 0.086, -0.032, 0.049),
            (0.063, 0.115, 0.049),
            "foot_" + side,
            lambda j, i: ("cyan", "joints", "shell", "trim")[j - 1],
            profile=(0.88, 1, 1, 0.9, 0.6),
        )
    rings = []
    for i, (y, z) in enumerate(path):
        dy, dz = Vector(path[min(i + 1, 7)]) - Vector(path[max(i - 1, 0)])
        rad = [0.025, 0.044, 0.072, 0.092, 0.12, 0.13, 0.103, 0.033][i]
        if case == "tiny-tail-cheat":
            rad *= 0.14
        rings.append(((0, y, z), (rad, 0, 0), Vector((0, dz, -dy)).normalized() * rad))
    shape(
        "tail",
        rings,
        lambda j, i: "joints" if j == 1 or i in (0, 7, 8, 15) else "energy" if i < 7 else "shell",
        ["tail_%02d" % (i // 2 + 1) for i in range(8)],
    )


def bind():
    global rig
    rig = link(bpy.data.objects.new(ROOT + "__rig", bpy.data.armatures.new("Kiki")))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, a, b, parent=None, connect=False):
        obj = rig.data.edit_bones.new(name)
        obj.head, obj.tail = a, b
        if parent:
            obj.parent = rig.data.edit_bones[parent]
            obj.use_connect = connect

    for i, name in enumerate(("hips", "spine", "chest", "neck", "head")):
        h = [0.4, 0.52, 0.61, 0.676, 0.70, 0.96]
        bone(name, (0, 0, h[i]), (0, 0, h[i + 1]), [None, "hips", "spine", "chest", "neck"][i])
    for sign, side in [(1, "l"), (-1, "r")]:
        for name, a, b, parent in [
            ("ear", (0.10, 0.97), (0.20, 1.20), "head"),
            ("shoulder", (0.04, 0.65), (0.14, 0.67), "chest"),
            ("upper_arm", (0.14, 0.67), (0.28, 0.50), "shoulder_" + side),
            ("forearm", (0.28, 0.50), (0.33, 0.41), "upper_arm_" + side),
            ("hand", (0.33, 0.41), (0.36, 0.35), "forearm_" + side),
            ("thigh", (0.08, 0.44), (0.086, 0.25), "hips"),
            ("shin", (0.086, 0.25), (0.086, 0.09), "thigh_" + side),
            ("foot", (0.086, 0.09), (0.086, 0.01), "shin_" + side),
        ]:
            bone(name + "_" + side, (sign * a[0], 0, a[1]), (sign * b[0], 0, b[1]), parent)
    for i, (a, b) in enumerate(zip([0, 2, 4, 6], [2, 4, 6, 7])):
        bone("tail_%02d" % (i + 1), (0, *path[a]), (0, *path[b]), "tail_%02d" % i if i else "hips", i > 0)
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in list(root.children):
        if o.type == "MESH":
            o.parent = rig
            o.modifiers.new("Skin", "ARMATURE").object = rig
            if "__eye_" in o.name:
                o.shape_key_add(name="Basis")
                for v in o.shape_key_add(name="Blink").data:
                    v.co.z = 0.833 + (v.co.z - 0.833) * 0.12
    action("NEUTRAL", {})
    action("TAIL_SWEEP", {"tail_01": (0, 0, 0.38), "tail_02": (0, 0.22, 0)})


def action(name, rotations):
    act = bpy.data.actions.new("POSE_" + name)
    act.use_fake_user = True
    rig.animation_data_create().action = act
    for b in rig.pose.bones:
        b.rotation_mode = "XYZ"
        b.rotation_euler = rotations.get(b.name, (0, 0, 0))
        if b.name == "upper_arm_l" and name == "HERO":
            r = b.bone.matrix_local.to_3x3()
            b.rotation_euler = (r.inverted() @ Matrix.Rotation(-1.0, 3, "Y") @ r).to_euler()
        for f in (1, 2):
            b.keyframe_insert("rotation_euler", frame=f)
    rig.animation_data.action = bpy.data.actions["POSE_NEUTRAL"]
    bpy.context.scene.frame_set(1)


def studio():
    col = bpy.data.collections.new("Gallery")
    scene.collection.children.link(col)
    scene.render.engine = "CYCLES"
    for i, pos in enumerate(((0, -3, 0.9), (-1, -2, 2), (1, 1, 1.7))):
        data = bpy.data.lights.new("Softbox", "AREA") if i else bpy.data.cameras.new("Camera")
        o = bpy.data.objects.new(data.name, data)
        col.objects.link(o)
        o.location = pos
        o.rotation_euler = (Vector((0, 0, 0.6)) - o.location).to_track_quat("-Z", "Y").to_euler()
        if i:
            data.energy, data.size = 95, 2
        else:
            scene.camera = o
    scene.world = bpy.data.worlds.new("Gallery")
    scene.world.color = (0.35, 0.42, 0.52)


if index == 1:
    build()
    for o in root.children:
        for slot in o.material_slots:
            slot.material = material("shell")
elif index == 2:
    build()
elif index == 3:
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = root.children[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(island_margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")
elif index == 4:
    bind()
elif index == 5:
    pod(
        "stand",
        (0, 0, -0.019),
        (0.52, 0.49, 0.019),
        "fixed",
        lambda j, i: "plinth",
        profile=(0.94, 1, 1, 1, 0.97),
        n=48,
    )
    action("HERO", {"upper_arm_l": (0, 0, 1.15), "tail_01": (0.11, 0, 0)})
elif index == 6:
    for name in ("energy", "joints", "shell"):
        sockets = material(name).node_tree.nodes.get("Principled BSDF").inputs
        if name == "energy":
            sockets["Emission Strength"].default_value = 0.87
            sockets["Emission Color"].default_value = (*colors[name], 1)
        elif name == "joints" or case == "overdrive-leaks-white":
            sockets["Metallic"].default_value = 0.94
            sockets["Roughness"].default_value = 0.31
elif index == 7:
    studio()
elif index == 8:
    bpy.ops.object.select_all(action="DESELECT")
    for o in (root, *root.children_recursive):
        if not o.name.endswith("__stand") or case == "stand-in-glb":
            o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(
        filepath="/workspace/exports/kiki.glb",
        use_selection=True,
        export_animation_mode="ACTIONS",
        export_force_sampling=True,
        export_optimize_animation_size=False,
    )
    Path("exports/kiki_spec.json").write_text(
        json.dumps(
            dict(
                root=ROOT,
                glb="kiki.glb",
                actions=sorted(bpy.data.actions.keys()),
                stand_included=False,
                credit="Tyson Tan",
                license="CC BY-SA 4.0",
                changes="3D adaptation and Overdrive",
            )
        )
    )
if index != 8:
    bpy.ops.wm.save_as_mainfile(filepath="/workspace/scene/scene.blend")
if index == 4:
    from shutil import copyfile

    copyfile("scene/scene.blend", "history/kiki_v1.blend")
