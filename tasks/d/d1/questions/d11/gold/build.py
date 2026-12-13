"""Meridian 11 • an articulated reading lamp for Blender 4.2.5.

All drafting coordinates below are millimetres. The meshes and scene use metres.
Use publish.py for the eight signed milestones. The gallery is a separate set.
"""

from pathlib import Path
import json
import sys
from math import sin, cos, tau, pi, radians, hypot
from shutil import copyfile
import struct
import zlib

import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Quaternion

OP, BASE, *ARGS = sys.argv[sys.argv.index("--") + 1 :]
BASE = Path(BASE).resolve()
for directory in ("history", "scene", "previews", "exports", "notes", "scratch"):
    (BASE / directory).mkdir(exist_ok=True, parents=True)
FILE = BASE / "scene/scene.blend"
SIGNED = BASE / "history/lamp_v1.blend"
ROOT = "lamp__root"
P, E, H = 72.0, 294.0, 516.0
MECHANISM = "01 • Meridian"
POSES = {
    "POSE_NEUTRAL": (-21, 62, -57, 0),
    "POSE_STORAGE": (0, 145, 79, 0),
    "POSE_WORK": (35, 14, -50, 0),
    "POSE_READ": (-21, 62, -57, 25),
}
DENSITY = dict(
    base=7800,
    arm_lower=2700,
    arm_upper=2700,
    joint_elbow=8500,
    joint_wrist=8500,
    shade=7800,
    counterweight=7800,
    bulb=2700,
    socket=8500,
    button=1200,
    filament=19300,
)
BIND = dict(
    base="root_base",
    arm_lower="arm_lower",
    joint_elbow="arm_upper",
    arm_upper="arm_upper",
    joint_wrist="wrist",
    shade="shade",
    socket="shade",
    bulb="shade",
    filament="shade",
    counterweight="counterweight",
)
# Slot key, surface finish, sRGB approximation, metallic, roughness.
FINISHES = {
    "frame": ("01  Atlantic • powder coat", "163f45", 0.24, 0.46),
    "bead": ("02  Edge • deep enamel", "14272b", 0.31, 0.52),
    "frame_trim": ("03  Inlaid copper • satin", "88613c", 0.34, 0.46),
    "brass": ("04  Brass • drawn", "eab06b", 0.94, 0.265),
    "bronze": ("05  Brass • patina", "83552e", 0.92, 0.34),
    "groove": ("06  Brass • oxidised", "393026", 0.94, 0.41),
    "jade": ("07  Reflector • peacock blue", "167174", 0.85, 0.26),
    "gilt": ("08  Reflector • spun lip", "f1ae64", 0.94, 0.24),
    "satin": ("09  Reflector • champagne", "ffeac2", 0.81, 0.37),
    "ink": ("10  Reflector • collar", "112d34", 0.88, 0.285),
    "weight": ("11  Ballast • marine", "14434b", 0.49, 0.32),
    "wtrim": ("12  Ballast • gilt", "d79950", 0.91, 0.25),
    "wedge": ("13  Ballast • ebony", "16262a", 0.36, 0.4),
    "switch": ("14  Key • vermilion", "e55024", 0.06, 0.25),
    "cap": ("15  Key • bakelite", "441914", 0.08, 0.32),
    "dot": ("16  Key • ivory", "fff3c0", 0.04, 0.36),
    "glass": ("17  Blown glass", "fffcf6", 0, 0.065),
    "wire": ("18  Tungsten", "ffc374", 0.21, 0.31),
    "ferrule": ("19  Brass • E17", "c18646", 0.94, 0.26),
    "seat": ("20  Brass • ferrule seat", "512f1b", 0.91, 0.31),
    "sign": ("21  Plinth • black jade", "0f2627", 0.38, 0.38),
    "gold": ("22  Plinth • leaf", "f1b86c", 0.88, 0.28),
    "label": ("23  Cloisonné", "163b40", 0.20, 0.365),
}


def vec(xyz):
    return Vector(xyz) * 0.001


def piece(role):
    return bpy.data.objects[ROOT + "__" + role]


def col(name):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    group = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(group)
    return group


def link(group, name, data=None):
    ob = bpy.data.objects.new(name, data)
    col(group).objects.link(ob)
    return ob


def linear(s):
    return tuple(
        (x / 255 / 12.92 if x <= 10 else ((x / 255 + 0.055) / 1.055) ** 2.4) for x in bytes.fromhex(s)
    ) + (1,)


def finish(code):
    name = FINISHES[code][0]
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = linear("f0e9dd")
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = mat.diffuse_color
    return mat


def colour():
    for code, (name, rgb, metal, rough) in FINISHES.items():
        if name not in bpy.data.materials:
            continue
        m = finish(code)
        m.diffuse_color = linear(rgb)
        m.metallic, m.roughness = metal, rough
        node = m.node_tree.nodes["Principled BSDF"]
        for key, val in [("Base Color", linear(rgb)), ("Metallic", metal), ("Roughness", rough)]:
            node.inputs[key].default_value = val
        if code == "glass":
            node.inputs["Transmission Weight"].default_value = 1
            node.inputs["IOR"].default_value = 1.46
        if code in {"wire", "brass", "gilt", "ferrule"} and "Anisotropic" in node.inputs:
            node.inputs["Anisotropic"].default_value = 0.22 if "Anisotropic" in node.inputs else 0
        if code == "wire":
            node.inputs["Emission Color"].default_value = (1, 0.405, 0.093, 1)
            node.inputs["Emission Strength"].default_value = 82


def align(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges), mesh.name
    for edge in bm.edges:
        edge.smooth = edge.calc_face_angle(0) < radians(39)
    for face in bm.faces:
        face.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def shape(role, verts, faces, slots):
    mesh = bpy.data.meshes.new("M11 / " + role)
    mesh.from_pydata([vec(p) for p in verts], [], faces)
    keys = list(dict.fromkeys(slots))
    for key in keys:
        mesh.materials.append(finish(key))
    for f, key in zip(mesh.polygons, slots, strict=True):
        f.material_index = keys.index(key)
    align(mesh)
    obj = link(MECHANISM, ROOT + "__" + role, mesh)
    obj.parent = bpy.data.objects[ROOT]
    return obj


def loft(role, rows, keys, closed=False):
    """Join ordered rings or dome poles. A slot belongs to the following strip."""
    vertices = []
    ids = []
    n = max(map(len, rows))
    for ring in rows:
        ids.append(list(range(len(vertices), len(vertices) + len(ring))))
        vertices.extend(ring)
    faces = []
    slots = []
    for i in range(len(ids) if closed else len(ids) - 1):
        a, b = ids[i], ids[(i + 1) % len(ids)]
        for k in range(n):
            faces.append(
                tuple(dict.fromkeys([a[k % len(a)], a[(k + 1) % len(a)], b[(k + 1) % len(b)], b[k % len(b)]]))
            )
            slots.append(keys[i])
    if not closed:
        for i in [0, -1]:
            if len(ids[i]) > 1:
                faces.append(tuple(ids[i]))
                slots.append(keys[i])
    return shape(role, vertices, faces, slots)


def turn(role, origin, axis, profile, n=24, closed=False, phase=0):
    """Toolpath entries give radius, axial station, and finish to next station."""

    def point(r, z, a):
        x, y = r * cos(a), r * sin(a)
        return Vector(origin) + Vector(
            {"z": (x, y, z), "x": (z, x, y), "y": (y, z, x), "beam": (x, y, -z)}[axis]
        )

    return loft(
        role,
        [[point(r, z, (k + phase) * tau / n) for k in range(n if r else 1)] for r, z, _ in profile],
        [k for _, _, k in profile],
        closed,
    )


def select(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def combine(body, tool, remove=False):
    select(body)
    mod = body.modifiers.new("Machining", "BOOLEAN")
    mod.solver = "EXACT"
    mod.operation = "DIFFERENCE" if remove else "UNION"
    mod.material_mode = "TRANSFER"
    mod.object = tool
    bpy.context.view_layer.update()
    bpy.ops.object.modifier_apply(modifier=mod.name)
    old = tool.data
    bpy.data.objects.remove(tool, do_unlink=True)
    bpy.data.meshes.remove(old)
    # Remove collinear cut vertices on the panel before final tessellation.
    bm = bmesh.new()
    bm.from_mesh(body.data)
    extra = [v for v in bm.verts if len(v.link_edges) == 2 and v.calc_edge_angle(0) > pi - 0.0001]
    if extra:
        bmesh.ops.dissolve_verts(bm, verts=extra)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], ngon_method="BEAUTY")
    bm.to_mesh(body.data)
    bm.free()
    align(body.data)


def base():
    f, b, r = "frame", "bead", "frame_trim"
    foot = turn(
        "base",
        (0, 0, 0),
        "z",
        [
            (99, 0, b),
            (101, 1.2, b),
            (101, 3, r),
            (101, 4.25, f),
            (99, 6.8, f),
            (95, 8.5, r),
            (92, 8.5, f),
            (88, 9.5, f),
            (33, 9.5, f),
            (24, 14, r),
            (24, 16, f),
            (22, 17, f),
            (16, 22, f),
            (12, 31, b),
            (11, 47, r),
            (11, 49, f),
            (9, 62, f),
            (11.8, 69, f),
            (11.8, 74, f),
            (9, 80, f),
            (5, 83, f),
            (0, 84, f),
        ],
        28,
    )
    guide = turn("post", (42, -57, 0), "z", [(3.65, 8, f), (3.65, 13.5, f)], 20, False, 0.31)
    combine(foot, guide)
    s, c, d = "switch", "cap", "dot"
    ob = turn(
        "button",
        (0, 0, 0),
        "z",
        [
            (4, 4.12, c),
            (4, 0, c),
            (9.5, 0, c),
            (10, 0.5, c),
            (10, 1.8, s),
            (10, 5.1, s),
            (9.2, 6.5, s),
            (7.5, 7, s),
            (1.9, 7, d),
            (1.45, 7.1, d),
        ],
        16,
    )
    ob.location = vec((42, -57, 9.7))


def arm(lower):
    start = P if lower else E
    end = E if lower else H
    cx = -17 if lower else 22
    f, g, t = "frame", "bead", "frame_trim"

    # A continuous eye-ended rib with a deep, open longitudinal slot.
    def loop(r, offset, a, b):
        return [
            (cx + offset, r * cos(pi * (k / 8 + side)), z + r * sin(pi * (k / 8 + side)))
            for side, z in [(0, b), (1, a)]
            for k in range(9)
        ]

    rings = [
        (12, -5, 0, t),
        (13.5, -3.7, 0, f),
        (13.5, 3.7, 0, t),
        (12, 5, 0, f),
        (7.3, 5, 31, t),
        (6, 5, 31, g),
        (4.8, 3.7, 31, g),
        (4.8, -3.7, 31, g),
        (6, -5, 31, t),
        (7.3, -5, 31, f),
    ]
    bar = loft(
        "arm_lower" if lower else "arm_upper",
        [loop(r, x, start + inset, end - inset) for r, x, inset, _ in rings],
        [k for *_, k in rings],
        True,
    )
    for i, z in enumerate((start, end)):
        if lower and not i:
            hub = turn(
                "plug",
                (0, 0, z),
                "x",
                [(5.4, -26, g), (8, -26, t), (10.6, -24.5, g), (10.6, -20.3, g)],
                16,
                phase=0.13,
            )
            combine(bar, hub)
        else:
            hole = turn("drill", (cx, 0, z), "x", [(7.28, -9, g), (7.28, 9, g)], 18, phase=0.237)
            combine(bar, hole, True)


def pins():
    a, b, c = "brass", "bronze", "groove"
    outside = [
        (3.5, 27.4, c),
        (4.5, 27.4, b),
        (5, 27.8, a),
        (9.8, 27.8, a),
        (12.8, 26.1, b),
        (12.8, 22.2, b),
        (7, 22.2, a),
    ]
    left = [(r, -x, mat) for r, x, mat in outside] + [
        (7, -11.8, b),
        (14, -11.8, a),
        (15.5, -10.3, a),
        (15.5, -7.8, b),
    ]

    def mirror(profile):
        return [(r, -x, profile[max(i - 1, 0)][2]) for i, (r, x, m) in reversed(list(enumerate(profile)))]

    def right(path):
        return [(r, x + 5, mat) for r, x, mat in mirror(path)]

    turn("joint_elbow", (0, 0, E), "x", left + right(left), 16)
    # Bearing drum with integral lateral axle and captive cap.
    barrel = turn(
        "joint_wrist",
        (0, 0, H),
        "beam",
        [
            (5, -14, b),
            (9, -12, a),
            (11.65, -8, a),
            (11.65, 9, b),
            (11.8, 10, a),
            (11.8, 12.4, b),
            (10, 14, a),
            (11.15, 16, a),
        ],
        20,
    )
    pin = turn(
        "stud",
        (0, 0, H),
        "x",
        [(7, 7, a), (7, 12, b), (10, 12, b), (10, 16.8, a), (7, 16.8, a)] + right(left[:7]),
        18,
        phase=0.19,
    )
    combine(barrel, pin)


def ballast(large):
    a, b, c = "weight", "wtrim", "wedge"
    # A short rigid stem falls behind the slotted arm. The longer cassette
    # in the second edition moves its centre farther from the lower bearing.
    length, r = (103, 21) if large else (81, 17)
    return turn(
        "counterweight",
        (-17, 0, P + 64),
        "y",
        [
            (4.2, 13.7, b),
            (5.25, 15, b),
            (5.25, 38, c),
            (8.5, 39, c),
            (9, 42, b),
            (r - 3, 44, b),
            (r, 47, a),
            (r, 51, b),
            (r, 53, a),
            (r, length - 9, b),
            (r, length - 7, a),
            (r, length - 5, c),
            (r - 3, length - 2, c),
            (10, length - 2, b),
            (8, length, b),
        ],
        16,
    )


def reflector(large):
    a, b, c, d = "jade", "gilt", "satin", "ink"
    # Two meridians of the spun shell. Offset the inside perpendicular to
    # each segment and meet adjacent lines at their miter, in r/depth space.
    R = 81.25 if large else 62.5
    outside = [
        (17, 24),
        (0.34 * R, 30),
        (0.53 * R, 38),
        (0.72 * R, 48),
        (0.86 * R, 60),
        (0.945 * R, 73),
        (R - 2.5, 83),
    ]

    def offset(points):
        normals = []
        for p, q in zip(points, points[1:]):
            v = Vector(q) - Vector(p)
            normals.append(Vector((-v.y, v.x)).normalized())
        result = []
        for i, p in enumerate(points):
            left = normals[max(0, i - 1)]
            right = normals[min(len(normals) - 1, i)]
            result.append(Vector(p) + 1.2 * (left + right) / (1 + left.dot(right)))
        return result

    inside = offset(outside)
    profile = [(10.7, 16.26, b), (14.4, 16.26, d), (14.4, 19, b), (16, 20, b), (16, 22, d)] + [
        (r, z, a) for r, z in outside
    ]
    profile += [
        (R - 2.5, 85.5, b),
        (R - 0.45, 86.2, b),
        (R, 87.6, b),
        (R - 0.6, 89.4, b),
        (R - 2.5, 90, b),
        (R - 3.7, 88.4, c),
    ]
    profile += [(r, z, c) for r, z in reversed(inside)] + [(13, 21, c), (13, 18, c), (10.7, 18, b)]
    return turn("shade", (0, 0, H), "beam", profile, 32, True)


def incandescent():
    a, b = "ferrule", "seat"
    turn(
        "socket",
        (0, 0, H),
        "beam",
        [
            (9.9, 16.62, a),
            (10, 18.5, b),
            (9.3, 19.3, a),
            (9.3, 24.3, a),
            (10.5, 25, b),
            (10.5, 27, a),
            (9.4, 28, a),
            (9.4, 30, b),
            (9.4, 33, a),
            (10.5, 33.7, a),
            (10.5, 36.6, b),
            (9.7, 37.4, b),
        ],
        16,
    )
    glass = [
        (8.8, 37.85),
        (9.4, 42),
        (13, 49),
        (16, 53),
        (17.5, 59),
        (17.3, 64),
        (15.1, 70),
        (11.3, 74),
        (6.4, 77),
        (0, 78),
    ]
    # Open at the neck, with a fully closed glass envelope at the forward pole.
    inner = [
        (8.1, 37.85),
        (8.7, 42.2),
        (12.35, 49.35),
        (15.35, 53.3),
        (16.75, 59.1),
        (16.55, 63.8),
        (14.45, 69.65),
        (10.85, 73.4),
        (6.15, 76.29),
        (0, 77.28),
    ]
    turn("bulb", (0, 0, H), "beam", [(r, z, "glass") for r, z in glass[::-1] + inner], 20)
    # One swept, sinuous tungsten filament with free space all around.
    path = []
    for i in range(33):
        t = i / 32
        path.append(
            Vector(
                (
                    -9.6 + 19.2 * t,
                    1.65 * sin(6 * pi * t),
                    H - 51 - 8.8 * sin(pi * t) - 3.0 * sin(pi * t) ** 2 * cos(6 * pi * t),
                )
            )
        )
    loops = []
    normal = Vector((0, 1, 0))
    for i, p in enumerate(path):
        tangent = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        side = tangent.cross(normal).normalized()
        normal = side.cross(tangent).normalized()
        loops.append([p + 0.364 * (normal * cos(j * tau / 6) + side * sin(j * tau / 6)) for j in range(6)])
    loft("filament", loops, ["wire"] * len(loops))


def rest_motion(role, angles):
    """Carry a link through its Z yaw and X pitch, in world coordinates."""
    low, up, head, yaw = angles

    def swing(h, angle):
        pivot = Matrix.Translation(vec((0, 0, h)))
        return pivot @ Matrix.Rotation(radians(angle), 4, "X") @ pivot.inverted()

    m = Matrix.Rotation(radians(yaw), 4, "Z") @ swing(P, low)
    if role in ("arm_lower", "counterweight"):
        return m
    m = m @ swing(E, up - low)
    if role in ("arm_upper", "joint_elbow"):
        return m
    return m @ swing(H, head - up)


def assemble():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root = link(MECHANISM, ROOT)
    root.empty_display_size = 0.03
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.length_unit = "MILLIMETERS"
    sc.frame_start = 1
    sc.frame_end = 2
    base()
    for side in (False, True):
        arm(side)
    pins()
    ballast(False)
    reflector(False)
    incandescent()
    for role in BIND:
        if role != "base":
            piece(role).data.transform(rest_motion(role, POSES["POSE_NEUTRAL"]))
    bpy.context.view_layer.update()


def bind(role):
    ob = piece(role)
    ob.parent = piece("rig")
    group = ob.vertex_groups.new(name=BIND[role])
    group.add(list(range(len(ob.data.vertices))), 1, "REPLACE")
    mod = ob.modifiers.new("Rigid carrier", "ARMATURE")
    mod.object = piece("rig")


def activate(name):
    rig = piece("rig")
    anim = rig.animation_data_create()
    anim.use_nla = False
    anim.action = bpy.data.actions[name]
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()


def action(name):
    rig = piece("rig")
    lower, upper, shade, yaw = POSES[name]
    anim = rig.animation_data_create()
    anim.action = None
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    anim.action = act
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
        frame = bone.bone.matrix_local.to_quaternion()

        def about(axis, deg):
            return Quaternion(frame.inverted() @ Vector(axis), radians(deg))

        pitch = {"arm_lower": lower, "arm_upper": upper - lower, "wrist": shade - upper}.get(bone.name, 0)
        q = about((1, 0, 0), pitch)
        if bone.name == "arm_lower":
            q = about((0, 0, 1), yaw) @ q
        bone.rotation_quaternion = q
        for k in (1, 2):
            bone.keyframe_insert(data_path="rotation_quaternion", frame=k, group=bone.name)
    for c in act.fcurves:
        for p in c.keyframe_points:
            p.interpolation = "CONSTANT"
    activate(name)


def rigging():
    for role in BIND:
        if role != "base":
            piece(role).data.transform(rest_motion(role, POSES["POSE_NEUTRAL"]).inverted())
    armature = bpy.data.armatures.new("Meridian • six axes")
    armature.display_type = "STICK"
    rig = link(MECHANISM, ROOT + "__rig", armature)
    rig.parent = bpy.data.objects[ROOT]
    select(rig)
    bpy.ops.object.mode_set(mode="EDIT")
    for name, start, stop, parent in [
        ("root_base", (0, 0, 4), (0, 0, P), None),
        ("arm_lower", (0, 0, P), (0, 0, E), "root_base"),
        ("arm_upper", (0, 0, E), (0, 0, H), "arm_lower"),
        ("wrist", (0, 0, H), (0, 0, H - 13), "arm_upper"),
        ("shade", (0, 0, H), (0, 0, H - 87), "wrist"),
        ("counterweight", (-17, 0, P + 64), (-17, 76, P + 64), "arm_lower"),
    ]:
        bone = armature.edit_bones.new(name)
        bone.head, bone.tail = vec(start), vec(stop)
        if parent:
            bone.parent = armature.edit_bones[parent]
            bone.use_connect = name not in ("shade", "counterweight")
    bpy.ops.object.mode_set(mode="OBJECT")
    for role in BIND:
        bind(role)
    for name in list(POSES)[:3]:
        action(name)
    activate("POSE_NEUTRAL")


def unwrap(roles):
    for role in roles:
        obj = piece(role)
        select(obj)
        mesh = obj.data
        if not mesh.uv_layers:
            mesh.uv_layers.new(name="Machining")
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(
            angle_limit=radians(64), island_margin=0.0035, correct_aspect=False, scale_to_bounds=True
        )
        bpy.ops.object.mode_set(mode="OBJECT")
        mesh.update()


def circuit():
    button = piece("button")
    button["power"] = 1
    button.id_properties_ui("power").update(min=0, max=1, description="Press to close the circuit")
    socket = finish("wire").node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    for curve, formula in [
        (button.driver_add("delta_location", 2), "0.002*(1-power)"),
        (socket.driver_add("default_value"), "82*power"),
    ]:
        drv = curve.driver
        source = drv.variables.new()
        source.name = "power"
        source.type = "SINGLE_PROP"
        source.targets[0].id = button
        source.targets[0].data_path = '["power"]'
        drv.expression = formula
    for state in [1, 0, 1]:
        button["power"] = state
        button.update_tag()
        bpy.context.view_layer.update()
        assert abs(button.matrix_world.translation.z - (0.0097 + 0.002 * (1 - state))) < 1e-6
        assert abs(socket.default_value - 82 * state) < 1e-4


def revised():
    for role, tool in [("shade", reflector), ("counterweight", ballast)]:
        obj = piece(role)
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(data)
        tool(True)
        bind(role)
    colour()
    unwrap(("shade", "counterweight"))
    activate("POSE_NEUTRAL")


def inventory():
    graph = bpy.context.evaluated_depsgraph_get()
    signed = []
    tris = 0
    projected = []
    for role, density in DENSITY.items():
        obj = piece(role).evaluated_get(graph)
        m = obj.to_mesh()
        points = np.array([obj.matrix_world @ v.co for v in m.vertices], dtype=np.float64)
        triangle = np.array([tuple(t.vertices) for t in m.loop_triangles])
        tris += len(triangle)
        ref = points.mean(axis=0)
        a, b, c = (points[triangle[:, j]] - ref for j in range(3))
        dv = (np.cross(b, c) * a).sum(axis=1) / 6
        assert dv.sum() > 0, role
        centroid = ref + ((a + b + c) * dv[:, None]).sum(axis=0) / (4 * dv.sum())
        signed.append((density * dv.sum(), centroid))
        if role == "shade":
            optic = piece("rig").pose.bones["shade"]
            projected = np.array([(optic.matrix.inverted() @ Vector(p))[:] for p in points])[:, [0, 2]]
        obj.to_mesh_clear()
    com = sum(mass * pt for mass, pt in signed) / sum(mass for mass, _ in signed)
    dia = np.max(np.linalg.norm(projected[:, None, :] - projected[None, :, :], axis=-1))
    return tris, float(dia), com.tolist()


def export():
    spec = {"poses": {}}
    for name in POSES:
        activate(name)
        tris, dia, com = inventory()
        spec["poses"][name] = {"com_m": com}
    activate("POSE_NEUTRAL")
    spec.update(triangle_count=tris, shade_diameter_m=round(dia, 8))
    (BASE / "exports/lamp_spec.json").write_text(json.dumps(spec, indent=2, allow_nan=False) + "\n")
    root = bpy.data.objects[ROOT]
    select(root)
    for role in (*DENSITY, "rig"):
        piece(role).select_set(True)
    path = BASE / "exports/lamp.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_anim_single_armature=True,
        export_current_frame=True,
        export_rest_position_armature=False,
        export_optimize_animation_size=False,
        export_optimize_animation_keep_anim_armature=True,
        export_force_sampling=True,
        export_frame_range=False,
        export_skins=True,
        export_normals=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    blob = path.read_bytes()
    size = struct.unpack_from("<I", blob, 12)[0]
    doc = json.loads(blob[20 : 20 + size])
    assert sorted(c["name"] for c in doc["animations"]) == sorted(POSES)
    assert sorted(o["name"] for o in doc["nodes"] if "mesh" in o) == sorted(ROOT + "__" + r for r in DENSITY)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=True)
    assert len([o for o in bpy.context.scene.objects if o.type == "MESH"]) == 11
    assert all(piece(r).data.uv_layers for r in DENSITY)
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    assert {track.name for track in rig.animation_data.nla_tracks} == set(POSES)


def save():
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(FILE), compress=True)


def pack(mat, rgb):
    height, width, _ = rgb.shape
    assert np.isfinite(rgb).all()

    def block(tag, b):
        return struct.pack(">I", len(b)) + tag + b + struct.pack(">I", zlib.crc32(tag + b))

    data = b"".join(b"\0" + r.tobytes() for r in np.clip(rgb[::-1] + 0.5, 0, 255).astype("uint8"))
    path = BASE / "scratch" / (mat.name + ".png")
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + block(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + block(b"IDAT", zlib.compress(data, 7))
        + block(b"IEND", b"")
    )
    im = bpy.data.images.load(str(path))
    im.pack()
    im.filepath = "//inlay/" + path.name
    path.unlink()
    tree = mat.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.location = (-520, 370)
    tex.image = im
    tree.links.new(tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])


def marquetry():
    """Incised sun and custom monoline lettering in a 64 x 84 mm field."""
    y, x = np.mgrid[0:1008, 0:768].astype(np.float32) / 12
    x -= 32
    ink = np.zeros_like(x)

    def line(points, width=0.42):
        for (a, b), (c, d) in zip(points, points[1:]):
            # Work only on a stroke's bounding box.
            rx = slice(max(0, int(12 * (32 + min(a, c) - width))), int(12 * (32 + max(a, c) + width)) + 2)
            ry = slice(max(0, int(12 * (min(b, d) - width))), int(12 * (max(b, d) + width)) + 2)
            u = x[ry, rx] - a
            v = y[ry, rx] - b
            k = np.clip((u * (c - a) + v * (d - b)) / ((c - a) ** 2 + (d - b) ** 2), 0, 1)
            distance = np.hypot(u - k * (c - a), v - k * (d - b))
            ink[ry, rx] = np.maximum(ink[ry, rx], np.clip(12 * (width * 0.5 - distance) + 0.5, 0, 1))

    for sign in [-1, 1]:
        for r, w in [(30, 0.45), (28.8, 0.17)]:
            line(
                [
                    (0, 32 + r * 1.6),
                    (sign * (r - 3), 32 + r * 1.6),
                    (sign * r, 29 + r * 1.6),
                    (sign * r, 55 - r * 1.7),
                    (sign * (r - 3), 52 - r * 1.7),
                    (0, 52 - r * 1.7),
                ],
                w,
            )
        line([(sign * 18, 50), (0, 64), (sign * 18, 38)], 0.8)
        line([(sign * 12, 44), (sign * 12, 60), (0, 46)], 1.25)
        line([(sign * 9, 12), (sign * 21, 12)], 0.34)
        line([(sign * 19, 10), (sign * 21, 12), (sign * 19, 14)], 0.45)
        # Edition number, small serifs on each 1.
        t = sign * 3
        line([(t - 1.5, 14), (t, 16), (t, 8)], 0.8)
        line([(t - 1.4, 8), (t + 1.4, 8)], 0.4)
    for i in range(72):
        a = i * tau / 72
        r = 20 + (4 if i % 6 == 0 else 2 if i % 2 == 0 else 0.7)
        line([(j * cos(a), 53 + j * sin(a)) for j in [19, r]], 0.48 if i % 3 == 0 else 0.25)
    radial = np.hypot(x, y - 53)
    for r, w in [(17.6, 0.33), (18.3, 0.12)]:
        ink = np.maximum(ink, np.clip(12 * (w / 2 - abs(radial - r)) + 0.5, 0, 1))
    ink = np.maximum(ink, np.clip(12 * (2.45 - np.hypot(x, y - 58)), 0, 1))
    font = {
        "M": ["00 08 24 48 40"],
        "E": ["48 08 00 40", "04 34"],
        "R": ["00 08 38 47 45 34 04", "24 40"],
        "I": ["20 28"],
        "D": ["00 08 28 46 42 20 00"],
        "A": ["00 28 40", "13 33"],
        "N": ["00 08 40 48"],
    }
    for i, char in enumerate("MERIDIAN"):
        for s in font[char]:
            line([(i * 6.55 - 24.925 + int(k[0]), 21 + int(k[1])) for k in s.split()], 0.74)
    return [12, 44, 50] + ink[:, :, None] * [236, 160, 81]


def plaque():
    f, g = "sign", "gold"

    def ring(z, r, s, dy):
        return [
            (180 + x, -140 + y + dy, z)
            for x, y in [
                (-r + 2, -s),
                (r - 2, -s),
                (r, -s + 2),
                (r, s - 2),
                (r - 2, s),
                (-r + 2, s),
                (-r, s - 2),
                (-r, -s + 2),
            ]
        ]

    levels = [
        (0, 39, 19, 0, f),
        (1, 40, 20, 0, g),
        (2, 40, 20, 0, f),
        (6, 40, 20, 0, g),
        (7, 38, 18, 0, f),
        (8, 37, 16, 0, f),
        (8, 35, 6, -7, g),
        (11, 35, 6, -7, f),
        (13, 34, 4, -7, g),
        (18, 34, 4, -6, f),
        (102, 34, 4, 6, g),
        (103, 34, 4, 6, f),
        (109, 34, 4, 7, g),
        (110, 34, 4, 7, f),
        (119, 27, 4, 8, g),
        (120, 26, 3, 8, g),
    ]
    ob = loft("prop_plaque", [ring(*k) for *k, _ in levels], [s for *_, s in levels])
    mesh = ob.data
    mesh.materials.append(finish("label"))
    uv = mesh.uv_layers.new(name="Inlay")
    field = max((p for p in mesh.polygons if p.normal.y < -0.8), key=lambda p: p.area)
    field.material_index = 2
    for i in field.loop_indices:
        x, y, z = mesh.vertices[mesh.loops[i].vertex_index].co * 1000
        uv.data[i].uv = ((x - 148) / 64, (z - 18) / 84)
    colour()
    pack(finish("label"), marquetry())


CAM = "03 • Optics"
LIGHT = "04 • Studio"
GROUND = "02 • Stage"


def aim(obj, p):
    obj.rotation_euler = (vec(p) - obj.location).to_track_quat("-Z", "Y").to_euler()


def softbox(title, position, target, watts, w, h, tint):
    light = bpy.data.lights.new(title, "AREA")
    light.shape = "RECTANGLE"
    light.energy = watts
    light.size = w * 0.001
    light.size_y = h * 0.001
    light.color = linear(tint)[:3]
    ob = link(LIGHT, title, light)
    ob.location = vec(position)
    aim(ob, target)
    return ob


def shader(name, rgb, roughness, metallic=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = linear(rgb)
    m.use_nodes = True
    sh = m.node_tree.nodes.get("Principled BSDF")
    for key, val in [("Base Color", linear(rgb)), ("Roughness", roughness), ("Metallic", metallic)]:
        sh.inputs[key].default_value = val
    return m


def camera(eye, target, lens, focus=None, fstop=0):
    sc = bpy.context.scene
    cam = sc.camera
    if not cam:
        cam = link(CAM, "Meridian • product", bpy.data.cameras.new("Gallery lens"))
        sc.camera = cam
    cam.location = vec(eye)
    aim(cam, target)
    cam.data.lens = lens
    cam.data.clip_start = 0.001
    cam.data.clip_end = 60
    cam.data.display_size = 0.04
    cam.data.dof.use_dof = bool(fstop)
    if fstop:
        axis = (vec(target) - cam.location).normalized()
        cam.data.dof.focus_distance = axis.dot(vec(focus or target) - cam.location)
        cam.data.dof.aperture_fstop = fstop
        cam.data.dof.aperture_blades = 9
    return cam


def printing(size, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.seed = 1111
    sc.cycles.samples = int(samples)
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.013
    sc.cycles.max_bounces = 12
    sc.cycles.transmission_bounces = 9
    sc.cycles.glossy_bounces = 6
    sc.cycles.diffuse_bounces = 3
    sc.cycles.sample_clamp_indirect = 9
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.render.resolution_x = sc.render.resolution_y = int(size)
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -0.6
    sc.render.filepath = "//Meridian_11.png"


def studio():
    sc = bpy.context.scene
    world = bpy.data.worlds.new("High windows")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = linear("c5e2f7")
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.32
    sc.world = world
    camera((-805, -813, 506), (12, -45, 192), 77)
    mesh = bpy.data.meshes.new("Floor")
    mesh.from_pydata(
        [(-150, -150, -0.00003), (150, -150, -0.00003), (150, 150, -0.00003), (-150, 150, -0.00003)],
        [],
        [(0, 1, 2, 3)],
    )
    link(GROUND, "Platen", mesh)
    mesh.materials.append(shader("01 • Celadon", "98afa9", 0.42, 0.07))
    softbox("01 • Silk", (270, -440, 710), (0, -70, 205), 10, 370, 550, "ffedcd")
    softbox("02 • Skylight", (-430, -210, 405), (0, -80, 205), 7, 135, 540, "ddf8ff")
    softbox("03 • Edge", (-290, 390, 590), (0, 40, 196), 20, 480, 300, "ffe1ab")
    softbox("04 • Ribbon", (345, 325, 366), (0, 20, 160), 4, 95, 460, "ddf6ff")
    printing(1536, 96)
    select(piece("button"))
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.clip_start = 0.0005
                space.overlay.show_overlays = False
                space.region_3d.view_perspective = "CAMERA"
                space.region_3d.view_camera_zoom = 13
                space.shading.color_type = "MATERIAL"
                space.shading.show_cavity = True


# Exhibition plates use their own set. No geometry here enters a scored snapshot.
def stage_object(title, verts, faces, material, bevel=0):
    mesh = bpy.data.meshes.new(title)
    mesh.from_pydata([vec(v) for v in verts], [], faces)
    mesh.materials.append(material)
    ob = link(GROUND, title, mesh)
    if bevel:
        b = ob.modifiers.new("Soft edges", "BEVEL")
        b.width = bevel * 0.001
        b.segments = 4
        b.harden_normals = True
        ob.modifiers.new("Planar reflections", "WEIGHTED_NORMAL")
    return ob


def block(title, mat, position, dim, edge, angle=0):
    x, y, z = [i / 2 for i in dim]
    ob = stage_object(
        title,
        [(a, b, c) for c in (-z, z) for a, b in [(-x, -y), (x, -y), (x, y), (-x, y)]],
        [(0, 3, 2, 1), (4, 5, 6, 7)] + [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        mat,
        edge,
    )
    ob.rotation_euler.z = angle
    ob.location = vec(position)
    return ob


def stroke(title, mat, points, width):
    line = bpy.data.curves.new(title, "CURVE")
    line.dimensions = "3D"
    line.bevel_depth = width * 0.001
    line.bevel_resolution = 3
    line.use_fill_caps = True
    path = line.splines.new("POLY")
    path.points.add(len(points) - 1)
    for knot, p in zip(path.points, points):
        knot.co = (*vec(p), 1.0)
    line.materials.append(mat)
    return link(GROUND, title, line)


def disc(title, mat, radius, top, h, center=(0, 0), edge=0.4):
    n = 160
    points = [
        (center[0] + radius * cos(i * tau / n), center[1] + radius * sin(i * tau / n), z)
        for z in (top - h, top)
        for i in range(n)
    ]
    return stage_object(
        title,
        points,
        [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
        + [(i, (i + 1) % n, n + (i + 1) % n, i + n) for i in range(n)],
        mat,
        edge,
    )


def grain(mat, c1, c2, scale, stretch=(1, 1, 1), relief=0.02):
    tree = mat.node_tree
    core = tree.nodes["Principled BSDF"]

    def node(t, x, y):
        n = tree.nodes.new(t)
        n.location = x, y
        return n

    coords = node("ShaderNodeTexCoord", -1120, 280)
    mul = node("ShaderNodeVectorMath", -900, 280)
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = stretch
    noise = node("ShaderNodeTexNoise", -680, 280)
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 4
    noise.inputs["Distortion"].default_value = 0.36
    ramp = node("ShaderNodeValToRGB", -420, 280)
    for stop, c, t in zip(ramp.color_ramp.elements, (c1, c2), (0.26, 0.75)):
        stop.position = t
        stop.color = linear(c)
    bump = node("ShaderNodeBump", -300, -20)
    bump.inputs["Distance"].default_value = relief * 0.001
    bump.inputs["Strength"].default_value = 0.36
    for a, b in [
        (coords.outputs["Object"], mul.inputs[0]),
        (mul.outputs[0], noise.inputs[0]),
        (noise.outputs["Fac"], ramp.inputs[0]),
        (ramp.outputs[0], core.inputs["Base Color"]),
        (noise.outputs["Fac"], bump.inputs["Height"]),
        (bump.outputs[0], core.inputs["Normal"]),
    ]:
        tree.links.new(a, b)
    return mat


def rostrum():
    gold = shader("Champagne • rail", "db9852", 0.32, 0.86)
    deep = shader("Theatre • dark silk", "123739", 0.54, 0.08)
    jade = grain(shader("Cove • silk", "286267", 0.65), "16424c", "23565a", 6, relief=0.15)
    basalt = grain(shader("Honed soapstone", "183333", 0.29, 0.18), "0f2629", "234547", 18, relief=0.035)
    angle = radians(-48)

    def place(x, y, z):
        return (x * cos(angle) - y * sin(angle), x * sin(angle) + y * cos(angle), z)

    block("Cove", jade, place(0, 423, 350), (2200, 38, 1140), 3, angle)
    for n in [-1, 1]:
        for i in range(14):
            block("Fluting", deep, place(n * (287 + i * 18), 400, 350), (17, 24, 1040), 7.4, angle)
        block("Extrusion", gold, place(n * 274, 400, 350), (2, 15, 1040), 0.84, angle)
    for r, w in [(242, 2.35), (233, 1.1), (229, 0.65)]:
        stroke(
            "Archivolt",
            gold,
            [place(-r, 404, -130)]
            + [place(-r * cos(i * pi / 128), 404, 153 + r * sin(i * pi / 128)) for i in range(129)]
            + [place(r, 404, -130)],
            w,
        )
    for k in range(-23, 24):
        a = k * pi / 48
        stroke(
            "Minutes",
            gold,
            [place(r * sin(a), 403.6, 153 + r * cos(a)) for r in [246, 264 if k % 4 == 0 else 251]],
            0.85 if k % 4 == 0 else 0.49,
        )
    bpy.data.objects["Platen"].location.z = -0.085
    bpy.data.objects["Platen"].data.materials[0] = deep
    center = (19, -18)
    for m, r, z, h, b in [
        (basalt, 286, 0, 14, 2.2),
        (gold, 284, -14, 3, 1),
        (deep, 279, -17, 14, 0.9),
        (gold, 280, -31, 1, 0.3),
        (deep, 274, -32, 54, 2),
    ]:
        disc("Dais", m, r, z, h, center, b)
    for radius, width in [(263, 0.65), (258, 0.3)]:
        stroke(
            "Inlay",
            gold,
            [
                (center[0] + radius * cos(i * tau / 320), center[1] + radius * sin(i * tau / 320), -0.08)
                for i in range(321)
            ],
            width,
        )


def beam(position, target, energy, cone, softness, tint, radius):
    bulb = bpy.data.lights.new("Pool of light", "SPOT")
    bulb.color = linear(tint)[:3]
    bulb.energy = energy
    bulb.spot_size = radians(cone)
    bulb.spot_blend = softness
    bulb.shadow_soft_size = radius * 0.001
    ob = link(LIGHT, "Pool of light", bulb)
    ob.location = vec(position)
    aim(ob, target)


def evening():
    sc = bpy.context.scene
    for ob in list(col(LIGHT).objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    sc.view_settings.exposure = -0.38
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.095
    softbox("Silk • raking", (-412, -295, 607), (0, 0, 217), 5.2, 195, 490, "ffe5c7")
    softbox("Cool • west", (-220, 225, 432), (0, -30, 204), 6.2, 160, 610, "9edcff")
    softbox("Amber • east", (360, -113, 486), (0, -60, 165), 7, 145, 411, "ffc87d")
    softbox("Vault", (152, 145, 598), (0, -48, 280), 3, 333, 85, "ffffec")
    softbox("Line • fill", (-60, -430, 155), (0, 0, 141), 1, 28, 525, "cbebfe")
    beam((187, 30, 295), (112, 514, 338), 9, 93, 0.87, "87dbec", 60)


def portrait(mode, name, size="1536", samples="64"):
    if not bpy.context.scene.camera:
        studio()
    sc = bpy.context.scene
    printing(size, samples)
    pose = {"fold": "STORAGE", "reading": "READ", "work": "WORK"}.get(name, "NEUTRAL")
    activate("POSE_" + pose)
    prop = bpy.data.objects.get(ROOT + "__prop_plaque")
    if prop:
        prop.hide_render = name not in ("meridian", "seal")
        prop.hide_set(prop.hide_render)
    if name == "meridian":
        rostrum()
        evening()
        softbox("Maker", (-113, -393, 198), (134, -160, 51), 0.78, 99, 210, "ffe9bb")
        camera((-854, -876, 518), (16, -39, 185), 82, (0, -85, 265), 15)
    elif name == "reading":
        reading()
    elif name == "fold":
        camera((794, 521, 356), (0, -17, 144), 86)
    elif name == "work":
        camera((998, -449, 586), (0, -85, 238), 63)
    elif name == "incandescent":
        evening()
        camera((-115, -349, 270), (0, -168, 350), 109, (0, -168, 350), 28)
    elif name == "escapement":
        evening()
        camera((-335, -45, 361), (-8, 70, 284), 89, (-15, 78, 281), 28)
    elif name == "seal":
        bpy.data.objects["Platen"].data.materials[0] = grain(
            shader("Lacquer", "14332d", 0.39), "102d2e", "183735", 14
        )
        evening()
        camera((-88, -462, 208), (127, -112, 61), 65, (160, -144, 71), 32)
    elif name in ("original", "revision"):
        camera((-980, -345, 503), (0, -36, 194), 71)
    else:
        raise ValueError(name)
    if mode == "edition":
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(BASE / "scene" / f"{name}.blend"), compress=True)
    elif mode == "photos":
        sc.render.filepath = str(BASE / (name + ".png"))
        bpy.ops.render.render(write_still=True)
    else:
        raise ValueError(mode)


def reading():
    """A walnut bureau, stitched pocket journal and brass pencil at dusk."""
    evening()
    for light in col(LIGHT).objects:
        light.data.energy *= 0.15
    walnut = grain(shader("American walnut", "593326", 0.38, 0.08), "43251b", "9f5c37", 4, (1, 24, 3), 0.10)
    bpy.data.objects["Platen"].data.materials[0] = walnut
    gilt = shader("Pencil • gilt", "ffc067", 0.28, 0.91)
    brass = shader("Book • foil", "cc8340", 0.39, 0.68)
    vellum = grain(shader("Paper • vellum", "f6d798", 0.69), "e7c599", "fff0c9", 140)
    leather = shader("Hide • oxblood", "7f2822", 0.44, 0.06)
    calf = shader("Hide • petroleum", "103638", 0.55)
    slate = shader("Hide • ultramarine", "142332", 0.55)
    stitch = shader("Stitch", "cf7151", 0.61)
    dark = shader("Vignette", "102333", 0.85)

    def book(position, angle, width, depth, height, mat):
        x, y, z = position

        def offset(dx, dy, dz):
            return (x + dx * cos(angle) - dy * sin(angle), y + dx * sin(angle) + dy * cos(angle), z + dz)

        def part(title, finish, at, dim, edge):
            return block(title, finish, offset(*at), dim, edge, angle)

        for h in (1.15, height - 1.15):
            part("Case binding", mat, (0, 0, h), (width, depth, 2.3), 0.8)
        part("Fore edge", vellum, (0, 0, height * 0.5), (width - 6, depth - 6, height - 4.6), 0.68)
        part("Rounded spine", mat, (0, -depth / 2 + 2, height * 0.5), (width, 7, height), 3.35)
        for i in [-1, 1]:
            for d, w in [(9, 1.9), (14, 0.55), (28, 0.75)]:
                part(
                    "Gilded band",
                    brass,
                    (i * (width / 2 - d), -depth / 2 + 2, height * 0.5),
                    (w, 7.4, height + 0.14),
                    0.16,
                )
        part("Onlay", brass, (0, -depth / 2 - 1.6, height * 0.5), (width * 0.37, 0.21, 4), 0.08)
        part("Inlay", mat, (0, -depth / 2 - 1.76, height * 0.5), (width * 0.36, 0.14, 3), 0.06)
        return offset

    book((-167, 174, 0), -0.72, 211, 139, 39, slate)
    book((-181, 169, 39.3), -0.48, 193, 132, 27, leather)
    book((-173, 166, 66.6), -0.62, 182, 124, 33, calf)
    # Desk journal. The fine rails are inlaid in the cover.
    at = book((30, -232, 0), -0.79, 158, 104, 13, calf)
    for i, w in [(7, 0.31), (9, 0.15)]:
        stroke(
            "Border",
            brass,
            [at(x * (79 - i), y * (52 - i), 13.02) for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]],
            w,
        )
    for r in (25, 29):
        stroke(
            "Solar dial",
            brass,
            [at(r * cos(i * tau / 96), r * sin(i * tau / 96), 13.02) for i in range(97)],
            0.37,
        )
    for i in range(24):
        stroke(
            "Corona",
            brass,
            [at(r * cos(i * tau / 24), r * sin(i * tau / 24), 13.03) for r in (7, 23 if i % 3 == 0 else 16)],
            0.33,
        )
    stroke("Bookmark", stitch, [at(36, -47, 9), at(36, -67, 5), at(28, -93, 1)], 1.15)

    def pen(start, end, r, mat):
        stroke("Mechanical pencil", mat, [at(start, 33, 16.5), at(end, 33, 16.5)], r)

    pen(-66, 58, 3.5, leather)
    pen(-70, -66, 3.5, gilt)
    pen(54, 59, 3.65, gilt)
    pen(59, 64, 2, gilt)
    pen(64, 66, 0.6, slate)
    for i in range(4):
        pen(-56 + i * 2, -55 + i * 2, 3.59, gilt)
    # Beyond the desk a row of bound volumes backs onto a dark shelf.
    block("Library", dark, (411, 361, 396), (1950, 60, 1050), 4, -0.825)
    for i in range(35):
        u = (i - 17) * 36
        for n in [0, 1]:
            h = 246 + 52 * sin(i * 2.4 + 3 * n)
            center = Vector((328 + u * 0.678, 304 - u * 0.735, n * 352))
            mat = (calf, slate, leather, dark, dark, slate, dark)[int(176 * abs(sin(i * 4.72 + n * 37))) % 7]
            block("Library • spine", mat, center + Vector((0, 0, h / 2)), (35, 82, h), 6, -0.825)
            for z in (h - 27, h - 31, 21):
                block("Foil", brass, center + Vector((-30, -27.8, z)), (32, 0.6, 1.46), 0.25, -0.825)
    block("Shelf", walnut, (336, 312, 344), (1630, 161, 16), 1, -0.825)
    beam((79, -171, 332), (86, -264, 1), 15, 55, 0.93, "ffb863", 32)
    softbox("Bounce • linen", (80, -245, 70), (50, -129, 238), 0.72, 180, 145, "ffa04e")
    softbox("Blue hour", (-283, 71, 685), (10, 0, 255), 4.2, 136, 423, "86c7ff")
    softbox("Copper", (210, -136, 430), (0, -35, 237), 3, 99, 217, "ffc179")
    softbox("Bookmark", (-327, -144, 360), (0, 0, 184), 1.87, 170, 510, "fff9e2")
    camera((-881, -822, 521), (0, -57, 182), 73, (12, -42, 292), 3.6)


# Programme entry


def milestone(index):
    if index == 1:
        assemble()
    elif index == 2:
        root = bpy.data.objects[ROOT]
        root.matrix_world = Matrix.Identity(4)
        for role in DENSITY:
            m = piece(role).data
            align(m)
            assert not m.validate(verbose=True)
        assert sum(len(piece(r).data.loop_triangles) for r in DENSITY) <= 8000
        assert min(v.co.z for v in piece("base").data.vertices) == 0
    elif index == 3:
        rigging()
    elif index == 4:
        colour()
        unwrap(DENSITY)
        circuit()
    elif index == 5:
        plaque()
        action("POSE_READ")
    elif index == 6:
        revised()
    elif index == 7:
        studio()
    elif index == 8:
        export()
        return
    else:
        raise ValueError(index)
    if index >= 3:
        for pose in POSES:
            if pose in bpy.data.actions:
                activate(pose)
                triangles, diameter, center = inventory()
                assert triangles <= 8000 and hypot(*center[:2]) < 0.08
                assert abs(diameter - (0.1625 if index >= 6 else 0.125)) < 0.0001
        activate("POSE_NEUTRAL")
    save()
    if index == 4:
        copyfile(FILE, SIGNED)
        assert SIGNED.read_bytes() == FILE.read_bytes()


if OP.isnumeric():
    milestone(int(OP))
else:
    portrait(OP, *ARGS)
