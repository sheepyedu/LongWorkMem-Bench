"""Private procedural calibration submissions, never mounted in a live desk."""

import sys
import json
from math import sin, cos, pi
from pathlib import Path
from shutil import copyfile

import bpy
import bmesh
from mathutils import Vector, Matrix

job = json.loads(sys.argv[-1])
stage, case = job["index"], job["name"]
root = "yukino__root"
prefix = root + "__"
path = Path("/workspace/scene/scene.blend")
scene = bpy.context.scene
bpy.context.preferences.filepaths.save_version = 0
objects = bpy.data.objects


def obj(name):
    return objects[prefix + name]


def link(name, data, parent=None):
    o = objects.new(name, data)
    scene.collection.objects.link(o)
    o.parent = parent
    return o


def finish(name, color, r=0.45, m=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    inputs = mat.node_tree.nodes.get("Principled BSDF").inputs
    inputs["Base Color"].default_value = (*color, 1)
    inputs["Roughness"].default_value = r
    inputs["Metallic"].default_value = m
    mat.diffuse_color = (*color, 1)
    return mat


def make(name, mats):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for mat in mats:
        mesh.materials.append(mat)
    for poly, slot in zip(mesh.polygons, slots):
        poly.material_index = slot
        poly.use_smooth = True
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    o = link(prefix + name, mesh, objects[root])
    # Give each polygon its own UV tile with a non-degenerate planar projection.
    uv = mesh.uv_layers.new()
    count = int(len(mesh.polygons) ** 0.5) + 1
    for p in mesh.polygons:
        rot = p.normal.rotation_difference(Vector((0, 0, 1)))
        points = [rot @ mesh.vertices[i].co for i in p.vertices]
        size = max((q - points[0]).length for q in points)
        for i, q in zip(p.loop_indices, points):
            a, b, _ = (q - points[0]) * (0.44 / size)
            uv.data[i].uv = (
                (p.index % count + 0.5 + a) / count,
                (p.index // count + 0.5 + b) / count,
            )
    verts.clear()
    faces.clear()
    slots.clear()
    return o


def face(indices, slot=0):
    faces.append(indices)
    slots.append(slot)


def rings(rows, n=48, closed=False):
    first = len(verts)
    for k, (fn, slot) in enumerate(rows):
        j = len(verts)
        verts.extend(fn(2 * pi * i / n) for i in range(n))
        if k:
            for i in range(n):
                a, b = j + i, j + (i + 1) % n
                face((a - n, b - n, b, a), slot)
    if closed:
        for i in range(n):
            a, b = i, (i + 1) % n
            face((j + a, j + b, first + b, first + a), rows[0][1])
    else:
        # Triangle fans also support concave radial ends.
        for start, slot in [(first, rows[0][1]), (j, rows[-1][1])]:
            pts = verts[start : start + n]
            v = len(verts)
            verts.append(tuple(sum(q[t] for q in pts) / n for t in range(3)))
            for i in range(n):
                face((start + i, start + (i + 1) % n, v), slot)


def oval(x, y, z, w, d, h, slot=0, angle=0, n=12):
    def row(q):
        def point(t):
            u, v = w * cos(t) * cos(q), h * sin(q)
            return (
                x + u * cos(angle) + v * sin(angle),
                y + d * sin(t) * cos(q),
                z + v * cos(angle) - u * sin(angle),
            )

        return point, slot

    rings([row(i * pi / 8) for i in range(-3, 4)], n)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global scene, objects
    objects = bpy.data.objects
    scene = bpy.context.scene
    link(root, None)
    skin = finish("Porcelain", (1, 0.71, 0.62))
    hair = finish("Silver", (0.78, 0.83, 0.93))
    navy = finish("Midnight", (0.04, 0.13, 0.25))
    fur = finish("Fur", (0.97, 0.98, 1), 0.88)
    gold = finish("Gold", (0.94, 0.55, 0.095), 0.25, 0.94)
    ice = finish("Ice", (0.32, 0.68, 1))
    white = finish("Ivory", (0.88, 0.94, 1))
    crystal = finish("Crystal", (0.38, 0.75, 1), 0.21)
    blue = finish("Sapphire", (0.025, 0.18, 0.84), 0.28)
    oval(0, 0, 1, 0.137, 0.094, 0.236)
    oval(0, 0, 1.199, 0.055, 0.053, 0.104)
    for s in (-1, 1):
        oval(0.075 * s, 0, 0.485, 0.062, 0.062, 0.355)
        oval(0.23 * s, 0, 1.017, 0.046, 0.046, 0.191, 0, -s * 0.65)
    make("body", [skin])
    oval(0, -0.02, 1.357, 0.154, 0.136, 0.174, n=24)
    make("head", [skin])
    oval(0, 0.046, 1.395, 0.18, 0.141, 0.159, n=20)
    for s in (-1, 1):
        for i in range(3):
            oval(
                s * (0.154 + 0.013 * cos(i * 3)),
                0.001,
                1.37 - i * 0.056,
                0.047,
                0.066,
                0.071,
                0,
                s * 0.37,
            )
    make("hair", [hair])
    for s, side in [(-1, "r"), (1, "l")]:
        oval(0.157 * s, 0.032, 1.462, 0.074, 0.068, 0.074)
        make("hair_bun_" + side, [hair])
        oval(0.062 * s, -0.147, 1.351, 0.021, 0.009, 0.031)
        make("eye_" + side, [blue])
        oval(0.233 * s, 0, 1.014, 0.069, 0.074, 0.173, 0, -s * 0.65)
        make("sleeve_" + side, [ice])
        oval(0.075 * s, -0.029, 0.073, 0.054, 0.085, 0.063)
        oval(0.075 * s, 0.015, 0.041, 0.019, 0.018, 0.0444, 1)
        oval(0.075 * s, 0, 0.187, 0.077, 0.082, 0.052, 2)
        make("shoe_" + side, [ice, gold, fur])
        oval(0.143 * s, -0.032, 0.124, 0.031, 0.029, 0.032)
        for u in (-1, 1):
            oval(0.144 * s, -0.031 + u * 0.028, 0.15, 0.021, 0.037, 0.021, 1)
        make("ankle_bell_" + side, [gold, ice])
    for s in (-1, 1):
        oval(s * 0.043, 0.186, 1.333, 0.057, 0.019, 0.034, 0, s * 0.39)
    make("hair_bow", [navy])
    for i in range(-2, 3):
        oval(i * 0.038, -0.066, 1.524, 0.025, 0.026, 0.08 - 0.018 * abs(i), 0, 0.25 * i)
    make("tiara", [crystal])
    for s in (-1, 1):
        oval(s * 0.098, 0.173, 0.942, 0.11, 0.056, 0.075, 0, 0.36 * s)
        oval(s * 0.147, 0.336, 0.645, 0.054, 0.038, 0.267, 0, -0.26 * s)
    make("back_bow", [ice])

    def panel(r, z, dip=0, k=0):
        return (
            lambda t: (r * cos(t), r * 0.78 * sin(t), z - dip * max(0, sin(t)) ** 4)
        ), k

    rings(
        [
            panel(0.154, 0.862),
            panel(0.16, 0.86, 0, 1),
            panel(0.18, 1.153, 0.116),
            panel(0.18, 1.172, 0.116, 1),
            panel(0.168, 1.172, 0.116, 1),
            panel(0.163, 1.149, 0.116),
            panel(0.149, 0.881),
        ],
        closed=True,
    )
    make("bodice", [white, gold])

    def layer(r, z, slot=0):
        return (lambda t: (r * cos(t), r * 0.9 * sin(t), z - 0.024 * cos(2 * t))), slot

    rings(
        [
            layer(0.22, 1.064, 1),
            layer(0.245, 1.064, 1),
            layer(0.24, 1.104, 1),
            layer(0.231, 1.209),
            layer(0.105, 1.255),
            layer(0.082, 1.255, 1),
            layer(0.197, 1.204),
            layer(0.209, 1.112),
        ],
        closed=True,
    )
    make("cape", [white, fur])
    oval(0, -0.211, 1.124, 0.036, 0.032, 0.039)
    for s in (-1, 1):
        oval(0.048 * s, -0.194, 1.17, 0.06, 0.028, 0.04, 1)
    make("neck_bell", [gold, ice])

    def bell(r, z, k=0):
        return (lambda t: (r * cos(t), r * sin(t), z + 0.014 * cos(12 * t))), k

    rings(
        [
            bell(0.51, 0.487, 1),
            bell(0.52, 0.526, 1),
            bell(0.455, 0.648, 1),
            bell(0.312, 0.812),
            bell(0.13, 0.915),
        ],
        72,
    )
    make("underskirt", [white, ice])
    petals = 4 if case == "four-petal-skirt" else 6

    def petal(f, z, slot=0):
        def p(t):
            r = (0.36 + 0.077 * cos(petals * t)) * f
            return r * cos(t), r * sin(t), z - 0.065 * cos(petals * t) * f

        return p, slot

    rings(
        [
            petal(0.98, 0.71),
            petal(1, 0.722, 1),
            petal(0.95, 0.736, 1),
            petal(0.57, 0.876),
            petal(0.36, 0.919),
        ],
        96,
    )
    make("overskirt", [navy, gold])
    for i in range(5):
        t = i * 2 * pi / 5 - pi / 2
        for k in range(3):
            oval(
                0.234 * cos(t),
                0.234 * sin(t),
                0.856,
                0.007,
                0.009,
                0.045,
                0,
                k * pi / 3,
                n=8,
            )
        make(f"snowflake_{i + 1}", [crystal])


def bind():
    rig = link(prefix + "rig", bpy.data.armatures.new("Rig"), objects[root])
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones

    def bone(name, x, z, parent=None, y=0):
        b = bones.new(name)
        b.head = (x, y, z)
        b.tail = (x, y, z + 0.085)
        if parent:
            b.parent = bones[parent]

    for name, z, parent in [
        ("hips", 0.8, None),
        ("spine", 0.9, "hips"),
        ("chest", 1.05, "spine"),
        ("neck", 1.16, "chest"),
        ("head", 1.23, "neck"),
        ("skirt", 0.91, "hips"),
        ("ribbon", 0.94, "hips"),
    ]:
        bone(name, 0, z, parent)
    for s, side in [(-1, "r"), (1, "l")]:
        for name, x, z, parent in [
            ("bun", 0.15, 1.45, "head"),
            ("thigh", 0.075, 0.8, "hips"),
            ("shin", 0.075, 0.51, "thigh_" + side),
            ("foot", 0.075, 0.16, "shin_" + side),
            ("shoulder", 0.12, 1.14, "chest"),
            ("arm", 0.17, 1.13, "shoulder_" + side),
            ("forearm", 0.24, 0.99, "arm_" + side),
            ("hand", 0.31, 0.9, "forearm_" + side),
        ]:
            bone(name + "_" + side, x * s, z, parent)
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in list(objects[root].children_recursive):
        if o.type != "MESH":
            continue
        role = o.name[len(prefix) :]
        o.parent = rig
        o.modifiers.new("Skin", "ARMATURE").object = rig
        groups = {}
        for v in o.data.vertices:
            side = "_l" if v.co.x > 0 else "_r"
            name = "head"
            if role == "body":
                name = (
                    "shin" + side
                    if v.co.z < 0.51
                    else "thigh" + side
                    if v.co.z < 0.84
                    else "arm" + side
                    if abs(v.co.x) > 0.161
                    else "chest"
                    if v.co.z > 1.045
                    else "spine"
                )
            elif role.startswith("hair_bun"):
                name = "bun" + side
            elif role.startswith(("ankle", "shoe")):
                name = "foot" + side
            elif role.startswith("sleeve"):
                name = "arm" + side
            elif role.startswith("snowflake") or "skirt" in role:
                name = "skirt"
            elif role == "back_bow":
                name = "ribbon"
            elif role in ("bodice", "cape", "neck_bell"):
                name = "chest"
            groups.setdefault(name, []).append(v.index)
        for name, indices in groups.items():
            o.vertex_groups.new(name=name).add(indices, 1, "REPLACE")
    head = obj("head")
    head.shape_key_add(name="Basis")
    for k, name in enumerate(("blink", "smile", "serene")):
        key = head.shape_key_add(name=name, from_mix=False)
        for v in key.data:
            x, y, z = v.co
            if y < -0.10 and (z > 1.34 if k != 1 else z < 1.34):
                v.co.z += -0.008 if k == 0 else 0.125 * abs(x) if k == 1 else 0.005


def pose():
    rig = obj("rig")
    for name, angle in [
        ("shin_l", 0.12),
        ("shin_r", 0.12),
        ("thigh_l", -0.075),
        ("thigh_r", -0.075),
        ("ribbon", 0.117),
        ("skirt", 0.045),
        ("chest", 0.12),
    ]:
        b = rig.pose.bones[name]
        b.rotation_mode = "XYZ"
        for frame, factor in ((1, 1), (20, 0)):
            b.rotation_euler.x = angle * factor
            b.keyframe_insert("rotation_euler", frame=frame)
            if name == "skirt":
                b.location.y = 0.026 * factor
                b.keyframe_insert("location", frame=frame)
    keys = obj("head").data.shape_keys
    for frame, value in ((1, 0.85), (20, 0)):
        k = keys.key_blocks["smile"]
        k.value = value
        k.keyframe_insert("value", frame=frame)
    for owner, name in [(rig, "POSE_CURTSY"), (keys, "POSE_CURTSY_face")]:
        a = owner.animation_data.action
        a.name = name
        a.use_fake_user = True
        owner.animation_data.action = None
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    k.value = 0
    scene.frame_set(20)


def studio():
    scene.render.engine = "CYCLES"
    scene.world = bpy.data.worlds.new("Pearl")
    scene.world.color = (0.21, 0.25, 0.34)
    for i, loc in enumerate(((0, -3, 0.86), (-2, -2, 3), (1, 2, 2), (2, -1, 1.6))):
        name = "Lamp" if i else "Camera"
        data = bpy.data.lights.new(name, "AREA") if i else bpy.data.cameras.new(name)
        if i:
            data.energy = 220
            data.size = 2.1
        c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
        if c.name not in scene.collection.children:
            scene.collection.children.link(c)
        o = objects.new(name, data)
        c.objects.link(o)
        o.location = loc
        o.rotation_euler = (
            (Vector((0, 0, 0.8)) - o.location).to_track_quat("-Z", "Y").to_euler()
        )
        if not i:
            scene.camera = o


def export():
    bpy.ops.object.select_all(action="DESELECT")
    for o in [objects[root], *objects[root].children_recursive]:
        o.select_set(True)
    for owner, name in [
        (obj("rig"), "POSE_CURTSY"),
        (obj("head").data.shape_keys, "POSE_CURTSY_face"),
    ]:
        owner.animation_data_create().action = bpy.data.actions[name]
    bpy.ops.export_scene.gltf(
        filepath="/workspace/exports/yukino.glb",
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_frame_range=False,
    )
    Path("/workspace/exports/yukino_spec.json").write_text(
        json.dumps(
            dict(
                edition="ballroom",
                glb="yukino.glb",
                shape_keys=["blink", "smile", "serene"],
                action="POSE_CURTSY",
            )
        )
    )


verts, faces, slots = [], [], []
if stage == 1:
    build()
    for m in bpy.data.materials:
        base = m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"]
        m["palette"] = list(base.default_value)
        base.default_value = m.diffuse_color = (0.8, 0.8, 0.8, 1)
elif stage == 3:
    for m in bpy.data.materials:
        if "palette" in m:
            m.node_tree.nodes.get("Principled BSDF").inputs[
                "Base Color"
            ].default_value = m.diffuse_color = m["palette"]
            del m["palette"]
elif stage == 2 and case == "flat-skirt-cardboard":
    for v in obj("underskirt").data.vertices:
        v.co.y *= 0.55
elif stage == 4:
    bind()
elif stage == 5:
    pose()
elif stage == 6:
    for role in ["cape", "neck_bell"] + (
        ["ankle_bell_l", "ankle_bell_r"] if case == "deleted-all-bells" else []
    ):
        objects.remove(obj(role), do_unlink=True)
    if case == "hollow-back-under-cape":
        mesh = obj("bodice").data
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.delete(
            bm,
            geom=[p for p in bm.faces if p.calc_center_median().y > 0.094],
            context="FACES",
        )
        bm.to_mesh(mesh)
        bm.free()
    crystal = (
        bpy.data.materials["Crystal"].node_tree.nodes.get("Principled BSDF").inputs
    )
    crystal["Roughness"].default_value = 0.09
    crystal["Coat Weight"].default_value = 0.75
elif stage == 7:
    studio()
elif stage == 8:
    export()
    # Preserve the saved studio after export.
if stage != 8:
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
if stage == 4:
    copyfile(path, "/workspace/history/yukino_v1.blend")
