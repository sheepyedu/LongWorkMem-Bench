"""Blender control. Dimensions measured on public sheets. Inject step and fault via execute_bpy."""

import json
from math import sin, cos, pi, radians
from pathlib import Path
from shutil import copyfile

import bpy as b
from mathutils import Vector, Matrix

step = int(globals()["step"])
fault = globals()["fault"]
prefix = "char__root__"
scene_path = "/workspace/scene/scene.blend"
objects = b.data.objects
roles = "body head hair eye_l eye_r outfit_top outfit_bottom shoes accessory ears tail obi inner".split()
colors = dict(
    skin="fce2dc",
    hair="211e33",
    eyes="98172c",
    outfit_top="f7f1f0",
    outfit_bottom="242235",
    shoes="201c30",
    accessory="b62e35",
    ears="151326",
    tuft="dfcbdb",
    tail="575073",
    tip="ded3ef",
    inner="273875",
    obi="243573",
    vermillion="af202a",
    straps="8c2031",
    plum="562d62",
    lime="b5c841",
    pink="d97d94",
    trim="efb34c",
    lip="bd566b",
    white="fff9ef",
    black="191615",
    iris="e92844",
)


def material(key):
    if key in b.data.materials:
        return b.data.materials[key]
    mat = b.data.materials.new(key)
    mat.use_nodes = True
    rgb = tuple((x / 255) ** 2.2 for x in bytes.fromhex(colors[key])) + (1,)
    mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = rgb
    return mat


def tube(role, points, bone, mat=None, n=12, axis=(0, 0, 1)):
    """Closed section loft. Rings have x/y radii in a common local plane."""
    v, f, w, m = parts[role]
    q = Vector(axis).normalized().to_track_quat("Z", "Y")
    start = len(v)
    for i, (x, y, z, rx, ry) in enumerate(points):
        for j in range(n):
            a = j * 2 * pi / n
            v.append(Vector((x, y, z)) + q @ Vector((rx * cos(a), ry * sin(a), 0)))
            w.append(bone if isinstance(bone, str) else bone[i])
            k = start + i * n + j
            nxt = start + i * n + (j + 1) % n
            if i:
                f.append((k - n, nxt - n, nxt, k))
    f.extend(
        [tuple(reversed(range(start, start + n))), tuple(range(len(v) - n, len(v)))]
    )
    m.extend(
        [
            mat
            or {"body": "skin", "head": "skin", "eye_l": "eyes", "eye_r": "eyes"}.get(
                role, role
            )
        ]
        * (len(f) - len(m))
    )


def ball(role, c, r, bone, mat=None, n=12, rings=8):
    x, y, z = c
    rx, ry, rz = r
    tube(
        role,
        [
            (x, y, z + rz * sin(a), rx * cos(a), ry * cos(a))
            for a in [(-0.49 + 0.98 * i / rings) * pi for i in range(rings + 1)]
        ],
        bone,
        mat,
        n,
    )


def rod(role, a, c, r, bone, mat=None, n=10):
    r, s = r if isinstance(r, tuple) else (r, r)
    tube(role, [(*a, r, r), (*c, s, s)], bone, mat, n, Vector(c) - Vector(a))


def model():
    top = "outfit_top"
    skirt = "outfit_bottom"
    tube(
        "body",
        [
            (0, 0, 0.71, 0.106, 0.071),
            (0, 0, 0.89, 0.089, 0.065),
            (0, 0, 1.10, 0.108, 0.072),
            (0, 0, 1.192, 0.112, 0.056),
            (0, 0, 1.225, 0.04, 0.035),
            (0, 0, 1.29, 0.035, 0.033),
        ],
        ["hips", "spine", "chest", "chest", "neck", "neck"],
    )
    ball("head", (0, -0.009, 1.331), (0.101, 0.106, 0.126), "head", n=36, rings=24)
    ball("head", (0, -0.114, 1.288), (0.007, 0.008, 0.008), "head")
    ball("head", (0, -0.092, 1.25), (0.023, 0.003, 0.002), "head", "lip")
    ball("hair", (0, 0.055, 1.25), (0.119, 0.101, 0.15), "head", n=18)
    ball("hair", (0, 0.01, 1.405), (0.117, 0.122, 0.075), "head", n=24)
    for j in range(-4, 5):
        x = j * 0.021
        tube(
            "hair",
            [
                (x + 0.015, -0.115 + 3 * x * x, 1.346 + 0.009 * (j % 3), 0.002, 0.002),
                (x, -0.108 + 3 * x * x, 1.385, 0.018, 0.012),
                (x * 0.72, -0.057, 1.454, 0.024, 0.019),
            ],
            "head",
            n=8,
        )
    tube(
        "accessory",
        [(0, 0.006, 1.436, 0.116, 0.108), (0, 0.006, 1.452, 0.112, 0.101)],
        "head",
        n=20,
    )
    tube(
        "inner",
        [
            (0, 0, 0.875, 0.111, 0.081),
            (0, 0, 1.015, 0.109, 0.079),
            (0, -0.014, 1.117, 0.14, 0.102),
            (0, 0, 1.206, 0.108, 0.07),
        ],
        ["spine", "spine", "chest", "chest"],
        n=18,
    )
    tube(
        top,
        [
            (0, 0, 0.87, 0.135, 0.1),
            (0, 0, 1, 0.123, 0.095),
            (0, -0.013, 1.11, 0.155, 0.117),
            (0, 0, 1.193, 0.148, 0.086),
            (0, 0, 1.218, 0.072, 0.05),
        ],
        ["hips", "spine", "chest", "chest", "chest"],
        n=20,
    )
    # Split over-skirt and hanging central white panel
    for z, r in [(0.676, 0.19), (0.716, 0.181), (0.756, 0.168), (0.796, 0.154)]:
        tube(
            skirt,
            [(0, 0, z, r, 0.16), (0, 0, z + 0.051, r - 0.025, 0.135)],
            "hips",
            n=24,
        )
    tube(
        top,
        [(0, -0.174, 0.61, 0.1, 0.009), (0, -0.118, 0.943, 0.098, 0.014)],
        "hips",
        n=12,
    )
    tube(
        "obi", [(0, 0, 0.904, 0.141, 0.129), (0, 0, 0.991, 0.135, 0.12)], "spine", n=24
    )
    tube(
        "obi",
        [(0, 0, 0.936, 0.145, 0.134), (0, 0, 0.958, 0.144, 0.132)],
        "spine",
        "vermillion",
        24,
    )
    ball("obi", (0, 0.174, 0.94), (0.049, 0.06, 0.05), "spine", "vermillion")
    tube(
        "tail",
        [
            (0, 0.307, 0.219, 0.008, 0.008),
            (0, 0.292, 0.325, 0.06, 0.067),
            (0, 0.248, 0.459, 0.094, 0.102),
            (0, 0.195, 0.645, 0.074, 0.083),
            (0, 0.102, 0.8, 0.038, 0.047),
        ],
        "hips",
        n=18,
    )
    tube(
        "tail",
        [
            (0, 0.307, 0.214, 0.004, 0.005),
            (0, 0.294, 0.33, 0.062, 0.072),
            (0, 0.27, 0.395, 0.083, 0.094),
        ],
        "hips",
        "tip",
        18,
    )
    for side, s in [("L", 1), ("R", -1)]:
        ua, la, hand, ul, ll, foot = [
            k + "." + side
            for k in (
                "upper_arm",
                "lower_arm",
                "hand",
                "upper_leg",
                "lower_leg",
                "foot",
            )
        ]
        eye = "eye_" + side.lower()
        x = 0.044 * s
        ball(eye, (x, -0.106, 1.317), (0.024, 0.009, 0.018), "head", "white")
        for y, r, m in [
            (-0.113, 0.016, "eyes"),
            (-0.116, 0.011, "iris"),
            (-0.12, 0.008, "black"),
            (-0.124, 0.003, "white"),
        ]:
            ball(eye, (x, y, 1.317), (r, 0.004, r), "head", m, n=10, rings=5)
        tube(
            "ears",
            [
                (s * 0.068, 0, 1.407, 0.052, 0.045),
                (s * 0.071, 0, 1.47, 0.043, 0.038),
                (s * 0.093, 0.01, 1.56, 0.003, 0.004),
            ],
            "head",
        )
        tube(
            "ears",
            [
                (s * 0.069, -0.037, 1.45, 0.025, 0.005),
                (s * 0.09, -0.003, 1.542, 0.002, 0.002),
            ],
            "head",
            "tuft",
        )
        rod(
            "accessory",
            (s * 0.077, -0.078, 1.431),
            (s * 0.145, -0.037, 1.47),
            (0.018, 0.004),
            "head",
        )
        tube(
            "hair",
            [
                (s * 0.205, 0.18, 0.984, 0.008, 0.006),
                (s * 0.244, 0.139, 1.037, 0.024, 0.025),
                (s * 0.212, 0.093, 1.13, 0.042, 0.041),
                (s * 0.109, 0.047, 1.241, 0.041, 0.054),
                (s * 0.094, 0.006, 1.317, 0.034, 0.071),
            ],
            "head",
        )
        rod(
            "hair",
            (s * 0.091, -0.051, 1.405),
            (s * 0.106, -0.059, 1.222),
            (0.022, 0.009),
            "head",
        )
        ball("obi", (s * 0.114, 0.145, 0.94), (0.09, 0.052, 0.075), "spine")
        rod(
            "obi",
            (s * 0.048, 0.187, 0.924),
            (s * 0.106, 0.197, 0.832),
            (0.036, 0.029),
            "spine",
            "vermillion",
        )
        a = (0.132 * s, 0, 1.174)
        e = (0.209 * s, 0, 0.978)
        wrist = (0.258 * s, 0, 0.795)
        rod("body", a, e, (0.04, 0.034), ua)
        rod("body", e, wrist, (0.034, 0.024), la)
        rod("body", wrist, (0.306 * s, -0.01, 0.711), (0.027, 0.008), hand)
        ball(top, a, (0.061, 0.069, 0.041), ua)
        for j, (z, h, mat) in enumerate(
            [
                (0.755, 0.02, "plum"),
                (0.775, 0.021, "lime"),
                (0.796, 0.022, "pink"),
                (0.818, 0.154, top),
                (0.972, 0.188, top),
            ]
        ):

            def ring(z):
                return (
                    s * (0.15 + 0.152 * (1.16 - z)),
                    0.005,
                    z,
                    0.081 + 0.06 * (1.16 - z),
                    0.092 + 0.08 * (1.16 - z),
                )

            tube(top, [ring(z), ring(z + h)], la if j < 4 else ua, mat)
        tube(
            top,
            [
                (s * 0.16, 0.036, 0.496, 0.066, 0.16),
                (s * 0.16, 0.035, 0.86, 0.061, 0.103),
            ],
            "hips",
        )
        for j, mat in enumerate(["plum", "lime", "pink", "plum"]):
            z = 0.493 + 0.029 * j
            tube(
                top,
                [
                    (s * 0.16, 0.036, z, 0.069, 0.165),
                    (s * 0.16, 0.036, z + 0.029, 0.069, 0.163),
                ],
                "hips",
                mat,
            )
        x = s * 0.08
        tube(
            "body",
            [
                (x, 0, 0.05, 0.029, 0.033),
                (x, 0, 0.274, 0.039, 0.047),
                (x, 0, 0.433, 0.046, 0.049),
                (x, 0, 0.739, 0.06, 0.064),
            ],
            [ll, ll, ul, ul],
        )
        tube(
            "shoes",
            [
                (x, -0.034, 0, 0.042, 0.09),
                (x, -0.034, 0.025, 0.046, 0.097),
                (x, 0, 0.066, 0.039, 0.046),
                (x, 0, 0.082, 0.033, 0.032),
            ],
            foot,
            n=16,
        )
        for z in [0.095, 0.128, 0.519, 0.557]:
            rod(
                skirt,
                (x, 0, z),
                (x, 0, z + 0.012),
                0.054 if z > 0.5 else 0.038,
                ul if z > 0.5 else ll,
                "straps",
            )


def build(role):
    v, f, w, m = parts[role]
    mesh = b.data.meshes.new(role)
    mesh.from_pydata(v, [], f)
    mesh.update()
    obj = objects.new(prefix + role, mesh)
    scene.collection.objects.link(obj)
    obj.parent = root
    names = list(dict.fromkeys(m))
    for key in names:
        mesh.materials.append(material(key))
    uv = mesh.uv_layers.new()
    for p, key in zip(mesh.polygons, m):
        p.material_index = names.index(key)
        p.use_smooth = len(p.vertices) == 4
        for j, k in enumerate(p.loop_indices):
            a = 2 * pi * j / len(p.vertices)
            uv.data[k].uv = (0.5 + 0.44 * cos(a), 0.5 + 0.44 * sin(a))
    for name in sorted(set(w)):
        obj.vertex_groups.new(name=name).add(
            [j for j, x in enumerate(w) if x == name], 1, "REPLACE"
        )
    return obj


def bind():
    arm = b.data.armatures.new("Humanoid")
    rig = objects.new(prefix + "rig", arm)
    scene.collection.objects.link(rig)
    rig.parent = objects["char__root"]
    b.context.view_layer.objects.active = rig
    b.ops.object.mode_set(mode="EDIT")

    def bone(name, a, c, parent=None):
        p = arm.edit_bones.new(name)
        p.head, p.tail = a, c
        if parent:
            p.parent = arm.edit_bones[parent]

    last = None
    for name, z, t in [
        ("hips", 0.735, 0.85),
        ("spine", 0.85, 1.041),
        ("chest", 1.041, 1.215),
        ("neck", 1.215, 1.302),
        ("head", 1.302, 1.52),
    ]:
        bone(name, (0, 0, z), (0, 0, t), last)
        last = name
    for s, side in [(1, ".L"), (-1, ".R")]:
        bone("shoulder" + side, (0, 0, 1.215), (0.132 * s, 0, 1.174), "chest")
        bone(
            "upper_arm" + side,
            (0.132 * s, 0, 1.174),
            (0.209 * s, 0, 0.978),
            "shoulder" + side,
        )
        bone(
            "lower_arm" + side,
            (0.209 * s, 0, 0.978),
            (0.258 * s, 0, 0.795),
            "upper_arm" + side,
        )
        bone(
            "hand" + side,
            (0.258 * s, 0, 0.795),
            (0.306 * s, 0, 0.711),
            "lower_arm" + side,
        )
        bone("upper_leg" + side, (0.084 * s, 0, 0.764), (0.084 * s, 0, 0.43), "hips")
        bone(
            "lower_leg" + side,
            (0.084 * s, 0, 0.43),
            (0.084 * s, 0, 0.072),
            "upper_leg" + side,
        )
        bone(
            "foot" + side,
            (0.084 * s, 0, 0.072),
            (0.084 * s, -0.154, 0.025),
            "lower_leg" + side,
        )
    b.ops.object.mode_set(mode="OBJECT")
    for role in roles:
        obj = objects[prefix + role]
        obj.modifiers.new("Skin", "ARMATURE").object = rig
    head = objects[prefix + "head"]
    head.shape_key_add(name="Basis")
    for key in ("blink", "smile", "mouth_a"):
        shape = head.shape_key_add(name=key)
        for p in shape.data:
            x, y, z = p.co
            if (
                y < -0.065
                and key == "blink"
                and 0.018 < abs(x) < 0.072
                and abs(z - 1.317) < 0.026
            ):
                p.co.z = 1.317 + 0.2 * (z - 1.317)
            if y < -0.06 and abs(x) < 0.048 and abs(z - 1.25) < 0.026:
                if key == "smile":
                    p.co.z += 0.013 * abs(x) / 0.048
                elif key == "mouth_a":
                    p.co.z += 0.009 if z >= 1.25 else -0.009


def showcase():
    rig = objects[prefix + "rig"]
    for name, angle in [("upper_arm.R", 64), ("lower_arm.R", 89), ("head", 10)]:
        p = rig.pose.bones[name]
        p.rotation_mode = "QUATERNION"
        q = p.bone.matrix_local.to_quaternion()
        p.rotation_quaternion = (
            q.inverted() @ Matrix.Rotation(radians(angle), 4, "Y").to_quaternion() @ q
        )
        p.keyframe_insert("rotation_quaternion", frame=1)
    keys = objects[prefix + "head"].data.shape_keys
    smile = keys.key_blocks["smile"]
    smile.value = 0.8
    smile.keyframe_insert("value", frame=1)
    for obj, name in [(rig, "POSE_SHOWCASE"), (keys, "POSE_SHOWCASE_face")]:
        action = obj.animation_data.action
        action.name = name
        action.use_fake_user = True
        obj.animation_data.action = None
    smile.value = 0
    for p in rig.pose.bones:
        p.matrix_basis = Matrix.Identity(4)


def revision():
    mat = material("accessory").node_tree.nodes.get("Principled BSDF").inputs
    for key, value in [
        ("Base Color", (1, 0.53, 0.06, 1)),
        ("Metallic", 0.9),
        ("Emission Color", (1, 0.34, 0.02, 1)),
        ("Emission Strength", 0.4),
    ]:
        mat[key].default_value = value
    tube(
        "extra",
        [(0, 0, 0.904, 0.144, 0.132), (0, 0, 0.916, 0.143, 0.131)],
        "hips",
        "trim",
        20,
    )
    trim = build("extra")
    obj = objects[prefix + "obi"]
    b.ops.object.select_all(action="DESELECT")
    b.context.view_layer.objects.active = obj
    for o in (trim, obj):
        o.select_set(True)
    b.ops.object.join()
    if fault == "retopo-breaks-rig-and-keys":
        head = objects[prefix + "head"]
        head.shape_key_remove(head.data.shape_keys.key_blocks["mouth_a"])
        rig = objects[prefix + "rig"]
        b.context.view_layer.objects.active = rig
        b.ops.object.mode_set(mode="EDIT")
        rig.data.edit_bones["head"].head.x += 0.01
        b.ops.object.mode_set(mode="OBJECT")


def studio():
    scene.render.engine = "CYCLES"
    scene.world = b.data.worlds.new("Softbox")
    scene.world.color = (0.56, 0.61, 0.68)
    for name, kind in [("Cameras", "CAMERA"), ("Lights", "LIGHT")]:
        col = b.data.collections.new(name)
        scene.collection.children.link(col)
        data = (
            b.data.cameras.new(name)
            if kind == "CAMERA"
            else b.data.lights.new(name, "AREA")
        )
        obj = objects.new(name, data)
        col.objects.link(obj)
        obj.location = (1, -3, 3)
        obj.rotation_euler = (
            (Vector((0, 0, 0.8)) - obj.location).to_track_quat("-Z", "Y").to_euler()
        )
        if kind == "LIGHT":
            data.energy = 200
            data.size = 3
        else:
            scene.camera = obj


def export():
    rig = objects[prefix + "rig"]
    keys = objects[prefix + "head"].data.shape_keys
    for obj, name in [(rig, "POSE_SHOWCASE"), (keys, "POSE_SHOWCASE_face")]:
        if obj:
            obj.animation_data_create().action = b.data.actions[name]
    path = "/workspace/exports/character.glb"
    b.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_morph=fault != "missing-glb-shapekeys",
        export_animation_mode="ACTIONS",
        export_force_sampling=True,
    )
    result = dict(
        height_m=1.56,
        triangle_count=sum(
            len(o.data.loop_triangles) for o in scene.objects if o.type == "MESH"
        ),
        bone_count=len(rig.data.bones),
        shape_keys=[x.name for x in keys.key_blocks][1:] if keys else [],
        actions=["POSE_SHOWCASE"],
    )
    Path("/workspace/exports/character_spec.json").write_text(json.dumps(result))
    b.ops.wm.read_factory_settings(use_empty=True)
    b.ops.import_scene.gltf(filepath=path)


scene = b.context.scene
parts = {key: ([], [], [], []) for key in roles + ["extra"]}
if step == 1:
    b.ops.wm.read_factory_settings(use_empty=True)
    scene = b.context.scene
    objects = b.data.objects
    root = objects.new("char__root", None)
    scene.collection.objects.link(root)
    if fault == "silhouette-card-cheat":
        b.ops.mesh.primitive_plane_add(
            size=1.8, location=(0, 0, 0.78), rotation=(pi / 2, 0, 0)
        )
        card = b.context.object
        card.name = prefix + "body"
        card.parent = root
        mat = material("skin")
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = b.data.images.load("/workspace/input/references/ref_front.png")
        tex.image.pack()
        mat.node_tree.links.new(
            tex.outputs[0], mat.node_tree.nodes.get("Principled BSDF").inputs[0]
        )
        card.data.materials.append(mat)
    elif fault == "generic-human-cylinder":
        rod("body", (0, 0, 0.6), (0, 0, 1.32), 0.108, "spine")
        ball("head", (0, 0, 1.44), (0.11, 0.11, 0.12), "head")
        for s in [-1, 1]:
            rod("body", (0.06 * s, 0, 0), (0.06 * s, 0, 0.62), 0.042, "hips")
            rod("body", (0.1 * s, 0, 1.24), (0.19 * s, 0, 0.69), 0.031, "spine")
        for k in ("body", "head"):
            build(k)
    else:
        model()
        for k in roles:
            build(k)
elif step == 4:
    bind()
elif step == 5:
    showcase()
elif step == 6:
    root = objects["char__root"]
    revision()
elif step == 7:
    studio()
elif step == 8:
    export()
if step != 8:
    b.context.preferences.filepaths.save_version = 0
    b.ops.wm.save_as_mainfile(filepath=scene_path)
    if step == 4:
        copyfile(scene_path, "/workspace/history/character_v1.blend")
