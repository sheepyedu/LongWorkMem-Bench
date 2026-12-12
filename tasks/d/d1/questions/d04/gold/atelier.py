"""Marmalade, an original clay maquette. Dimensions in the design tables are millimetres."""

from math import sin, cos, pi, tau, exp, radians
from pathlib import Path
import json

import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np

ROOT = "cat__root"
SCENE = "/workspace/scene/scene.blend"
PREFIX = ROOT + "__"
V = Vector
M = 0.001
PALETTE = {
    "Apricot": ("f59536", 0.69),
    "Biscuit": ("ffdfac", 0.73),
    "Vanilla": ("fff0cc", 0.70),
    "Caramel": ("b04b23", 0.69),
    "Ear nectar": ("ee8a74", 0.71),
    "Ear shadow": ("ae4e3d", 0.66),
    "Rose": ("d86462", 0.48),
    "Espresso": ("421e22", 0.5),
    "Tongue": ("fa8a85", 0.53),
    "Ink": ("663427", 0.69),
    "Gilt": ("ffc765", 0.29, 0.79),
    "Petrol": ("086968", 0.29, 0.18),
    "Satin copper": ("cb7e46", 0.32, 0.76),
    "Dark rim": ("452321", 0.39, 0.36),
    "Study": ("eadbc7", 0.72),
    "Pool": ("285f67", 0.82),
    "Foam": ("b7e1d4", 0.81),
    "Piping": ("f7bb68", 0.72),
    "Backdrop": ("6caaa6", 0.9),
}


def rgb(hexcode):
    return tuple(int(hexcode[i : i + 2], 16) / 255 for i in (0, 2, 4))


def linear(hexcode):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in rgb(hexcode))


def material(key):
    existing = bpy.data.materials.get(key)
    if existing:
        return existing
    h, r, *metal = PALETTE.get(key, PALETTE["Apricot"])
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    shader = m.node_tree.nodes.get("Principled BSDF")
    m.diffuse_color = (*linear(h), 1)
    if key not in ("Mackerel", "Honeycomb", "Mittens", "Gaiters"):
        shader.inputs["Base Color"].default_value = m.diffuse_color
    shader.inputs["Roughness"].default_value = r
    shader.inputs["Metallic"].default_value = metal[0] if metal else 0
    return m


def collection(name):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def item(name, data, group):
    ob = bpy.data.objects.new(name, data)
    collection(group).objects.link(ob)
    return ob


def sculpt(role, group, rings, start, end, coats, *, v=None, close=False, bind="head", studio=False):
    """Loft a welded solid with a continuous seam and separate UV loops for both sides."""
    count = len(rings[0])
    verts = [V(p) * M for ring in rings for p in ring]
    nr = len(rings)
    faces = []
    colors = []
    maps = []

    def quad(face, uv, band, i):
        faces.append(face)
        maps.append(uv)
        colors.append(coats(band, i) if callable(coats) else coats)

    def ind(j, i):
        return (j % nr) * count + (i % count)

    if v is None:
        v = [j / nr for j in range(nr + 1)] if close else [(j + 1) / (nr + 1) for j in range(nr)]
    if not close:
        verts.extend((V(start) * M, V(end) * M))
    for i in range(count):
        u, w = i / count, (i + 1) / count
        for j in range(nr if close else nr - 1):
            quad(
                [ind(j, i), ind(j, i + 1), ind(j + 1, i + 1), ind(j + 1, i)],
                [(u, v[j]), (w, v[j]), (w, v[j + 1]), (u, v[j + 1])],
                j,
                i,
            )
        if not close:
            quad([nr * count, ind(0, i + 1), ind(0, i)], [((u + w) / 2, 0), (w, v[0]), (u, v[0])], -1, i)
            quad(
                [nr * count + 1, ind(-1, i), ind(-1, i + 1)],
                [((u + w) / 2, 1), (u, v[-1]), (w, v[-1])],
                nr - 1,
                i,
            )
    name = role if studio else PREFIX + role
    data = bpy.data.meshes.new(name + " • clay")
    data.from_pydata(verts, [], faces)
    slots = list(dict.fromkeys(colors))
    for slot in slots:
        data.materials.append(material(slot))
    uv = data.uv_layers.new(name="Clay glaze")
    for poly, slot, coords in zip(data.polygons, colors, maps, strict=True):
        poly.use_smooth = True
        poly.material_index = slots.index(slot)
        for k, xy in zip(poly.loop_indices, coords, strict=True):
            uv.data[k].uv = xy
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges) and bm.calc_volume() > 0, role
    bm.to_mesh(data)
    bm.free()
    data.update()
    ob = item(name, data, group)
    if not studio:
        ob.parent = bpy.data.objects[ROOT]
        ob["joint"] = bind
    return ob


def angles(n):
    return [tau * i / n - pi for i in range(n)]


def axial(role, group, records, n, coat, bind, axis="Y", **kw):
    def pt(q, a):
        t, x, c, w, h = q
        return (x + w * sin(a), t, c + h * cos(a)) if axis == "Y" else (x + w * sin(a), c - h * cos(a), t)

    rings = [[pt(q, a) for a in angles(n)] for q in records[1:-1]]
    return sculpt(role, group, rings, pt(records[0], 0), pt(records[-1], 0), coat, bind=bind, **kw)


def drop(
    role, center, radii, coat, n=12, rows=6, group="02 • Expression", bind="head", twist=None, warp=None
):
    def coord(a, b):
        p = V((sin(a) * cos(b), -cos(a) * cos(b), sin(b)))
        if warp:
            p = V(warp(*p))
        p = V(tuple(r * z for r, z in zip(radii, p)))
        return V(center) + (twist @ p if twist else p)

    return sculpt(
        role,
        group,
        [[coord(a, pi * (j / (rows + 1) - 0.5)) for a in angles(n)] for j in range(1, rows + 1)],
        coord(0, -pi / 2),
        coord(0, pi / 2),
        coat,
        bind=bind,
    )


def strand(role, points, coat, n=6, group="02 • Expression", bind="head", up=(0, 0, 1)):
    """Parallel transport keeps the cross-section stable on arched whiskers and the S tail."""
    rings = []
    normal = V(up)
    for i, (*pt, r) in enumerate(points[1:-1], 1):
        axis = (V(points[i + 1][:3]) - V(points[i - 1][:3])).normalized()
        side = axis.cross(normal).normalized()
        normal = side.cross(axis).normalized()
        rings.append([V(pt) + r * (side * cos(a) + normal * sin(a)) for a in angles(n)])
    return sculpt(role, group, rings, points[0][:3], points[-1][:3], coat, bind=bind)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    root = item(ROOT, None, "01 • Marmalade")
    root.empty_display_size = 0.03
    root["Edition"] = "Marmalade • Sunbeam No. 04"
    bpy.context.scene.name = "Marmalade  |  First light"


FORM = "01 • Marmalade"
FINERY = "03 • Bell & braid"

# Local section planes are perpendicular to travel. The ribs dip before the rump.
SPINE = [
    (-157, 0, 134, 0, 0),
    (-144, 0, 134, 58, 51),
    (-128, 0, 132, 68, 60),
    (-96, 0, 132, 68, 60),
    (-81, 0, 127, 84, 70),
    (-64, 0, 125, 98, 76),
    (-37, 0, 128, 112, 79),
    (-4, 0, 134, 122, 82),
    (30, 0, 143, 131, 88),
    (62, 0, 154, 140, 96),
    (95, 0, 166, 147, 100),
    (124, 0, 173, 148, 99),
    (150, 0, 176, 144, 96),
    (176, 0, 177, 134, 91),
    (198, 0, 177, 117, 80),
    (215, 0, 177, 89, 64),
    (226, 0, 177, 55, 41),
    (231, 0, 177, 32, 24),
    (234, 0, 177, 0, 0),
]
SKULL = [
    (69, 0, -234, 0, 0),
    (73, 0, -234, 48, 36),
    (80, 0, -233, 77, 57),
    (92, 0, -232, 103, 75),
    (109, 0, -231, 122, 88),
    (128, 0, -230, 133, 96),
    (144, 0, -229, 137, 99),
    (161, 0, -228, 136, 100),
    (182, 0, -228, 131, 98),
    (201, 0, -227, 124, 94),
    (218, 0, -226, 114, 86),
    (233, 0, -225, 100, 76),
    (245, 0, -224, 82, 63),
    (254, 0, -224, 61, 48),
    (260, 0, -224, 38, 31),
    (263, 0, -224, 0, 0),
]
PLUME = [
    (0, 185, 167, 0),
    (4, 194, 175, 22),
    (10, 215, 188, 30),
    (23, 242, 200, 34),
    (43, 265, 217, 36),
    (64, 279, 241, 36),
    (77, 282, 266, 35),
    (80, 278, 293, 34),
    (76, 270, 319, 33),
    (68, 261, 346, 32),
    (57, 252, 371, 31),
    (43, 241, 392, 31),
    (24, 226, 409, 31),
    (2, 208, 420, 32),
    (-24, 193, 424, 33),
    (-52, 186, 422, 34),
    (-78, 185, 412, 34),
    (-96, 188, 394, 34),
    (-104, 196, 375, 32),
    (-104, 201, 363, 29),
    (-102, 206, 352, 22),
    (-100, 209, 347, 15),
    (-98, 211, 343, 0),
]


def trunk():
    def ivory(j, i):
        return "Biscuit" if j < 13 and (i < 3 or i >= 21) else "Mackerel"

    axial("body", FORM, SPINE, 24, ivory, "spine", v=[(s[0] + 157) / 391 for s in SPINE[1:-1]])
    axial(
        "head", FORM, SKULL, 32, "Honeycomb", "head", axis="Z", v=[(s[0] - 69) / 194 for s in SKULL[1:-1]]
    )

    def rings(j, i):
        if j >= 16:
            return "Vanilla"
        return "Caramel" if j in (2, 3, 6, 7, 10, 11, 14) else "Apricot"

    strand("tail", PLUME, rings, 14, FORM, "plume", (0, 0, 1))


def limbs(s, side):
    # The first rings of the front slipper are fluted for the three toe pads.
    rows = [
        (-392, 90, 21, 0, 0),
        (-389, 90, 21, 24, 12),
        (-383, 90, 23, 38, 21),
        (-369, 90, 24, 45, 24),
        (-352, 90, 25, 47, 25),
        (-333, 90, 26, 45, 26),
        (-315, 90, 26, 40, 25),
        (-304, 90, 26, 36, 23),
        (-290, 91, 26, 35, 24),
        (-265, 94, 26, 35, 23),
        (-233, 98, 29, 35, 23),
        (-194, 103, 35, 35, 26),
        (-151, 108, 44, 32, 28),
        (-116, 111, 57, 32, 33),
        (-85, 106, 74, 35, 40),
        (-60, 91, 92, 39, 44),
        (-41, 71, 110, 38, 42),
        (-22, 60, 114, 0, 0),
    ]

    def toe(q, a):
        y, x, z, w, h = q
        t = sin(a)
        fold = min(w / 39, 1) * exp(-(((abs(t) - 0.31) / 0.124) ** 2)) * max(0, min(1, (-y - 334) / 38))
        fold *= max(0, min(1, (cos(a) + 0.84) / 0.84))
        return (
            s * x + w * t,
            y + 3.5 * fold,
            max(0, z + h * cos(a) * (1 - 0.12 * fold) - (1.4 if -383 < y < -314 and cos(a) < -0.85 else 0)),
        )

    def sock(j, i):
        return "Mittens"

    sculpt(
        "paw_f" + side,
        FORM,
        [[toe(q, a) for a in angles(20)] for q in rows[1:-1]],
        toe(rows[0], 0),
        toe(rows[-1], 0),
        sock,
        bind="reach." + side,
    )
    # Heel, hock and soft folded thigh. A flat landing ring makes a real support patch.
    rows = [
        (0, 101, 132, 0, 0),
        (0, 101, 132, 30, 46),
        (3, 101, 131, 38, 57),
        (11, 101, 130, 43, 63),
        (22, 101, 131, 44, 65),
        (33, 101, 137, 40, 59),
        (41, 102, 148, 34, 45),
        (49, 103, 159, 29, 32),
        (65, 103, 166, 30, 29),
        (87, 101, 164, 34, 35),
        (109, 98, 151, 43, 48),
        (138, 97, 130, 55, 63),
        (164, 94, 123, 57, 70),
        (188, 91, 122, 53, 64),
        (205, 87, 124, 42, 54),
        (221, 79, 127, 0, 0),
    ]

    def foot(q, a):
        z, x, y, w, h = q
        f = exp(-(((abs(sin(a)) - 0.38) / 0.15) ** 2)) * max(0, cos(a)) ** 4 if z < 37 else 0
        return (s * x + w * sin(a), y - h * cos(a) + 5 * f, z)

    sculpt(
        "paw_b" + side,
        FORM,
        [[foot(q, a) for a in angles(16)] for q in rows[1:-1]],
        foot(rows[0], 0),
        foot(rows[-1], 0),
        "Gaiters",
        bind="hock." + side,
    )


def pinna(s, side):
    # A closed rolled edge returns into a recessed shell. Front and back in one mesh.
    border = [
        (49, 229),
        (53, 241),
        (67, 256),
        (85, 270),
        (107, 282),
        (122, 287),
        (129, 285),
        (133, 277),
        (133, 256),
        (130, 234),
        (125, 214),
        (118, 198),
        (107, 191),
        (93, 195),
        (72, 207),
        (55, 219),
    ]

    def ear(x, z, k, d):
        X = 98 + k * (x - 98)
        Z = 235 + k * (z - 235)
        return (s * X, -208 + 0.21 * (Z - 235) - 0.08 * (X - 98) + d, Z)

    sections = [
        (0.49, 24),
        (0.82, 17),
        (0.98, 5),
        (1, -5),
        (0.91, -14),
        (0.76, -17),
        (0.66, -15),
        (0.51, -9),
        (0.28, -6),
    ]

    def tint(j, i):
        if j in (4, 5):
            return "Biscuit"
        if j == 6:
            return "Ear shadow"
        if j >= 7:
            return "Ear nectar"
        return "Caramel" if j < 2 and i in (4, 5, 6, 7) else "Apricot"

    sculpt(
        "ear_" + side,
        FORM,
        [[ear(x, z, k, d) for x, z in border] for k, d in sections],
        ear(98, 235, 0, 27),
        ear(98, 235, 0, -5),
        tint,
        bind="ear." + side,
    )


def lens(s, side):
    # Tangent frame of the cheek. A recessed amber iris inside a cocoa rim.
    c = V((56 * s, -316.6, 158))
    rot = Matrix.Rotation(s * 0.33, 3, "Z")

    def pos(x, y, z):
        return c + rot @ V((x, y, z))

    rings = []
    for rx, rz, d, dx, dz in [
        (18, 19, 6, 0, 0),
        (22, 23, 0.3, 0, 0),
        (21.7, 22.6, -4, 0, 0),
        (19.8, 20.7, -7, 0, 0),
        (16, 17.6, -10, -s * 1.3, 1.9),
        (11, 12, -11.7, -s * 1.6, 2.3),
        (5, 5.3, -12.6, -s * 2, 2.3),
    ]:
        rings.append([pos(dx + rx * sin(a), d, dz + rz * cos(a)) for a in angles(20)])

    def iris(j, i):
        if j < 3:
            return "Cocoa"
        if j == 3:
            return "Sunstone" if i < 6 or i >= 14 else "Tea"
        return "Bean"

    eye = sculpt("eye_" + side, "02 • Expression", rings, pos(0, 10, 0), pos(-2 * s, -13, 2), iris)
    gleams = [
        drop("sun_" + side, pos(-6, -12.1, 9), (5, 2.15, 5.3), "Pearl", 9, 3, twist=rot),
        drop("spark_" + side, pos(8, -11.7, -6), (2.3, 1.5, 2.3), "Pearl", 8, 3, twist=rot),
    ]
    for ob in (eye, *gleams):
        ob["eye_side"] = s


def smile():
    for s, side in ((1, "l"), (-1, "r")):
        drop("muzzle_" + side, (s * 16, -322, 125), (24, 10, 15), "Vanilla", 14, 6)
        strand(
            "grin_" + side,
            [
                (0, -334, 130, 0),
                (0, -332, 126, 1.65),
                (6 * s, -331.7, 120, 1.9),
                (13 * s, -331, 118.4, 1.8),
                (19 * s, -331.4, 120, 1.65),
                (23 * s, -331, 124, 0),
            ],
            "Espresso",
        )
        for j in (0, 1):
            strand(
                f"whisker_{side}{j}",
                [
                    (s * 79, -290, 124 - j * 9, 0),
                    (s * 95, -302, 125 - j * 10, 1.6),
                    (s * 115, -304, 129 - j * 14, 1.58),
                    (s * 140, -301, 133 - j * 18, 1.29),
                    (s * 158, -293, 134 - j * 22, 0.9),
                    (s * 168, -286, 133 - j * 24, 0),
                ],
                "Ink",
                5,
            )
    drop(
        "nose",
        (0, -332, 134),
        (11, 6, 7.4),
        "Rose",
        12,
        5,
        warp=lambda x, y, z: (x * (0.83 + 0.42 * z), y, z),
    )
    drop("laugh", (0, -324, 117), (12, 6.8, 12), "Espresso", 12, 5)
    drop("tongue", (0, -330, 112.2), (8, 2.1, 5.6), "Tongue", 10, 4)


def ring(role, center, u, v, section, count, coat, group=FINERY, bind="neck", studio=False):
    u, v = V(u), V(v)
    normal = u.cross(v).normalized()
    loops = [
        [V(center) + u * (x * sin(a)) + v * (y * cos(a)) + normal * z for a in angles(count)]
        for x, y, z in section
    ]
    return sculpt(role, group, loops, None, None, coat, close=True, bind=bind, studio=studio)


def regalia():
    ring(
        "collar",
        (0, -112, 132),
        (1, 0, 0),
        (0, 0, 1),
        [
            (73, 65, -9),
            (75, 67, -11),
            (79, 71, -11),
            (81, 73, -9),
            (81, 73, -6),
            (80, 72, -5),
            (80, 72, 5),
            (81, 73, 6),
            (81, 73, 9),
            (79, 71, 11),
            (74, 66, 11),
            (73, 65, 9),
        ],
        24,
        lambda j, i: "Petrol" if j == 5 else "Gilt" if j in (4, 6) else "Satin copper",
    )
    ring(
        "bail",
        (0, -114, 55),
        (1, 0, 0),
        (0, 0, 1),
        [(8 + 2.5 * cos(a), 9 + 2.5 * cos(a), 2.5 * sin(a)) for a in angles(6)],
        12,
        "Gilt",
        bind="bell",
    )
    profile = [
        (12, 0, -118, 0, 0),
        (13, 0, -118, 7, 7),
        (17, 0, -118, 13, 13),
        (23, 0, -118, 16, 16),
        (28, 0, -118, 16.6, 16.6),
        (29, 0, -118, 18, 18),
        (31, 0, -118, 18, 18),
        (32, 0, -118, 16.5, 16.5),
        (38, 0, -118, 14.5, 14.5),
        (43, 0, -118, 10, 10),
        (46, 0, -118, 5, 5),
        (47, 0, -118, 0, 0),
    ]
    axial(
        "bell",
        FINERY,
        profile,
        22,
        lambda j, i: "Satin copper" if j in (3, 5) else "Gilt",
        "bell",
        axis="Z",
    )
    drop("bell_keyhole", (0, -134.1, 24), (3, 1.35, 3), "Dark rim", 8, 3, FINERY, "bell")
    strand(
        "bell_slot",
        [
            (0, -134, 24, 0),
            (0, -134, 23, 1.2),
            (0, -132, 19, 1.1),
            (0, -127.9, 15, 1.12),
            (0, -122, 13.2, 0),
        ],
        "Dark rim",
        5,
        FINERY,
        "bell",
        (1, 0, 0),
    )


PALETTE.update(
    {
        "Cocoa": ("452123", 0.34),
        "Sunstone": ("e39436", 0.25),
        "Tea": ("92502b", 0.26),
        "Bean": ("27171d", 0.23),
        "Pearl": ("fffceb", 0.17),
    }
)


def character(finished):
    reset()
    trunk()
    for s, side in ((1, "l"), (-1, "r")):
        limbs(s, side)
        pinna(s, side)
        lens(s, side)
    smile()
    if finished:
        regalia()
    if not finished:
        for ob in bpy.context.scene.objects:
            if ob.type == "MESH":
                ob.data.materials.clear()
                ob.data.materials.append(material("Study"))
    bpy.context.view_layer.update()
    tris = {o.name: len(o.data.loop_triangles) for o in bpy.context.scene.objects if o.type == "MESH"}
    print("Clay count", sum(tris.values()), tris, flush=True)


# Clay slips are evaluated in the continuous parameters of the loft. The four
# UV bakes travel in both the packed project and GLB without external assets.
def oxide(key):
    w, h = 2048, 768
    u = (np.arange(w, dtype=np.float32)[None, :] + 0.5) / w
    v = (np.arange(h, dtype=np.float32)[:, None] + 0.5) / h
    theta = (u - 0.5) * tau
    a = np.abs(theta)
    glaze = np.ones((h, w, 4), np.float32)
    shade = glaze[:, :, :3]

    def paint(c, opacity):
        t = np.clip(opacity, 0, 1)[:, :, None]
        shade[:] += t * (np.array(rgb(c), np.float32) - shade)

    if key == "Mittens":
        shade[:] = rgb("f08a2b")
        paint("ffb548", 0.42 * (a / 2.5))
        for base, end, w in ((0.628, 1.92, 0.048), (0.765, 1.51, 0.036), (0.895, 1.93, 0.047)):
            width = w * (1 - (a / end) ** 2)
            paint("af421e", (width - abs(v - base - 0.029 * np.sin(a * 2.7))) * 500)
        paint("ffa744", 0.36 * np.exp(-(((v - 0.435) / 0.2) ** 2)))
        paint("fff0cc", (0.442 + 0.011 * np.cos(theta * 4) - v) * 370)
        divs = abs(a - 0.314)
        paint("ce8154", 0.85 * np.clip((0.204 - v) * 32, 0, 1) * np.exp(-((divs / 0.052) ** 2)))
    elif key == "Gaiters":
        shade[:] = rgb("f89138")
        paint("f09632", 0.55 * (a / pi))
        for base, w in ((0.55, 0.043), (0.726, 0.051), (0.87, 0.041)):
            width = w * (1 - (abs(a - 2.16) / 1.18) ** 2)
            paint("b8451e", (width - abs(v - base - 0.037 * np.sin(2 * a + 1.3))) * 465)
        paint("fff0cc", (0.40 + 0.019 * np.cos(theta * 4) - v) * 400)
        paint("d58750", 0.94 * np.clip((0.322 - v) * 45, 0, 1) * np.exp(-(((a - 0.39) / 0.042) ** 2)))
    elif key == "Honeycomb":
        z = 69 + 194 * v
        x = 134 * np.sin(theta)
        d = np.abs(x)
        shade[:] = rgb("ef7928")
        paint("ffb244", 0.91 - 0.005 * (z - 97))
        # Curved bib, cream around the muzzle, peach blush and freckles.
        edge = 107 + 39 * np.exp(-(((d - 15) / 30) ** 2)) + 20 * np.exp(-((x / 12) ** 2))
        paint("ffdfa1", (edge + 5 - z) / 7 * (a < 1.25))
        paint("ffebbf", (edge - z) / 0.7 * (a < 1.25))
        paint("f76a46", 0.68 * np.exp(-(((d - 81) / 24) ** 2) - ((z - 128) / 11) ** 2) * (a < 1.45))
        for X, Z, R in ((76, 130, 2.4), (87, 133, 2), (85, 126, 1.8)):
            paint("ad431d", (R - np.sqrt((d - X) ** 2 + (z - Z) ** 2) + 0.35) / 0.72 * (a < 1.4))

        # Three tapering bars and a forked M that follows the round forehead.
        def mark(half, dist):
            paint("d36323", (half - dist + 2.5) / 2.3)
            paint("ad441e", (half - dist + 0.4) / 0.8)

        mark(np.minimum(23, (z - 201) * 0.40), d + 245 * (a > 1.45))
        mark(np.minimum(21, (z - 194) * 0.40), np.abs(d - (28 + 0.27 * (z - 195))) + 190 * (a > 1.42))
        mark(np.minimum(18, (z - 202) * 0.54), np.abs(d - (74 + 0.31 * (z - 202))) + 150 * (a > 1.4))
        for y0, limit, width, slant in ((156, 0.85, 8, 18), (141, 0.88, 8, -4), (118, 1.02, 7, -18)):
            drift = a - limit
            mark(
                np.minimum(np.minimum(width, drift * 23), (2.10 - a) * 18),
                abs(z - (y0 + slant * drift + 9 * np.sin(3 * drift))),
            )
        for i in range(4):
            q = 1.53 + i * 0.51
            paint(
                "b74d20",
                (np.minimum(0.15, (z - 168 - 11 * (i % 2)) * 0.0038) - abs(a - q - 0.08 * np.sin(z / 24)))
                * 240,
            )
        # Tiny warm highlights above the eyes.
        paint("bd481b", (z - 253) / 4)
        paint("ffe3aa", (1 - ((d - 59) / 10) ** 2 - ((z - 189 + 0.14 * (d - 59)) / 4.6) ** 2) * 8 * (a < 1))
    else:
        y = -157 + 391 * v
        shade[:] = rgb("ea7225")
        paint("ffb541", 0.19 + 0.46 * (a / 2.45))
        paint("fbd590", (a - 1.83) * 1.9)
        paint("ffdfac", (a - 2.11) * 8)
        for j, (base, width, stop, swing) in enumerate(
            [
                (-84, 9, 1.75, 3),
                (-44, 12, 1.44, 14),
                (4, 14, 1.8, 10),
                (59, 16, 1.36, 23),
                (116, 17, 1.63, 21),
                (170, 14, 1.23, 9),
                (204, 9, 1.44, 8),
            ]
        ):
            t = a / stop
            mid = base + swing * np.sin(3.8 * t) + 7 * t + 3 * sin(j) * np.sign(theta) * np.sin(t * 3)
            edge = width * (1 - t**1.7) + 1.2 * np.sin(t * 7)
            paint("d46122", (edge - abs(y - mid) + 2) / 1.3)
            paint("a9421c", (edge - abs(y - mid) + 0.32) / 0.7)
            if 1 <= j <= 5:
                paint(
                    "cc571c", (7 * np.sin(pi * np.clip((a - 0.61) / 0.66, 0, 1)) - abs(y - mid + 21)) / 0.76
                )
        paint("b34c21", (0.071 - a + 0.031 * np.sin(y * 0.1)) * 90)
        for Y, A, wy, wa in [
            (-55, 1.78, 5, 0.047),
            (-41, 1.82, 3, 0.04),
            (22, 1.78, 6, 0.06),
            (31, 1.65, 4, 0.041),
            (96, 1.52, 6, 0.06),
            (155, 1.1, 5, 0.049),
        ]:
            paint("bf5018", (1 - ((y - Y) / wy) ** 2 - ((a - A) / wa) ** 2) * 12)
    image = bpy.data.images.new(
        key + " • fired slip", width=glaze.shape[1], height=glaze.shape[0], alpha=False
    )
    image.pixels.foreach_set(glaze.ravel())
    image.update()
    image.pack()
    mat = material(key)
    tree = mat.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tree.nodes.active = tex
    tex.location = (-540, 320)
    tree.links.new(tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])


def finish():
    for key in ("Mackerel", "Honeycomb", "Mittens", "Gaiters"):
        oxide(key)
    for mat in bpy.data.materials:
        if mat.name not in (
            "Apricot",
            "Mackerel",
            "Honeycomb",
            "Mittens",
            "Gaiters",
            "Vanilla",
            "Biscuit",
            "Ear nectar",
            "Caramel",
        ):
            continue
        tree = mat.node_tree
        texture = tree.nodes.new("ShaderNodeTexNoise")
        texture.location = (-800, -240)
        texture.inputs["Scale"].default_value = 155
        texture.inputs["Detail"].default_value = 2
        bump = tree.nodes.new("ShaderNodeBump")
        bump.location = (-460, -240)
        bump.inputs["Distance"].default_value = 0.00017
        bump.inputs["Strength"].default_value = 0.22
        tree.links.new(texture.outputs[0], bump.inputs["Height"])
        tree.links.new(bump.outputs[0], tree.nodes["Principled BSDF"].inputs["Normal"])


def aim(ob, where):
    ob.rotation_euler = (V(where) - ob.location).to_track_quat("-Z", "Y").to_euler()


def studio():
    sc = bpy.context.scene
    cx = 0
    cy = -0.04

    # A woven oval studio mat with a rolled binding, outside the cat hierarchy.
    def oval(name, profile, c):
        return axial(
            name,
            "04 • Tea mat",
            [(z, cx, -46, x, y) for z, x, y in profile],
            96,
            c,
            "",
            axis="Z",
            studio=True,
        )

    oval(
        "Kingfisher felt",
        [
            (-18, 0, 0),
            (-18, 297, 442),
            (-16, 302, 447),
            (-12, 304, 449),
            (-6, 304, 449),
            (-2, 301, 446),
            (0, 296, 441),
            (0, 0, 0),
        ],
        lambda j, i: "Pool" if j != 2 else "Piping",
    )
    for i, w in enumerate([294, 283, 279]):
        ring(
            "Inlaid thread " + str(i),
            (0, -46, -0.51),
            (1, 0, 0),
            (0, 1, 0),
            [(w + 1.18 * cos(a), w + 145 + 1.18 * cos(a), 0.74 * sin(a)) for a in angles(8)],
            112,
            "Foam" if i != 1 else "Piping",
            "04 • Tea mat",
            studio=True,
        )
    # A single dashed inlay, restricted to the set.
    stitches = []
    stitches_faces = []
    for a in angles(144):
        p = V((289 * sin(a), -46 + 434 * cos(a), 0.32))
        tangent = V((289 * cos(a), -434 * sin(a), 0)).normalized()
        lateral = V((-tangent.y, tangent.x, 0))
        start = len(stitches)
        for z in (-0.4, 0.3):
            for t in angles(8):
                stitches.append((p + tangent * 4 * cos(t) + lateral * sin(t) + V((0, 0, z))) * M)
        stitches_faces.extend([list(range(start, start + 8))[::-1], list(range(start + 8, start + 16))])
        for k in range(8):
            i = start + k
            j = start + (k + 1) % 8
            stitches_faces.append([i, j, j + 8, i + 8])
    stitches_mesh = bpy.data.meshes.new("Saddle stitch")
    stitches_mesh.from_pydata(stitches, [], stitches_faces)
    item("144 running stitches", stitches_mesh, "04 • Tea mat")
    stitches_mesh.materials.append(material("Foam"))
    mat = material("Pool")
    nt = mat.node_tree
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 460
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = 0.48
    b.inputs["Distance"].default_value = 0.001
    noise.location = (-760, 100)
    b.location = (-430, 100)
    nt.links.new(noise.outputs[0], b.inputs["Height"])
    nt.links.new(b.outputs[0], nt.nodes["Principled BSDF"].inputs["Normal"])
    mesh = bpy.data.meshes.new("Sweep")
    profile = [
        (0.84, -0.0181),
        (1.16, -0.0181),
        (1.43, 0.02),
        (1.68, 0.138),
        (1.9, 0.36),
        (2.05, 0.74),
        (2.13, 1.35),
        (2.15, 6),
    ]
    verts = [(w * cos(a), w * sin(a), z) for w, z in profile for a in angles(96)]
    faces = [list(range(96))]
    for j in range(len(profile) - 1):
        for k in range(96):
            i = j * 96 + k
            t = j * 96 + (k + 1) % 96
            faces.append([t, i, i + 96, t + 96])
    mesh.from_pydata(verts, [], faces)
    for face in mesh.polygons:
        face.use_smooth = True
    obj = item("Sea glass", mesh, "04 • Tea mat")
    obj.scale = (1.55, 1.55, 1)
    mesh.materials.append(material("Backdrop"))
    cam = item("Sunrise", bpy.data.cameras.new("Portrait prime"), "06 • Lenses")
    sc.camera = cam

    def soft(name, pos, color, power, w):
        d = bpy.data.lights.new(name, "AREA")
        d.energy = power
        d.shape = "DISK"
        d.size = w
        d.color = color
        light = item(name, d, "05 • Softboxes")
        light.location = pos
        aim(light, (0, cy, 0.16))

    soft("Window", (-0.65, -0.84, 1.25), (1, 0.86, 0.72), 34, 1.12)
    soft("Sky", (0.92, -0.46, 0.70), (0.77, 0.9, 1), 15, 1.0)
    soft("Edge", (0.03, 0.82, 1.08), (1, 0.80, 0.58), 38, 0.72)
    soft("Bounce", (-0.10, -1.3, 0.24), (1, 0.95, 0.91), 8, 0.74)
    world = bpy.data.worlds.new("Cloud")
    world.use_nodes = True
    sc.world = world
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.43, 0.59, 0.69, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.45
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 56
    sc.cycles.use_denoising = True
    sc.cycles.device = "CPU"
    sc.cycles.seed = 17217
    sc.cycles.max_bounces = 6
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -0.35
    compose(32, 15, (0, -0.066, 0.17), 0.837)
    # Keep the inside of the cyclorama in F12, but never block a modeller
    # who zooms out past its walls.
    bpy.context.view_layer.update()
    bpy.data.objects["Sea glass"].hide_set(True)
    sc.render.filepath = "//first-light.png"
    note = bpy.data.texts.new("Marmalade • start here")
    note.write(
        "D04   /   FIRST LIGHT\n\nF12   Render the studio portrait.\n"
        "Select cat__root__rig. Its Catnap property closes both eyes (0 to 1).\n"
        "In the Action Editor, switch Stretch to Sun Salute. Try frame 16.\n"
        "To reset, switch to Stretch, frame 1, Catnap = 0.\n"
        "Press Shift-Alt-Z to toggle overlays if needed. The studio sweep is hidden only in the viewport.\n"
    )


def compose(azimuth, elevation, target, field):
    cam = bpy.context.scene.camera
    a, b = radians(azimuth), radians(elevation)
    cam.data.lens = 74
    cam.data.clip_start = 0.01
    cam.location = V(target) + V((sin(a) * cos(b), -cos(a) * cos(b), sin(b))) * (field * cam.data.lens / 36)
    aim(cam, target)


def sleepy_keys():
    """Close each glass eye along the actual cheek and withdraw its catchlights."""
    face = bpy.data.objects[PREFIX + "head"]
    for obj in bpy.context.scene.objects:
        if "eye_side" not in obj:
            continue
        sign = obj["eye_side"]
        centre = V((0.056 * sign, -0.3166, 0.158))
        inv = Matrix.Rotation(-sign * 0.33, 3, "Z")
        obj.shape_key_add(name="Basis")
        lid = obj.shape_key_add(name="Catnap")
        for vert in lid.data:
            p = inv @ (vert.co - centre)
            x = vert.co.x
            z = 0.162 - 0.008 * (p.x / 0.022) ** 2 + p.z * 0.109
            ok, hit, *_ = face.ray_cast((x, -0.45, z), (0, 1, 0))
            assert ok
            depth = 0.004 + p.y * 0.1 if not obj.name.startswith(PREFIX + "eye_") else p.y * 0.285
            vert.co = (x, hit.y + depth, z)


def blend_chain(keys, cutoffs, x):
    for k, (middle, radius) in enumerate(cutoffs):
        t = (x - middle + radius) / (2 * radius)
        if t <= 0:
            return [(keys[k], 1)]
        if t < 1:
            t = t * t * (3 - 2 * t)
            return [(keys[k], 1 - t), (keys[k + 1], t)]
    return [(keys[-1], 1)]


TAIL_BONES = ("tail", "tail.02", "tail.03", "tail.04", "tail.05")


def weights(ob, vert):
    key = ob["joint"]
    x, y, z = vert.co * 1000
    if key == "spine":
        return blend_chain(["neck", "chest", "spine", "hips"], [(-83, 14), (-8, 56), (99, 48)], y)
    if key == "plume":
        row = (
            vert.index // 14 + 1
            if vert.index < 14 * (len(PLUME) - 2)
            else (0 if vert.index == len(ob.data.vertices) - 2 else len(PLUME) - 1)
        )
        return blend_chain(TAIL_BONES, [(5.5, 2), (9.5, 2), (13, 1.5), (16.5, 1.7)], row)
    if key.startswith("reach."):
        side = key[-1]
        return blend_chain(
            ["mitt." + side, "reach." + side, "shoulder." + side], [(-293, 28), (-135, 64)], y
        )
    if key.startswith("hock."):
        side = key[-1]
        return blend_chain(["foot." + side, "hock." + side, "haunch." + side], [(51, 16), (103, 31)], z)
    return [(key, 1)]


def rigging():
    root = bpy.data.objects[ROOT]
    rig = item(PREFIX + "rig", bpy.data.armatures.new("Stretch • skeleton"), "01 • Marmalade")
    rig.parent = root
    rig.data.display_type = "STICK"
    rig.show_in_front = False
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, parent, a, b):
        part = rig.data.edit_bones.new(name)
        part.head = V(a) * M
        part.tail = V(b) * M
        if parent:
            part.parent = rig.data.edit_bones[parent]
            part.use_connect = (part.head - part.parent.tail).length < 1.0e-6
        return name

    bone("hips", None, (0, 177, 177), (0, 92, 164))
    bone("spine", "hips", (0, 92, 164), (0, -5, 138))
    bone("chest", "spine", (0, -5, 138), (0, -84, 129))
    bone("neck", "chest", (0, -84, 129), (0, -156, 151))
    bone("head", "neck", (0, -156, 151), (0, -302, 151))
    bone("bell", "neck", (0, -112, 61), (0, -118, 18))
    link = "hips"
    for name, i, j in zip(TAIL_BONES, [1, 5, 9, 13, 16], [5, 9, 13, 16, 22]):
        link = bone(name, link, PLUME[i][:3], PLUME[j][:3])
    for s, side in [(1, "l"), (-1, "r")]:
        bone("ear." + side, "head", (s * 92, -202, 218), (s * 121, -200, 280))
        link = bone("shoulder." + side, "chest", (s * 77, -45, 118), (s * 109, -135, 54))
        link = bone("reach." + side, link, (s * 109, -135, 54), (s * 92, -293, 26))
        bone("mitt." + side, link, (s * 92, -293, 26), (s * 90, -372, 24))
        link = bone("haunch." + side, "hips", (s * 89, 104, 187), (s * 101, 151, 103))
        link = bone("hock." + side, link, (s * 101, 151, 103), (s * 102, 156, 51))
        bone("foot." + side, link, (s * 102, 156, 51), (s * 101, 82, 20))
    bpy.ops.object.mode_set(mode="OBJECT")
    for ob in tuple(root.children):
        if ob.type != "MESH":
            continue
        ob.parent = rig
        for vertex in ob.data.vertices:
            pairs = weights(ob, vertex)
            assert abs(sum(w for _, w in pairs) - 1) < 1e-6
            for name, w in pairs:
                if w > 0:
                    group = ob.vertex_groups.get(name) or ob.vertex_groups.new(name=name)
                    group.add([vertex.index], w, "REPLACE")
        mod = ob.modifiers.new("Clay joints", "ARMATURE")
        mod.object = rig
    sleepy_keys()
    rig["Catnap"] = 0.0
    rig.id_properties_ui("Catnap").update(
        min=0.0, max=1.0, description="Close both eyelids and withdraw all four glints"
    )
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or not obj.data.shape_keys:
            continue
        lid = obj.data.shape_keys.key_blocks["Catnap"]
        driver = lid.driver_add("value").driver
        driver.type = "AVERAGE"
        variable = driver.variables.new()
        variable.type = "SINGLE_PROP"
        variable.targets[0].id = rig
        variable.targets[0].data_path = '["Catnap"]'
    ad = rig.animation_data_create()
    sc = bpy.context.scene
    sc.frame_start = 1
    sc.frame_end = 30
    sc.render.fps = 24

    def yaw_pitch_roll(bone, xyz):
        local = bone.bone.matrix_local.to_3x3()
        rot = Matrix.Identity(3)
        for a, r in zip("XYZ", xyz):
            rot = Matrix.Rotation(radians(r), 3, a) @ rot
        bone.rotation_quaternion = (local.inverted() @ rot @ local).to_quaternion()

    for name in ("Stretch", "Sun Salute"):
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        ad.action = action
        for t in [1, 30] if name == "Stretch" else [1, 14, 19, 30]:
            peak = t in (14, 19)
            rotations = (
                {
                    "head": (-6, 6, 7),
                    "tail": (4, 11, 4),
                    "tail.02": (0, 6, 4),
                    "tail.03": (0, -5, 2),
                    "tail.04": (7, -9, 0),
                    "tail.05": (4, -4, 0),
                    "ear.l": (0, 4, 3),
                    "ear.r": (0, -6, -4),
                    "bell": (-6, 4, 0),
                }
                if peak
                else {}
            )
            for b in rig.pose.bones:
                yaw_pitch_roll(b, rotations.get(b.name, (0, 0, 0)))
                b.keyframe_insert("rotation_quaternion", frame=t, group=b.name)
    ad.action = bpy.data.actions["Stretch"]
    sc.frame_set(1)
    bpy.context.view_layer.update()
    return rig


def handoff():
    root = bpy.data.objects[ROOT]
    files = Path("/workspace/exports")
    bpy.ops.object.select_all(action="DESELECT")
    for ob in (root, *root.children_recursive):
        ob.select_set(True)
    bpy.context.view_layer.objects.active = root
    glb = files / "cat.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format="GLB",
        use_selection=True,
        export_texcoords=True,
        export_skins=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_morph=True,
        # Keep the six manual GLB morphs independent of the skeletal clips.
        export_morph_animation=False,
        export_morph_normal=False,
        export_yup=True,
        export_materials="EXPORT",
    )
    spec = dict(
        title="Marmalade • First light",
        task="D04",
        root=ROOT,
        glb="exports/cat.glb",
        units="m",
        forward="-Y in Blender",
        meshes=sorted(o.name for o in root.children_recursive if o.type == "MESH"),
        bones=list(bpy.data.objects[PREFIX + "rig"].data.bones.keys()),
        actions=["Stretch", "Sun Salute"],
        expression="Catnap",
        blend_control='cat__root__rig["Catnap"]',
        glb_morphs="Set Catnap on both eyes and their four highlights together.",
        mat_included=False,
    )
    (files / "cat_spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb), import_pack_images=True)
    root = bpy.data.objects[ROOT]
    assert sorted(o.name for o in root.children_recursive if o.type == "MESH") == spec["meshes"]
    rig = next(o for o in root.children_recursive if o.type == "ARMATURE")
    assert set(rig.data.bones.keys()) == set(spec["bones"])
    helpers = {b.custom_shape for b in rig.pose.bones if b.custom_shape}
    leftovers = [ob for ob in bpy.data.objects if ob.type == "MESH" and ob.name not in spec["meshes"]]
    assert all(o in helpers for o in leftovers)
    assert all(any(a.name.startswith(key) for a in bpy.data.actions) for key in spec["actions"])
    assert all(
        o.data.uv_layers and any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers)
        for o in root.children_recursive
        if o.type == "MESH"
    )
    print(
        "GLB",
        len(spec["meshes"]),
        list(bpy.data.actions.keys()),
        "bone helpers",
        [o.name for o in leftovers],
    )


def presentation():
    # A usable first view on opening every milestone, without loading Eevee.
    bpy.ops.object.select_all(action="DESELECT")
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            region = space.region_3d
            region.view_location = (0, -0.054, 0.17)
            region.view_distance = 1.03
            region.view_rotation = V((-0.50, 0.80, -0.29)).to_track_quat("-Z", "Y")
            region.view_perspective = "PERSP"
            space.clip_start = 0.002
            if screen.name == "Layout":
                space.overlay.show_overlays = False
                space.shading.type = "SOLID"
                space.shading.color_type = "TEXTURE"
                space.shading.show_cavity = True
                space.shading.cavity_type = "WORLD"
    for mat in bpy.data.materials:
        if mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type == "TEX_IMAGE":
                    mat.node_tree.nodes.active = node


def save():
    presentation()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=SCENE, compress=True)


def commission(step):
    if step in (1, 2):
        character(step == 2)
    if step == 3:
        finish()
    if step == 4:
        rigging()
        studio()
    if step == 5:
        handoff()
        return
    save()
