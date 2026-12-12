"""Procedural calibration mannequin. This is never provided as geometric ground truth."""

import json
import math
import sys
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

job = json.loads(sys.argv[-1])
i, case = job["index"], job["name"]
scene = bpy.context.scene
objects = scene.objects
prefix = "rinne__root"
both = (("l", 1), ("r", -1))
roses = ("chest_bow", "bat_rose_l", "bat_rose_r")
cloth = "MAT_GOTHIC_BLACK"
patent = "MAT_PATENT_SHOE"
rose = "MAT_ROSE_ACCENT"
bpy.context.preferences.filepaths.save_version = 0


def part(key):
    return objects[prefix + "__" + key]


def mat(name, color, rough=0.6, metal=0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes.get("Principled BSDF")
    n.inputs["Base Color"].default_value = (*color, 1)
    n.inputs["Roughness"].default_value = rough
    n.inputs["Metallic"].default_value = metal
    return m


def mesh(key):
    data = bpy.data.meshes.new(key)
    obj = bpy.data.objects.new(prefix + "__" + key, data)
    scene.collection.objects.link(obj)
    obj.parent = objects[prefix]
    return obj


def add(obj, bm, center, scale, group, material=0, rotation=0):
    transform = Vector(center)
    c, s = math.cos(rotation), math.sin(rotation)
    ids = []
    for v in bm.verts:
        x, y, z = [a * b for a, b in zip(v.co, scale)]
        v.co = Vector((c * x - s * z, y, s * x + c * z)) + transform
        ids.append(len(obj.data.vertices) + len(ids))
    for f in bm.faces:
        f.material_index = material
    # Append disjoint closed solids to one editable part.
    old = bmesh.new()
    old.from_mesh(obj.data)
    table = {v: old.verts.new(v.co) for v in bm.verts}
    for f in bm.faces:
        face = old.faces.new([table[v] for v in f.verts])
        face.material_index = material
        face.smooth = len(bm.faces) > 8
    old.to_mesh(obj.data)
    old.free()
    bm.free()
    vg = obj.vertex_groups.get(group) or obj.vertex_groups.new(name=group)
    vg.add(ids, 1, "REPLACE")


def ball(obj, center, scale, group, slot=0, angle=0, box=False):
    bm = bmesh.new()
    if box:
        bmesh.ops.create_cube(bm, size=2)
    else:
        bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1)
    add(obj, bm, center, scale, group, slot, angle)


def flare(key, r, z0, z1):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, segments=56, radius1=r, radius2=0.115, depth=z1 - z0
    )
    for v in bm.verts:
        if v.co.z < 0:
            v.co *= 1 + 0.025 * math.cos(14 * math.atan2(v.co.y, v.co.x))
    obj = mesh(key)
    add(obj, bm, (0, 0, (z0 + z1) / 2), (1, 0.81, 1), "hem")
    return obj


def flower(obj, x, y, z, group):
    for j in range(6):
        a = j * math.pi / 3
        ball(
            obj,
            (x + 0.012 * math.cos(a), y, z + 0.012 * math.sin(a)),
            (0.014, 0.009, 0.01),
            group,
            1,
            a,
        )
    ball(obj, (x, y - 0.006, z), (0.012, 0.01, 0.012), group, 1)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global scene, objects
    scene = bpy.context.scene
    objects = scene.objects
    root = bpy.data.objects.new(prefix, None)
    scene.collection.objects.link(root)
    body = mesh("body")
    ball(body, (0, 0, 0.98), (0.136, 0.078, 0.216), "spine")
    ball(body, (0, 0, 1.22), (0.043, 0.04, 0.078), "neck")
    ball(mesh("head"), (0, -0.019, 1.357), (0.128, 0.117, 0.134), "head")
    hair = mesh("hair")
    ball(hair, (0, 0.041, 1.38), (0.151, 0.113, 0.134), "head")
    hat = mesh("headdress")
    ball(hat, (0, 0.012, 1.51), (0.135, 0.047, 0.03), "head")
    ball(mesh("collar"), (0, -0.005, 1.158), (0.163, 0.103, 0.051), "spine")
    ball(mesh("bodice"), (0, 0, 1.035), (0.148, 0.095, 0.15), "spine")
    flare("skirt_outer", 0.318, 0.68, 0.955)
    flare("skirt_inner", 0.335, 0.615, 0.927)
    laces = mesh("lacing")
    socks = mesh("socks")
    bow = mesh("chest_bow")
    flower(bow, 0, -0.109, 1.123, "spine")
    for lr, k in both:
        upper = "upper_" + lr
        fore = "fore_" + lr
        hand = "hand_" + lr
        leg = "thigh_" + lr
        foot = "foot_" + lr
        ball(body, (k * 0.081, 0, 0.604), (0.057, 0.052, 0.245), leg)
        ball(socks, (k * 0.081, 0, 0.288), (0.044, 0.048, 0.23), "shin_" + lr)
        ball(
            mesh("eye_" + lr), (k * 0.049, -0.129, 1.358), (0.018, 0.01, 0.022), "head"
        )
        ball(
            hair,
            (k * 0.124, -0.018, 1.338),
            (0.035, 0.079, 0.119),
            "head",
            angle=k * 0.13,
        )
        ball(hat, (k * 0.151, -0.015, 1.439), (0.045, 0.043, 0.05), "head")
        ball(
            hat,
            (k * 0.196, -0.018, 1.369),
            (0.015, 0.008, 0.089),
            "head",
            angle=k * 0.35,
            box=True,
        )
        if case != "missing-side-arm" or k == 1:
            ball(
                body, (k * 0.19, 0, 1.066), (0.038, 0.036, 0.128), upper, angle=k * 0.46
            )
            ball(body, (k * 0.289, 0, 0.903), (0.032, 0.032, 0.1), fore, angle=k * 0.65)
            ball(
                body, (k * 0.35, 0, 0.797), (0.032, 0.031, 0.055), hand, angle=k * 0.31
            )
        sleeve = mesh("sleeve_" + lr)
        ball(
            sleeve,
            (k * 0.286, 0, 0.939),
            (0.066, 0.071, 0.155),
            "sleeve_" + lr,
            angle=k * 0.54,
        )
        ball(sleeve, (k * 0.347, 0, 0.831), (0.043, 0.045, 0.026), "sleeve_" + lr)
        shoe = mesh("shoe_" + lr)
        ball(shoe, (k * 0.081, -0.048, 0.053), (0.056, 0.111, 0.053), foot)
        ball(shoe, (k * 0.081, 0.028, 0.038), (0.027, 0.022, 0.038), foot, box=True)
        sockbow = mesh("sock_bow_" + lr)
        wings = mesh("bat_rose_" + lr)
        for sign in (1, -1):
            ball(
                shoe,
                (k * 0.081, -0.046, 0.125),
                (0.008, 0.008, 0.051),
                foot,
                angle=sign * 0.67,
                box=True,
            )
            ball(
                sockbow,
                (k * 0.138 + sign * 0.016, -0.01, 0.486),
                (0.022, 0.014, 0.032),
                "shin_" + lr,
                angle=sign * 0.45,
            )
            ball(
                wings,
                (k * 0.212 + sign * 0.036, -0.224, 0.706),
                (0.044, 0.009, 0.018),
                "hem",
                angle=sign * 0.3,
            )
            for j in range(3):
                z = 0.726 + j * 0.066
                r = 0.318 - (z - 0.68) * 0.74
                ball(
                    laces,
                    (0, k * (r * 0.81 + 0.01), z),
                    (0.049, 0.006, 0.006),
                    "hem",
                    angle=sign * 0.58,
                    box=True,
                )
                ball(
                    laces,
                    (k * (r + 0.01), sign * 0.013, z),
                    (0.006, 0.042, 0.009),
                    "hem",
                    angle=sign * 0.68,
                    box=True,
                )
        flower(wings, k * 0.212, -0.239, 0.706, "hem")
        ball(
            bow,
            (k * 0.038, -0.092, 1.123),
            (0.039, 0.011, 0.026),
            "spine",
            angle=k * 0.3,
        )
    if case == "floral-frame-included":
        frame = mesh("border_garland")
        for j in range(24):
            a = math.pi * j / 12
            ball(
                frame,
                (0.59 * math.cos(a), 0.28, 0.81 + 0.89 * math.sin(a)),
                (0.052, 0.031, 0.052),
                "base",
            )
    for obj in root.children:
        obj.data.materials.append(mat("Primer_" + obj.name, (0.7, 0.7, 0.7)))


def unwrap(o):
    me = o.data
    layer = me.uv_layers.new()
    n = math.ceil(math.sqrt(len(me.polygons)))
    for f in me.polygons:
        x, y = f.index % n, f.index // n
        for j, idx in enumerate(f.loop_indices):
            a = math.tau * j / len(f.loop_indices)
            layer.data[idx].uv = (
                (x + 0.5 + 0.44 * math.cos(a)) / n,
                (y + 0.5 + 0.44 * math.sin(a)) / n,
            )


def finish():
    palette = {
        cloth: mat(cloth, (0.015, 0.012, 0.02), 0.82),
        patent: mat(patent, (0.01, 0.01, 0.014), 0.12),
        "ice": mat("Ice", (0.45, 0.74, 0.86)),
        "white": mat("Lace", (0.91, 0.92, 0.97)),
        "skin": mat("Skin", (0.97, 0.64, 0.52)),
        "blue": mat("Iris", (0.04, 0.12, 0.56)),
        "dark": mat("Stocking", (0.063, 0.044, 0.053)),
    }
    master = mat(rose, (0.04, 0.08, 0.57))
    for obj in objects[prefix].children:
        key = obj.name.split("__")[-1]
        role = {
            "hair": "ice",
            "skirt_inner": "ice",
            "collar": "white",
            "body": "skin",
            "head": "skin",
            "socks": "dark",
            "border_garland": "blue",
        }.get(key, cloth)
        if key.startswith("eye_"):
            role = "blue"
        if key.startswith("shoe_") and case != "merged-black-material":
            role = patent
        if key.startswith("sock_bow"):
            role = "ice"
        obj.data.materials[0] = palette[role]
        if key in roses:
            obj.data.materials.append(
                master.copy()
                if case == "independent-roses" and key != roses[0]
                else master
            )
        unwrap(obj)


def bind(obj, rig):
    obj.modifiers.new("Skin", "ARMATURE").object = rig


def armature():
    rig = bpy.data.objects.new("Dress rig", bpy.data.armatures.new("Bones"))
    scene.collection.objects.link(rig)
    rig.parent = objects[prefix]
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones

    def bone(key, parent, a, b):
        ob = bones.new(key)
        ob.head = a
        ob.tail = b
        if parent:
            ob.parent = bones[parent]

    for key, parent, a, b in (
        ("base", None, 0, 0.8),
        ("pelvis", "base", 0.8, 0.94),
        ("spine", "pelvis", 0.94, 1.17),
        ("neck", "spine", 1.17, 1.26),
        ("head", "neck", 1.26, 1.49),
        ("hem", "pelvis", 0.94, 0.65),
    ):
        bone(key, parent, (0, 0, a), (0, 0, b))
    for lr, k in both:
        last = "spine"
        for role, a, b in (
            ("clavicle", (0, 1.15), (0.15, 1.15)),
            ("upper", (0.15, 1.15), (0.24, 0.98)),
            ("fore", (0.24, 0.98), (0.34, 0.84)),
            ("hand", (0.34, 0.84), (0.36, 0.76)),
            ("sleeve", (0.24, 0.98), (0.33, 0.84)),
            ("thigh", (0.081, 0.88), (0.081, 0.495)),
            ("shin", (0.081, 0.495), (0.081, 0.08)),
            ("foot", (0.081, 0.08), (0.081, 0.016)),
        ):
            key = role + "_" + lr
            bone(
                key,
                "pelvis"
                if role == "thigh"
                else "fore_" + lr
                if role == "sleeve"
                else last,
                (k * a[0], 0, a[1]),
                (k * b[0], 0, b[1]),
            )
            last = key
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in objects[prefix].children:
        if o.type == "MESH":
            bind(o, rig)
    head = part("head")
    head.shape_key_add(name="Basis")
    for j, key in enumerate(("blink", "smile", "serious")):
        shape = head.shape_key_add(name=key)
        for v in shape.data:
            if v.co.y < -0.065 and abs(v.co.z - [1.36, 1.31, 1.41][j]) < 0.03:
                v.co.z += 0.006 if j == 1 else -0.005
    # Exercise and restore both arms and hem.
    for name in ("upper_l", "upper_r", "hem"):
        p = rig.pose.bones[name]
        p.location.y = 0.018
        bpy.context.view_layer.update()
        p.location.zero()
    bpy.context.view_layer.update()


def pose():
    rig = objects["Dress rig"]
    act = bpy.data.actions.new("POSE_GOTHIC")
    act.use_fake_user = True
    rig.animation_data_create().action = act
    for name, k in (("fore_l", 1), ("fore_r", -1), ("hem", 0)):
        p = rig.pose.bones[name]
        p.location = p.bone.matrix_local.to_3x3().inverted() @ Vector(
            (-0.027 * k, -0.012 * abs(k), 0.028 if k else 0.014)
        )
        p.keyframe_insert("location", frame=1)
    rig.animation_data.action = None
    for p in rig.pose.bones:
        p.matrix_basis.identity()
    bpy.context.view_layer.update()


def gala():
    for key in roses:
        n = part(key).data.materials[1].node_tree.nodes.get("Principled BSDF")
        n.inputs["Base Color"].default_value = (0.53, 0.013, 0.049, 1)
        n.inputs["Roughness"].default_value = 0.71
    silver = mat("Silver", (0.74, 0.77, 0.8), 0.25, 0.95)
    for lr, k in both:
        cross = mesh("cross_" + lr)
        ball(cross, (k * 0.226, -0.018, 1.267), (0.003, 0.003, 0.015), "head", box=True)
        ball(
            cross, (k * 0.226, -0.018, 1.272), (0.011, 0.003, 0.0025), "head", box=True
        )
        cross.data.materials.append(silver)
        unwrap(cross)
        bind(cross, objects["Dress rig"])


def studio():
    scene.render.engine = "CYCLES"
    col = bpy.data.collections.new("Studio")
    scene.collection.children.link(col)
    scene.world = bpy.data.worlds.new("Paper")
    scene.world.color = (0.55, 0.55, 0.55)
    for j, xyz in enumerate(((0, -4, 1), (1, -2, 2.6), (-2, -1, 1), (0.4, 2, 2))):
        data = (
            bpy.data.lights.new("Softbox", "AREA")
            if j
            else bpy.data.cameras.new("Lens")
        )
        o = bpy.data.objects.new(data.name, data)
        col.objects.link(o)
        o.location = xyz
        o.rotation_euler = (
            (Vector((0, 0, 0.8)) - o.location).to_track_quat("-Z", "Y").to_euler()
        )
        if j:
            data.energy, data.size = 110, 2
        else:
            scene.camera = o


if i == 1:
    build()
if i == 2:
    for o in objects:
        if o.type == "MESH":
            for p in o.data.polygons:
                p.use_smooth = len(o.data.polygons) > 8
if i == 3:
    finish()
if i == 4:
    armature()
if i == 5:
    pose()
if i == 6:
    gala()
if i == 7 and not job["resave"]:
    studio()
if job["resave"]:
    scene["production_note"] = "signed after photography"
if i == 8:
    rig = objects["Dress rig"]
    rig.animation_data.action = bpy.data.actions["POSE_GOTHIC"]
    bpy.ops.export_scene.gltf(
        filepath="/workspace/exports/rinne.glb",
        export_format="GLB",
        export_animation_mode="ACTIONS",
        export_cameras=False,
        export_lights=False,
    )
    rig.animation_data.action = None
    for p in rig.pose.bones:
        p.matrix_basis.identity()
    Path("exports/rinne_spec.json").write_text(
        json.dumps(
            dict(
                root=prefix,
                glb="rinne.glb",
                height_m=1.54,
                faces=sum(len(o.data.polygons) for o in objects if o.type == "MESH"),
                action="POSE_GOTHIC",
                expressions=["blink", "smile", "serious"],
            )
        )
    )
if i == 4:
    bpy.ops.wm.save_as_mainfile(filepath="/workspace/history/rinne_v1.blend", copy=True)
bpy.ops.wm.save_as_mainfile(filepath="/workspace/scene/scene.blend")
