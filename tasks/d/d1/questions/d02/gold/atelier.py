"""Earl Grey, a seal point Ragdoll at afternoon tea. Dimensions in the design tables are millimetres."""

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

FORM = "01 • Earl Grey"
FACE = "02 • Expression"
FINERY = "03 • Florentine copper"
SALON = "05 • Tea atelier"
PALETTE = {
    "Study": ("dcdbd2", 0.71),
    "Milk": ("fbeedd", 0.72),
    "Ruff": ("faf0de", 0.61),
    "Oat": ("ecd8be", 0.76),
    "Shade": ("a88a74", 0.79),
    "Seal": ("463239", 0.70),
    "Velvet": ("33232b", 0.65),
    "Ear": ("69474a", 0.71),
    "Shell": ("ba7874", 0.72),
    "Sable": ("644849", 0.68),
    "Powder": ("957368", 0.72),
    "Porcelain": ("fbf3db", 0.35),
    "Whisker": ("fff4e0", 0.48),
    "Brow": ("ead1b7", 0.54),
    "Truffle": ("633337", 0.43),
    "Ink": ("170e17", 0.53),
    "Lid": ("21151c", 0.51),
    "Lagoon": ("286ab0", 0.24),
    "Pupil": ("040711", 0.14),
    "Pearl": ("fffff3", 0.12),
    "Mallard": ("174e59", 0.26, 0.14),
    "Gilt": ("eec073", 0.24, 0.86),
    "Satin copper": ("c98158", 0.29, 0.78),
    "Dark rim": ("4b2821", 0.37, 0.37),
}
SLIPS = {
    "Mask": "684c4a",
    "Saddle": "ecdbc4",
    "Brush": "63494a",
    "Lynx": "96615c",
    "Boot": "755a53",
    "Iris": "439ee0",
    "Cheek": "946e61",
}
for k, v in SLIPS.items():
    PALETTE[k] = (v, 0.18 if k == "Iris" else 0.73)


def rgb(hexcode):
    return tuple(int(hexcode[i : i + 2], 16) / 255 for i in (0, 2, 4))


def linear(hexcode):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in rgb(hexcode))


def material(key):
    existing = bpy.data.materials.get(key)
    if existing:
        return existing
    h, r, *metal = PALETTE[key]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    shader = m.node_tree.nodes.get("Principled BSDF")
    m.diffuse_color = (*linear(h), 1)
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
    data = bpy.data.meshes.new(name + " • shell")
    data.from_pydata(verts, [], faces)
    slots = list(dict.fromkeys(colors))
    for slot in slots:
        data.materials.append(material(slot))
    uv = data.uv_layers.new(name="Silk")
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
    root = item(ROOT, None, "01 • Earl Grey")
    root.empty_display_size = 0.03
    root["Edition"] = "Earl Grey • Salon No. 02"
    bpy.context.scene.name = "Earl Grey  |  Four O’Clock"


def ring(role, center, u, v, section, count, coat, group=FINERY, bind="neck", studio=False):
    u, v = V(u), V(v)
    normal = u.cross(v).normalized()
    loops = [
        [V(center) + u * (x * sin(a)) + v * (y * cos(a)) + normal * z for a in angles(count)]
        for x, y, z in section
    ]
    return sculpt(role, group, loops, None, None, coat, close=True, bind=bind, studio=studio)


def regalia():
    hoop = ring(
        "collar",
        (0, -132, 230),
        (1, 0, 0),
        (0, 1, 0),
        [
            (79, 73, -9),
            (81, 75, -11),
            (84, 78, -11),
            (86, 80, -9),
            (86, 80, -6),
            (85, 79, -5),
            (85, 79, 5),
            (86, 80, 6),
            (86, 80, 9),
            (84, 78, 11),
            (80, 74, 11),
            (79, 73, 9),
        ],
        28,
        lambda j, i: "Mallard" if j == 5 else "Gilt" if j in (4, 6) else "Satin copper",
    )
    for vertex in hoop.data.vertices:
        vertex.co.z += (vertex.co.y + 0.132) * 0.195
    ring(
        "bail",
        (0, -213, 201),
        (1, 0, 0),
        (0, 0, 1),
        [(7 + 2.1 * cos(a), 8 + 2.1 * cos(a), 2.1 * sin(a)) for a in angles(6)],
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
    profile = [(199 + (z - 55) * 0.87, x, -216, w * 0.87, h * 0.87) for z, x, y, w, h in profile]
    axial(
        "bell",
        FINERY,
        profile,
        18,
        lambda j, i: "Satin copper" if j in (3, 5) else "Gilt",
        "bell",
        axis="Z",
    )
    drop("bell_keyhole", (0, -230, 172), (3, 1.35, 3), "Dark rim", 8, 3, FINERY, "bell")
    strand(
        "bell_slot",
        [
            (0, -230, 172, 0),
            (0, -230, 171, 1.2),
            (0, -228, 168, 1.1),
            (0, -224.5, 164, 1.12),
            (0, -219, 163, 0),
        ],
        "Dark rim",
        5,
        FINERY,
        "bell",
        (1, 0, 0),
    )


# All sections specify true full-size anatomy in millimetres. The belly
# settles behind a soft, projecting breast bib. Each metacarpus turns inward.
BACK = [
    (-192, 0, 125, 0, 0),
    (-185, 0, 125, 34, 42),
    (-173, 0, 127, 61, 68),
    (-154, 0, 127, 83, 82),
    (-129, 0, 126, 99, 92),
    (-96, 0, 123, 112, 97),
    (-57, 0, 122, 119, 100),
    (-17, 0, 124, 125, 106),
    (28, 0, 126, 129, 113),
    (71, 0, 129, 135, 119),
    (109, 0, 130, 138, 122),
    (143, 0, 132, 135, 120),
    (175, 0, 131, 128, 115),
    (205, 0, 129, 111, 103),
    (229, 0, 127, 84, 81),
    (245, 0, 126, 52, 51),
    (252, 0, 126, 25, 24),
    (255, 0, 126, 0, 0),
]
# The throat narrows behind the collar before flaring out at the cheeks.
SKULL = [
    (168, 0, -119, 0, 0),
    (183, 0, -124, 56, 49),
    (202, 0, -130, 69, 63),
    (218, 0, -132, 71, 64),
    (234, 0, -132, 70, 63),
    (246, 0, -138, 71, 66),
    (254, 0, -142, 78, 72),
    (263, 0, -143, 92, 78),
    (275, 0, -142, 104, 81),
    (288, 0, -142, 108, 81),
    (302, 0, -141, 104, 79),
    (315, 0, -140, 100, 78),
    (329, 0, -138, 96, 77),
    (343, 0, -135, 87, 72),
    (355, 0, -132, 74, 63),
    (364, 0, -130, 57, 47),
    (370, 0, -130, 37, 30),
    (373, 0, -130, 19, 16),
    (374, 0, -130, 0, 0),
]
BRUSH = [
    (0, 197, 119, 0),
    (-4, 214, 113, 24),
    (-18, 242, 96, 34),
    (-47, 264, 81, 38),
    (-83, 272, 67, 40),
    (-120, 268, 54, 42),
    (-157, 246, 49, 43),
    (-182, 210, 47, 44),
    (-197, 164, 47, 45),
    (-201, 114, 49, 46),
    (-202, 67, 51, 47),
    (-201, 20, 53, 48),
    (-198, -25, 54, 48),
    (-194, -68, 54, 47),
    (-187, -110, 55, 46),
    (-175, -149, 55, 44),
    (-156, -181, 56, 40),
    (-132, -205, 60, 35),
    (-112, -220, 67, 28),
    (-95, -228, 75, 21),
    (-82, -230, 80, 13),
    (-71, -230, 83, 0),
]


def trunk():
    # Separate the fine throat silk from the denser guard coat on the back.
    def coat(band, _index):
        return "Ruff" if band < 4 else "Saddle"

    axial("body", FORM, BACK, 24, coat, "spine", v=[(q[0] + 192) / 447 for q in BACK[1:-1]])
    loops = []
    for z, x, y, w, h in SKULL[1:-1]:
        ring = []
        for a in angles(32):
            X = x + w * sin(a)
            Y = y - h * cos(a)
            if cos(a) > 0:

                def oval(x0, z0, sx, sz):
                    return exp(-(((abs(X) - x0) / sx) ** 2) - ((z - z0) / sz) ** 2)

                Y += (
                    5 * oval(35, 305, 21, 16)
                    - 7 * oval(35, 327, 23, 12)
                    - 10 * oval(0, 291, 16, 27)
                    - 7 * oval(0, 261, 34, 15)
                )
            ring.append((X, Y, z))
        loops.append(ring)

    def color(j, i):
        # Seal bridge meets the dark skin at the root of the nose.
        if j == 7 and i in (15, 16):
            return "Seal"
        return "Mask"

    sculpt(
        "head",
        FORM,
        loops,
        (0, -119, 168),
        (0, -130, 374),
        color,
        v=[(q[0] - 168) / 206 for q in SKULL[1:-1]],
        bind="skull",
    )
    strand("tail", BRUSH, "Brush", 14, FORM, "plume", (0, 0, 1))


def limbs(sign, side):
    fore = [
        (0, 46, -116, 0, 0),
        (0, 46, -116, 24, 33),
        (4, 42, -118, 32, 39),
        (13, 39, -122, 36, 46),
        (25, 42, -123, 38, 47),
        (35, 49, -121, 37, 42),
        (45, 62, -119, 35, 41),
        (54, 74, -114, 33, 39),
        (65, 85, -106, 34, 38),
        (84, 90, -94, 36, 39),
        (105, 92, -83, 37, 42),
        (128, 86, -78, 37, 45),
        (155, 73, -72, 33, 44),
        (181, 63, -61, 0, 0),
    ]
    back = [
        (0, 78, 97, 0, 0),
        (0, 78, 97, 24, 45),
        (6, 80, 98, 30, 54),
        (15, 82, 103, 35, 62),
        (26, 84, 109, 38, 64),
        (36, 85, 118, 36, 63),
        (52, 86, 136, 36, 58),
        (70, 93, 143, 43, 60),
        (92, 94, 134, 49, 67),
        (118, 93, 122, 52, 77),
        (144, 90, 111, 51, 76),
        (166, 87, 113, 43, 66),
        (187, 82, 116, 32, 49),
        (206, 75, 123, 0, 0),
    ]
    for tag, data, key in (("f", fore, "wrist."), ("b", back, "hock.")):

        def point(q, a):
            z, x, y, w, h = q
            ridge = (
                exp(-(((abs(sin(a)) - 0.38) / 0.145) ** 2)) * max(0, cos(a)) ** 4 * max(0, (44 - z) / 44)
            )
            return (sign * x + w * sin(a), y - h * cos(a) + 6.7 * ridge, z)

        def tones(j, i):
            return "Seal" if j <= 0 else "Boot"

        sculpt(
            "paw_" + tag + side,
            FORM,
            [[point(q, a) for a in angles(16)] for q in data[1:-1]],
            point(data[0], 0),
            point(data[-1], 0),
            tones,
            bind=key + side,
        )


def ears(sign, side):
    border = [
        (37, 348),
        (43, 364),
        (53, 382),
        (67, 401),
        (81, 416),
        (91, 423),
        (96, 421),
        (100, 411),
        (103, 393),
        (104, 371),
        (102, 352),
        (97, 332),
        (86, 322),
        (69, 326),
        (54, 336),
    ]

    def pos(x, z, k, d):
        x = 73 + k * (x - 73)
        z = 365 + k * (z - 365)
        return sign * x, -136 + 0.25 * (z - 365) + 0.31 * (x - 73) + d, z

    sections = [
        (0.63, 18),
        (0.90, 11),
        (1.0, 1),
        (0.96, -13),
        (0.85, -18),
        (0.73, -16),
        (0.56, -9),
        (0.31, -6),
    ]

    def tint(j, i):
        if j == 4:
            return "Sable"
        if j == 5:
            return "Ear"
        if j >= 6:
            return "Shell"
        return "Lynx"

    sculpt(
        "ear_" + side,
        FORM,
        [[pos(x, z, k, d) for x, z in border] for k, d in sections],
        pos(74, 360, 1, 23),
        pos(74, 360, 1, -5),
        tint,
        bind="ear." + side,
    )


def lens(s, side):
    origin = V((s * 36, -211.7, 306))
    R = Matrix.Rotation(s * 0.30, 3, "Z") @ Matrix.Rotation(-s * 0.13, 3, "Y")

    def point(x, y, z):
        return origin + R @ V((x, y, z))

    loops = []
    # The outer lid folds back against the orbital rim. Separate iris and pupil
    # rings allow a rounded, tapering aperture without a flat decal.
    for j, (w, h, y, dx, dz) in enumerate(
        [
            (17, 11, 8, 0, 0),
            (21.4, 14.6, 1, 0, 0),
            (21, 14, -3, 0, 0),
            (19.5, 12.1, -5.15, 0, 0),
            (15.1, 11.35, -6.94, -s * 0.6, 0.4),
            (13.43, 10.86, -8.4, -s * 1.81, 0.8),
            (8.96, 9.64, -9.8, -s * 2.38, 1),
            (7.68, 8.82, -10.4, -s * 2.38, 1.4),
            (4.8, 6.43, -10.9, -s * 2.38, 1.5),
        ]
    ):
        loops.append(
            [
                point(
                    w * sin(a) + dx,
                    y + (1.2 * abs(sin(a)) ** 2 if j < 4 else 0),
                    h * cos(a) * (1 - 0.30 * sin(a) ** 2 if j < 5 else 1) + dz,
                )
                for a in angles(20)
            ]
        )

    def colors(j, i):
        if j == 4:
            return "Lagoon"
        if j < 3:
            return "Lid"
        if j >= 7:
            return "Pupil"
        return "Iris"

    # The first material is the exposed sapphire iris rim.
    eye = sculpt("eye_" + side, FACE, loops, point(0, 10, 0), point(-s * 2.38, -11.23, 1.5), colors)
    # Preserve semantic ordering of swatches when editing the eye.
    order = ["Lagoon", "Iris", "Pupil", "Lid"]
    mats = [eye.data.materials[p.material_index].name for p in eye.data.polygons]
    eye.data.materials.clear()
    for m in order:
        eye.data.materials.append(material(m))
    for p, m in zip(eye.data.polygons, mats, strict=True):
        p.material_index = order.index(m)
    dots = [
        drop("sun_" + side, point(-5.8, -10.03, 5.6), (2.06, 1.12, 1.62), "Pearl", 8, 3, twist=R),
        drop("spark_" + side, point(5.7, -10.2, -3.4), (1.05, 0.68, 0.93), "Pearl", 7, 3, twist=R),
    ]
    for item_ in [eye, *dots]:
        item_["eye_side"] = s


def expression():
    drop("chin", (0, -221, 256), (21, 12, 10), "Powder", 12, 4)
    for s, side in ((1, "l"), (-1, "r")):
        drop(
            "muzzle_" + side,
            (s * 17, -224, 271),
            (24, 15.9, 14.9),
            "Cheek",
            14,
            6,
            twist=Matrix.Rotation(s * 0.2, 3, "Z"),
        )
        strand(
            "smile_" + side,
            [
                (0, -238, 277, 0),
                (0, -238, 269, 1.2),
                (3 * s, -237, 263, 1.35),
                (10 * s, -236, 260, 1.20),
                (18 * s, -235, 259, 0.94),
                (25 * s, -231, 260, 0),
            ],
            "Ink",
            5,
        )
        for j in range(5):
            strand(
                f"whisker_{side}{j}",
                [
                    (s * (19 - j), -232, 276 - j * 3.4, 0),
                    (s * (26 - j), -240, 277 - j * 3.3, 0.33),
                    (s * (48 - j), -250 + j * 0.9, 281 - j * 5.7, 0.255),
                    (s * (82 - j * 3), -251 + j * 2, 285 - j * 9.25, 0.197),
                    (s * (122 - j * 5), -241 + j * 2, 284 - j * 11.5, 0.135),
                    (s * (155 - j * 7), -217 + j * 2, 272 - j * 14, 0),
                ],
                "Whisker",
                4,
            )
        for j in range(2):
            strand(
                f"brow_{side}{j}",
                [
                    (s * 40, -193, 322, 0),
                    (s * (46 + j * 5), -208, 331, 0.31),
                    (s * (57 + j * 10), -219, 346, 0.226),
                    (s * (72 + j * 16), -219, 358, 0.157),
                    (s * (83 + j * 22), -214, 363, 0),
                ],
                "Brow",
                4,
            )
        drop(
            "nostril_" + side,
            (s * 6, -243, 282.2),
            (2.6, 1.25, 1.6),
            "Ink",
            7,
            3,
            warp=lambda x, y, z: (x, y, z + 0.28 * s * x),
        )
    drop(
        "nose",
        (0, -237, 281),
        (11, 7, 7.4),
        "Truffle",
        12,
        5,
        warp=lambda x, y, z: (x * (0.85 + 0.48 * z), y, z),
    )


def character(finished):
    reset()
    trunk()
    for sign, side in [(1, "l"), (-1, "r")]:
        limbs(sign, side)
        ears(sign, side)
        lens(sign, side)
    bpy.context.view_layer.update()
    for s, side in [(1, "l"), (-1, "r")]:
        upper_lid(s, side)
    expression()
    if finished:
        regalia()
    else:
        for o in bpy.context.scene.objects:
            if o.type == "MESH":
                o.data.materials.clear()
                o.data.materials.append(material("Study"))
    bpy.context.view_layer.update()
    print("Form", sum(len(o.data.loop_triangles) for o in bpy.context.scene.objects if o.type == "MESH"))


def mix(a, b, q):
    return a * (1 - q) + b * q


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


TEXTURES = {
    "Mask": (1536, 896),
    "Saddle": (1024, 768),
    "Lynx": (512, 512),
    "Boot": (512, 512),
    "Brush": (768, 1024),
    "Cheek": (512, 384),
    "Iris": (1024, 384),
}


def tint(key, u, v):
    """Colour in the loft's intrinsic UVs. The same functions colour the guard hairs."""
    a = (u - 0.5) * tau
    z = np.broadcast_arrays(u, v)[0] * 0
    grain = np.sin(57 * a + 3 * np.sin(17 * v) + 2 * np.sin(33 * a - 24 * v))
    ripple = np.sin(107 * a + 6 * np.sin(13 * v) + 0.8 * grain)

    def oil(start):
        return np.array(rgb(start), dtype=np.float32) + z[..., None]

    col = oil(SLIPS[key])

    def wash(h, amount):
        nonlocal col
        col = mix(col, np.array(rgb(h), dtype=np.float32), np.clip(amount, 0, 1)[..., None])

    def dab(x, y, dx, dy):
        return np.exp(-(((X - x) / dx) ** 2) - ((Y - y) / dy) ** 2) * ramp(2.0, 1.32, np.abs(a))

    if key == "Mask":
        Y = 168 + 206 * v
        X = np.abs(np.sin(a)) * np.interp(Y, [s[0] for s in SKULL], [s[3] for s in SKULL])
        col = oil("f9edda")
        wash("cab19a", 0.93 * ramp(257, 366, Y))
        wash("977a68", 0.74 * ramp(240, 344, Y) * ramp(0.28, 1.09, np.abs(a)))
        mask = np.maximum(np.maximum(dab(0, 298, 56, 54), dab(37, 306, 48, 39)), dab(11, 279, 49, 39))
        f = np.clip((Y - 238) / 30, 0, 1)
        mask = mask + 0.018 * grain + 0.018 * ripple
        wash("8b6653", ramp(0.045, 0.49, mask) * f)
        wash("5b3d3c", ramp(0.09, 0.62, mask) * f)
        wash("32202a", ramp(0.29, 0.809, mask) * f)
        wash("221722", 0.92 * dab(36, 306, 29, 18))
        wash("30242a", 0.72 * dab(0, 288, 25, 32))
        wash("875347", 0.56 * dab(57, 318, 20, 8))
        wash("d7ab88", 0.64 * dab(38, 329 + 0.05 * X, 19, 6))
        wash("ca9680", 0.39 * dab(44, 289 + 0.03 * X, 20, 4))
        wash("c5ae98", 0.42 * dab(0, 351, 10, 23))
        wash("4d3537", 0.43 * dab(13, 344, 7, 16))
        wash("ffecd3", 0.33 * dab(0, 238, 49, 18))
    elif key == "Cheek":
        col = oil("634747")
        wash("4a3232", ramp(0.38, 0.83, v) * 0.92)
        wash("ac8771", ramp(0.4, 0.1, v))
        for x, y in (
            (0.452, 0.53),
            (0.517, 0.63),
            (0.56, 0.43),
            (0.50, 0.375),
            (0.60, 0.52),
            (0.41, 0.38),
            (0.38, 0.54),
        ):
            wash("372226", 0.92 * np.exp(-(((u - x) / 0.012) ** 2) - ((v - y) / 0.038) ** 2))
    elif key == "Boot":
        col = oil("402d34")
        wash("755250", ramp(0.13, 0.43, v + 0.016 * grain + 0.013 * ripple))
        wash("c6a28a", ramp(0.329, 0.57, v + 0.017 * grain))
        wash("ecd6bc", ramp(0.46, 0.76, v - 0.03 * np.cos(4 * a)))
        wash("301e22", 0.95 * np.exp(-(((abs(a) - 0.399) / 0.055) ** 2)) * ramp(0.44, 0.15, v))
        wash("ad8071", 0.4 * np.exp(-(((abs(a) - 0.685) / 0.13) ** 2)) * ramp(0.36, 0.19, v))
    elif key == "Lynx":
        col = oil("412b33")
        wash("30222a", 0.68 * ramp(0.40, 0.1, v) + 0.5 * ramp(0.24, 0, abs(u - 0.31)))
        wash("976353", 0.8 * ramp(0.41, 0.74, v))
    elif key == "Brush":
        col = oil("ac8270")
        wash("704f48", ramp(0.0, 0.31, v + 0.024 * grain))
        wash("3c2c34", ramp(0.19, 0.89, v))
        wash("231922", ramp(0.86, 1, v))
        wash("a17c68", 0.20 * np.cos(a + v * 1.7) ** 6)
    elif key == "Saddle":
        col = oil("f8ecda")
        wash("d2b59c", 0.86 * ramp(0.3, 0.87, v) * ramp(2.2, 0.06, np.abs(a)))
        wash("a48573", 0.5 * ramp(0.54, 0.94, v) * ramp(1.7, 0.23, np.abs(a)))
        wash("fcefd9", 0.58 * ramp(0.76, 0.98, v) * ramp(0.7, 2, np.abs(a)))
        wash("fffcf3", 0.60 * ramp(0.37, 0.09, v))
        wash("dfc1a0", 0.22 * np.exp(-(((v - 0.235 + 0.085 * np.cos(a * 3)) / 0.063) ** 2)))
    elif key == "Iris":
        col = oil("1550ac")
        wash("193054", ramp(0.51, 0.41, v))
        wash("68d9ff", ramp(0.43, 0.7, v))
        wash("afeaff", ramp(0.35, -0.96, np.cos(a)) * 0.67)
        veins = (
            np.sin(83 * a + np.sin(v * 17) + 0.58 * grain)
            + np.sin(121 * a - v * 21)
            + np.sin(48 * a + v * 35)
        ) / 3
        wash("012c69", 0.46 + 0.38 * veins)
        wash("04173f", ramp(0.72, 0.818, v))
        wash("aaf3ff", 0.66 * np.exp(-(((v - 0.747 - 0.009 * grain) / 0.025) ** 2)))
        wash("041324", 0.74 * ramp(0.2, 1, np.cos(a)))
    if key != "Iris":
        fibre = np.sin(411 * a + 4 * grain + 3 * np.sin(19 * v + 7 * a))
        col += (0.014 * grain + 0.013 * ripple + 0.022 * fibre)[..., None]
    if key == "Mask":
        wash("463239", ramp(0.29, 0.197, abs(a)) * ramp(269, 275, Y) * ramp(295, 288, Y))
    return np.clip(col, 0, 1)


def glaze(key, image, normal):
    """Build the final UV shader on the material used for the coloured maquette."""
    tree = material(key).node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    output.location = (360, 60)
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = PALETTE[key][1]
    paint = tree.nodes.new("ShaderNodeTexImage")
    paint.image = image
    paint.location = (-560, 270)
    tree.links.new(paint.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    if normal is None:
        bsdf.inputs["Coat Weight"].default_value = 0.68
        bsdf.inputs["Coat Roughness"].default_value = 0.12
    else:
        bsdf.inputs["Sheen Weight"].default_value = 0.27 if key == "Ruff" else 0.15
        bsdf.inputs["Sheen Roughness"].default_value = 0.48 if key == "Ruff" else 0.62
        relief = tree.nodes.new("ShaderNodeTexImage")
        relief.image = normal
        relief.location = (-640, -140)
        decode = tree.nodes.new("ShaderNodeNormalMap")
        decode.location = (-325, -180)
        tree.links.new(relief.outputs["Color"], decode.inputs["Color"])
        tree.links.new(decode.outputs["Normal"], bsdf.inputs["Normal"])
    tree.nodes.active = paint


def finish():
    for k, (w, h) in TEXTURES.items():
        u = (np.arange(w, dtype=np.float32)[None, :] + 0.5) / w
        v = (np.arange(h, dtype=np.float32)[:, None] + 0.5) / h
        rgba = np.ones((h, w, 4), np.float32)
        colors = tint(k, u, v)
        rgba[:, :, :3] = colors
        image = bpy.data.images.new(k + " • silk", width=w, height=h, alpha=False)
        image.pixels.foreach_set(rgba.ravel())
        image.update()
        image.pack()
        normal = None
        if k != "Iris":
            # glTF uses tangent normals. Feeding a height map to a Bump node
            # would make the 4.2 exporter reuse the colour image as a normal map.
            grain = colors.mean(axis=-1)
            dv, du = np.gradient(grain)
            tangents = np.stack([-du * 2.4, -dv * 2.4, np.ones_like(grain)], axis=2)
            tangents /= np.linalg.norm(tangents, axis=2, keepdims=True)
            rgba[:, :, :3] = 0.5 * tangents + 0.5
            normal = bpy.data.images.new(k + " • normal", width=w, height=h, alpha=False, is_data=True)
            normal.colorspace_settings.name = "Non-Color"
            normal.pixels.foreach_set(rgba.ravel())
            normal.update()
            normal.pack()
        glaze(k, image, normal)
        if k == "Saddle":
            # The satin bib and guard coat share a continuous painted surface.
            glaze("Ruff", image, normal)


def illuminate(name, pos, target, color, power, w, h=None):
    d = bpy.data.lights.new(name, "AREA")
    d.energy = power
    d.shape = "RECTANGLE" if h else "DISK"
    d.size = w
    d.color = color
    if h:
        d.size_y = h
    obj = item(name, d, "06 • Softboxes")
    obj.location = pos
    obj.rotation_euler = (V(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def studio():
    sc = bpy.context.scene
    cam = item("Salon", bpy.data.cameras.new("Eighty-five"), "07 • Lenses")
    sc.camera = cam
    subject = (0, 0, 0.179)
    illuminate("Window", (-0.65, -0.65, 0.863), subject, (1, 0.89, 0.79), 27, 0.55, 0.87)
    illuminate("Sky", (0.69, -0.57, 0.578), subject, (0.82, 0.90, 1), 14, 0.75)
    illuminate("Edge", (0.13, 0.67, 0.836), subject, (1, 0.84, 0.62), 35, 0.50)
    illuminate("Reflector", (-0.18, -0.9, 0.25), subject, (0.89, 0.94, 1), 3, 0.38)
    world = bpy.data.worlds.new("Salon")
    world.use_nodes = True
    sc.world = world
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.60, 0.68, 0.76, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.40
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.cycles.device = "CPU"
    sc.cycles.seed = 17217
    sc.cycles.max_bounces = 5
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -0.33
    compose(16, 16, (0.022, -0.077, 0.168), 0.852)
    stage()
    sc.render.filepath = "//salon.png"
    info = bpy.data.texts.new("Earl Grey • start here")
    info.write(
        "D02  •  Earl Grey at Four O’Clock\n"
        "F12 for the tea salon. Shift Alt Z for overlays.\n"
        "Select cat__root__rig to adjust Slow Blink from 0 to 1.\n"
        "In the Action Editor choose Teatime and go to frame 16. Reset to Loaf, frame 1.\n"
        "The groom follows the skin through Silk UV. Its curves are in 04 • Hand combed silk.\n"
        "The GLB has the same textured mesh. Set all eight Slow Blink morphs together.\n"
    )


TEA = "08 • Pâtisserie"
SET = "09 • Conservatory"


def lathe(label, centre, profile, glazes, n=96, group=TEA, lobes=0):
    cx, cy = centre

    def turn(q, a):
        r, z = q
        r = r * (1 + lobes * 0.007 * sin(a * 20))
        return (cx + r * sin(a), cy - r * cos(a), z)

    return sculpt(
        label,
        group,
        [[turn(q, a) for a in angles(n)] for q in profile[1:-1]],
        turn(profile[0], 0),
        turn(profile[-1], 0),
        glazes,
        studio=True,
    )


def petals(label, motifs, group=TEA):
    # Batch thousands of small, shaped brush marks into one raised ornamental inlay.
    verts = []
    faces = []
    coats = []
    for center, u, v, key in motifs:
        c = V(center)
        u = V(u)
        v = V(v)
        normal = u.cross(v).normalized()
        start = len(verts)
        verts.extend([(c + normal * 0.25) * M, (c - normal * 0.25) * M])
        for a in angles(10):
            verts.append((c + u * sin(a) + v * cos(a)) * M)
        for j in range(10):
            i = start + 2 + j
            k = start + 2 + (j + 1) % 10
            faces.extend([(start, k, i), (start + 1, i, k)])
            coats.extend([key, key])
    data = bpy.data.meshes.new(label)
    data.from_pydata(verts, [], faces)
    item(label, data, group)
    slots = list(dict.fromkeys(coats))
    for key in slots:
        data.materials.append(material(key))
    for f, k in zip(data.polygons, coats, strict=True):
        f.use_smooth = True
        f.material_index = slots.index(k)


def ripple_band(name, center, z, radius, width, height, coat, group=SALON, lobes=0):
    x, y = center

    def line(a, b):
        r = radius + width * cos(b) + lobes * sin(32 * a)
        return x + r * sin(a), y - r * cos(a), z + height * sin(b)

    sculpt(
        name,
        group,
        [[line(a, b) for a in angles(256)] for b in angles(6)],
        None,
        None,
        coat,
        close=True,
        studio=True,
    )


def saucer(label, loc):
    def glaze(j, i):
        if j in (5, 6, 7, 10):
            return "Gilt"
        return "Celadon" if j in (3, 4, 8, 9) else "Bone china"

    lathe(
        label,
        loc,
        [
            (0, -7),
            (35, -7),
            (41, -7),
            (51, -4),
            (71, 3),
            (88, 8),
            (92, 10),
            (92.6, 11),
            (91, 12),
            (88, 11.4),
            (80, 9),
            (73, 6.6),
            (71, 5.9),
            (48, 0.1),
            (43, 0),
            (0, 0),
        ],
        glaze,
        128,
        lobes=0.58,
    )
    flourishes = []
    for a in angles(48):
        n = V((sin(a), -cos(a), 0))
        t = V((cos(a), sin(a), 0))
        c = V((*loc, 10.58)) + n * (84 + 0.27 * sin(20 * a))
        flourishes.append(
            (c, t * (1.6 if len(flourishes) % 2 else 0.82), n * 1.5 + V((0, 0, 0.46)), "Honey")
        )
    petals(label + " • 48 pearls", flourishes)


def cup():
    loc = (286, -270)
    saucer("Chantilly • saucer", loc)

    def glaze(j, i):
        if j in (0, 2, 6, 9, 13, 14, 16):
            return "Gilt"
        return "Celadon" if j in (1, 7, 8, 12) else "Bone china"

    lathe(
        "Chantilly • fluted cup",
        loc,
        [
            (0, 0),
            (29, 0),
            (30, 1),
            (30, 6),
            (29, 8),
            (38, 12),
            (49, 22),
            (54, 31),
            (55, 32),
            (56.8, 37),
            (57.1, 38),
            (59, 50),
            (60, 58),
            (61.1, 62),
            (62, 64),
            (62.2, 65),
            (61, 66),
            (59.8, 65),
            (58.6, 62),
            (57, 51),
            (55, 41),
            (51, 31),
            (46, 23),
            (34, 15),
            (20, 12),
            (0, 12),
        ],
        glaze,
        128,
        lobes=0.35,
    )
    lathe(
        "Darjeeling",
        loc,
        [
            (0, 15),
            (23, 16),
            (37, 22),
            (50, 32),
            (55, 45),
            (56.95, 54),
            (57.5, 55.1),
            (56.3, 54.45),
            (52, 54.14),
            (45, 54.1),
            (0, 54.1),
        ],
        lambda j, i: "Orange pekoe" if j < 7 else "Tea",
        100,
    )
    # Raised enamel bluebells and gold leaves, laid against the cup's taper.
    marks = []
    for i, a in enumerate(angles(20)):
        n = V((sin(a), -cos(a), 0))
        t = V((cos(a), sin(a), 0))
        b = V((0, 0, 1)) + n * 0.162
        c = V((*loc, 50)) + n * 59.12
        for k in angles(5):
            d = t * sin(k) + b * cos(k)
            marks.append(
                (c + d * 2.72, d * 2.32, (t * cos(k) - b * sin(k)) * 1.28, "Indigo" if i % 2 else "Celadon")
            )
        marks.append((c + n * 0.21, t * 1.32, b * 1.32, "Gilt"))
        for sign in (1, -1):
            marks.append(
                (
                    c + t * (sign * 6.42) - b * 3 - n * 0.26,
                    t * 1.9 - b * sign * 2.15,
                    t * sign * 0.78 + b * 0.65,
                    "Gilt",
                )
            )
    petals("Chantilly • gentians", marks)
    # Sweep the porcelain handle through two attached volutes.
    path = [
        (56, 52, 2),
        (60, 54, 5),
        (65, 57, 5.4),
        (72, 60, 5.6),
        (79, 61, 5.6),
        (85, 60, 5.4),
        (90, 57, 5),
        (92, 51, 4.8),
        (91, 44, 4.4),
        (87, 38, 4),
        (80, 33, 3.8),
        (72, 28, 3.6),
        (65, 22, 4),
        (62, 18, 4.5),
        (59, 16, 5.3),
        (54, 16, 4.4),
        (46, 21, 4.1),
        (43, 23, 1),
    ]
    e = V((0.93, 0.368, 0)).normalized()
    u = V((-0.368, 0.93, 0)).normalized()
    z = V((0, 0, 1))
    base = V((*loc, 0))

    def center(j):
        return base + path[j][0] * e + path[j][1] * z

    loops = []
    for j in range(1, len(path) - 1):
        r = path[j][2]
        v = (center(j + 1) - center(j - 1)).normalized().cross(u)
        loops.append([center(j) + r * (sin(a) * u + cos(a) * v) for a in angles(12)])
    sculpt(
        "Chantilly • scroll handle",
        TEA,
        loops,
        center(0),
        center(len(path) - 1),
        lambda j, i: "Gilt" if i in (0, 5, 6, 11) or j in (1, 12) else "Bone china",
        studio=True,
    )


def macarons():
    loc = (-105, -399)
    saucer("Dessert plate", loc)
    for name, dx, dy, color, seed in [
        ("Rose", 0, -28, "Rose", 1),
        ("Pistache", -30, 23, "Pistachio", 2),
        ("Bergamot", 31, 20, "Bergamot", 3),
    ]:
        center = (loc[0] + dx, loc[1] + dy)
        for inv in [-1, 1]:
            profile = [
                (0, 2),
                (21, 2),
                (26, 2.6),
                (27, 3.5),
                (26.8, 5.4),
                (26, 6.1),
                (27.3, 7.1),
                (27.7, 9),
                (26.4, 12),
                (24, 14),
                (18, 15.6),
                (10, 16.3),
                (0, 16.4),
            ]
            cap = lathe(
                name + (" • top" if inv == 1 else " • base"),
                center,
                [(r, 16.4 + inv * z) for r, z in profile],
                color,
                64,
            )
            rng = np.random.default_rng(seed + 11 * inv + 50)
            for vertex in cap.data.vertices:
                x, y, z = vertex.co * 1000
                if 2 < abs(z - 16.4) < 6.5:
                    vertex.co += V(rng.uniform(-0.00071, 0.00071, 3))
        lathe(
            name + " • ganache",
            center,
            [(0, 13), (24, 13), (26, 13.5), (26.6, 16.4), (26, 19.1), (24, 20), (0, 20)],
            "Crème",
            64,
        )
    for key in ("Rose", "Pistachio", "Bergamot"):
        texture(key, 51, 0.65, 0.00092)


def texture(key, scale, strength, distance):
    tree = material(key).node_tree
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 2
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    noise.location = (-680, -60)
    bump.location = (-330, -90)
    tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], tree.nodes["Principled BSDF"].inputs["Normal"])


def stage():
    PALETTE.update(
        {
            "Mulberry": ("245056", 0.72),
            "Sea salt": ("508088", 0.75),
            "Bone china": ("fff6dd", 0.24),
            "Celadon": ("125969", 0.28),
            "Indigo": ("243b60", 0.32),
            "Honey": ("f7ce88", 0.52),
            "Gilt thread": ("deaf63", 0.48, 0.47),
            "Rose": ("eb9189", 0.73),
            "Pistachio": ("a9ba77", 0.73),
            "Bergamot": ("f6b958", 0.73),
            "Crème": ("ffe7c0", 0.59),
            "Tea": ("57220c", 0.122),
            "Orange pekoe": ("ae4e0c", 0.17),
            "Cove": ("245052", 0.71),
            "Haze": ("fbc783", 0.38),
        }
    )
    lathe(
        "Sage velvet",
        (-27, 36),
        [(0, -7), (330, -7), (339, -5), (340, -2), (335, 0), (329, 0), (0, 0)],
        "Sea salt",
        192,
        group=SALON,
    )
    texture("Sea salt", 420, 0.44, 0.00076)
    for r, lobes in ((334, 0), (325, 4), (311, -4), (301, 0)):
        ripple_band("Couching " + str(r), (-27, 36), -0.05, r, 1.01, 0.56, "Gilt thread", lobes=lobes)
    sprigs = []
    for a in angles(32):
        u, v = V((sin(a), -cos(a), 0)), V((cos(a), sin(a), 0))
        c = V((-27, 36, 0.05)) + u * 318
        for s in (1, -1):
            sprigs.append((c + s * v * 8.7, v * 6 + s * u * 4.5, u * 1.87 - s * v * 1.15, "Honey"))
        sprigs.append((c, u * 2, v * 2, "Honey"))
    petals("Damask", sprigs, SALON)
    cup()
    macarons()
    # A curved backdrop keeps the horizon out of the portrait.
    path = [
        (-3200, -7.05),
        (640, -7.05),
        (810, 5),
        (957, 78),
        (1080, 240),
        (1170, 514),
        (1220, 940),
        (1230, 3100),
    ]
    sweep = bpy.data.meshes.new("Atrium")
    sweep.from_pydata(
        [(x, y * M, z * M) for y, z in path for x in (-5, 5)],
        [],
        [(i, i + 1, i + 3, i + 2) for i in range(0, 2 * len(path) - 2, 2)],
    )
    for face in sweep.polygons:
        face.use_smooth = True
    sweep.materials.append(material("Cove"))
    item("Atrium", sweep, SET)
    m = material("Haze")
    shader = m.node_tree.nodes["Principled BSDF"]
    shader.inputs["Emission Color"].default_value = (1, 0.62, 0.23, 1)
    shader.inputs["Emission Strength"].default_value = 3.4
    for i, (x, z, r) in enumerate(
        [
            (-1210, 438, 12),
            (-1118, 373, 6),
            (-1091, 398, 19),
            (-990, 447, 8),
            (-907, 541, 13),
            (-793, 488, 7),
            (-669, 550, 18),
            (-537, 632, 6),
            (-450, 584, 11),
            (-336, 558, 16),
            (-282, 512, 5),
            (-154, 501, 9),
            (-90, 399, 5),
            (75, 417, 16),
            (144, 359, 7),
            (230, 495, 8),
            (365, 461, 13),
            (474, 426, 6),
            (541, 514, 10),
            (616, 436, 6),
        ]
    ):
        lathe(
            "Lustre %02d" % i,
            (x, 1090),
            [(0, z - r), (r, z - 1), (r, z + 1), (0, z + r)],
            "Haze",
            12,
            group=SET,
        )
        if r > 8:
            lathe(
                "Silk cord %02d" % i,
                (x, 1090),
                [(0, z), (1, z), (1, 1290), (0, 1290)],
                "Gilt",
                8,
                group=SET,
            )
    sc = bpy.context.scene
    sc.camera.data.dof.use_dof = True
    sc.camera.data.dof.aperture_fstop = 4.8
    sc.camera.data.dof.focus_distance = (sc.camera.location - V((0, -0.212, 0.292))).length


def normalized(a):
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-10)


def follicles(ob, count, rng):
    """Stratify in surface area, retaining barycentric UV attachment coordinates."""
    m = ob.data
    triangles = m.loop_triangles
    if not triangles:
        m.calc_loop_triangles()
    ids = np.array([f.vertices[:] for f in triangles])
    indices = np.array([f.loops[:] for f in triangles])
    points = np.array([v.co[:] for v in m.vertices])
    normals = np.array([v.normal[:] for v in m.vertices])
    uv = np.array([t.uv[:] for t in m.uv_layers.active.data])
    area = np.array([p.area for p in triangles])
    select = rng.choice(len(area), count, p=area / area.sum())
    bc = rng.exponential(1, (count, 3, 1))
    bc /= bc.sum(axis=1, keepdims=True)
    xyz = (points[ids[select]] * bc).sum(axis=1) * 1000
    n = normalized((normals[ids[select]] * bc).sum(axis=1))
    uv = (uv[indices[select]] * bc).sum(axis=1)
    return xyz, n, uv


def comb(ob, key, count, rng):
    xyz, n, uv = follicles(ob, count, rng)
    u, v = uv.T
    x, y, z = xyz.T
    t = np.ones(count)
    role = ob.name.removeprefix(PREFIX)
    rgb0 = tint(key, u, v)
    radius = 0.147

    def vector(a, b, c):
        return np.stack([t * a, t * b, t * c], axis=1)

    def oval(x0, y0, sx, sy):
        return np.exp(-(((abs(x) - x0) / sx) ** 2) - ((z - y0) / sy) ** 2) * ramp(-146, -196, y)

    if role == "body":
        bib = ramp(-66, -168, y) * ramp(50, 123, z)
        drive = vector(x * 0.001, 1.0 - 1.44 * bib, -0.8 - 0.95 * bib)
        span = 23 + 14 * bib + 10 * ramp(60, 180, y)
        lift = 0.41 + 0.25 * bib
        span *= 1 - 0.98 * ramp(177, 205, z) * ramp(-20, -96, y)
        span *= 1 - 0.86 * ramp(-162, -189, y) * ramp(150, 175, z) * ramp(42, 23, np.abs(x))
    elif role == "head":
        front = ramp(-151, -197, y)
        face = ramp(84, 48, abs(x)) * front
        cheek = oval(95, 278, 40, 30)
        span = (17 + 19 * cheek + 6 * ramp(300, 260, z)) * (1 - 0.78 * face)
        span *= ramp(225, 255, z)
        under = ramp(205, 188, z) * ramp(168, 192, z)
        span += under * 10
        drive_root = under
        span *= 1 - 0.93 * oval(37, 306, 25, 18)
        lift = 0.44 + 0.27 * cheek + 0.15 * face
        drive = vector(np.tanh(x * 0.065) * (1.28 + cheek), 0.55, 1.4 * np.tanh((z - 308) * 0.063))
        drive = mix(drive, vector(0.20 * np.sign(x), -0.40, -1.38), drive_root[:, None])
        radius = 0.089
    elif role == "tail":
        spine = np.array([p[:3] for p in BRUSH])
        direction = np.gradient(spine, axis=0)
        drive = normalized(
            np.stack([np.interp(v, np.linspace(0, 1, len(spine)), c) for c in direction.T], axis=1)
        )
        span = 32 + 8 * v
        lift = 0.67 - 0.25 * v
    elif role.startswith("ear_"):
        drive = vector(x * 0.009, 0.08, 1.75)
        span = 6 + 7 * ramp(0.56, 0.80, v)
        lift = 0.42 + 0.30 * ramp(0.56, 0.80, v)
        rgb0 = mix(rgb0, np.array(rgb("c2927b")), ramp(0.46, 0.80, v)[:, None])
        radius = 0.089
    elif role.startswith("muzzle"):
        drive = vector(np.sign(x) * 0.7, 0.17, -0.85)
        span = 6.1 * t
        lift = 0.43 * t
        radius = 0.103
    else:
        drive = vector(-0.22 * np.sign(x), -0.31, -1.38)
        span = 7 + 16 * ramp(17, 91, z)
        lift = 0.41 * t
        radius = 0.133
    brush = normalized(drive - n * (drive * n).sum(axis=1)[:, None])
    # Correlated wave fields break up the silhouette into loose locks.
    cross = np.cross(n, brush)
    wave = 0.20 * np.sin(x * 0.24 + y * 0.17 + z * 0.11) + 0.13 * np.sin(x * 0.073 - y * 0.151 + z * 0.27)
    wave += rng.normal(0, 0.118, count)
    span = (
        span
        * np.clip(rng.normal(1, 0.236, count), 0.46, 1.86)
        * (0.91 + 0.145 * np.sin(x * 0.20 + y * 0.09 - z * 0.13))
    )
    span *= ramp(1, 9, z)
    lift *= np.clip(rng.normal(1, 0.248, count), 0.3, 1.72)
    radius = radius * rng.uniform(0.58, 1.3, count)
    # Coverage near the shoulder and the whisker pads is intentionally shorter.
    hairs = []
    for a in [0, 0.32, 0.69, 1.0]:
        rise = (lift * (a * 1.42 - a * a * 0.55)) * span
        p = (
            xyz
            + brush * (span * a)[:, None]
            + n * (rise - 0.12)[:, None]
            + cross * (span * wave * (a * a + 0.04 * sin(a * 8)))[:, None]
        )
        p[:, 2] = np.minimum(p[:, 2] - 0.048 * span * a * a, z + a * (p[:, 2] - z) + span * 0.30)
        p[:, 2] = np.maximum(p[:, 2], 0.22)
        hairs.append(p)
    valid = (span > 0.85) & (z > 0.4)
    data = np.stack(hairs, axis=1)[valid] * M
    shade = np.clip(rgb0[valid] * rng.normal(1, 0.103, (valid.sum(), 1)), 0, 1)
    rgba = np.ones((len(data), 4), dtype=np.float32)
    rgba[:, :3] = np.where(shade > 0.04045, ((shade + 0.055) / 1.055) ** 2.4, shade / 12.92)
    widths = (radius[valid, None] * np.array([0.8, 1, 0.58, 0.019]) * M).astype("f")
    return data.astype("f"), uv[valid].astype("f"), widths, rgba


def groom():
    """Native Cycles strands. Attachment is evaluated from the skinned surface."""
    rng = np.random.default_rng(242902)
    graph = bpy.data.node_groups.new("Silk • follow coat UV", type="GeometryNodeTree")
    for io in ("INPUT", "OUTPUT"):
        graph.interface.new_socket(name="Geometry", in_out=io, socket_type="NodeSocketGeometry")
    source = graph.nodes.new("NodeGroupInput")
    warp = graph.nodes.new("GeometryNodeDeformCurvesOnSurface")
    end = graph.nodes.new("NodeGroupOutput")
    source.location = (-300, 0)
    end.location = (300, 0)
    graph.links.new(source.outputs[0], warp.inputs[0])
    graph.links.new(warp.outputs[0], end.inputs[0])
    mat = bpy.data.materials.new("Double coat • guard hairs")
    mat.use_nodes = True
    tree = mat.node_tree
    color = tree.nodes.new("ShaderNodeAttribute")
    color.attribute_name = "Melanin"
    color.location = (-470, 130)
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.71
    bsdf.inputs["Specular IOR Level"].default_value = 0.19
    bsdf.inputs["Sheen Weight"].default_value = 0.09
    tree.links.new(color.outputs["Color"], bsdf.inputs["Base Color"])
    plans = {"body": ("Saddle", 37000), "tail": ("Brush", 21500), "head": ("Mask", 26300)}
    for side in ("l", "r"):
        plans["ear_" + side] = ("Lynx", 3700)
        plans["muzzle_" + side] = ("Cheek", 1800)
        for end in ("b", "f"):
            plans["paw_" + end + side] = ("Boot", 5100)
    for name, (key, count) in plans.items():
        surface = bpy.data.objects[PREFIX + name]
        surface.add_rest_position_attribute = True
        co, uv, radius, rgba = comb(surface, key, count, rng)
        hair = bpy.data.hair_curves.new("Silk • " + name)
        hair.surface = surface
        hair.surface_uv_map = surface.data.uv_layers.active.name
        hair.add_curves([4] * len(co))
        hair.attributes["position"].data.foreach_set("vector", co.ravel())
        hair.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", radius.ravel())
        hair.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE").data.foreach_set(
            "vector", uv.ravel()
        )
        hair.attributes.new("Melanin", "FLOAT_COLOR", "CURVE").data.foreach_set("color", rgba.ravel())
        hair.materials.append(mat)
        layer = item(PREFIX + "silk_" + name, hair, "04 • Hand combed silk")
        layer.parent = surface
        layer.modifiers.new("Surface follow", "NODES").node_group = graph
    bpy.context.view_layer.update()


def compose(azimuth, elevation, target, field):
    cam = bpy.context.scene.camera
    a, b = radians(azimuth), radians(elevation)
    cam.data.lens = 74
    cam.data.clip_start = 0.01
    cam.location = V(target) + V((sin(a) * cos(b), -cos(a) * cos(b), sin(b))) * (field * cam.data.lens / 36)
    cam.rotation_euler = (V(target) - cam.location).to_track_quat("-Z", "Y").to_euler()


def blend_chain(keys, cutoffs, x):
    for k, (middle, radius) in enumerate(cutoffs):
        t = (x - middle + radius) / (2 * radius)
        if t <= 0:
            return [(keys[k], 1)]
        if t < 1:
            t = t * t * (3 - 2 * t)
            return [(keys[k], 1 - t), (keys[k + 1], t)]
    return [(keys[-1], 1)]


def upper_lid(sign, side):
    head = bpy.data.objects[PREFIX + "head"]
    eye = bpy.data.objects[PREFIX + "eye_" + side]

    def rim(a, b):
        t = sin(a)
        x = 36 * sign + 20.97 * t
        z = 306 + 2.62 * sign * t + 12.91 * cos(a) * (1 - 0.28 * t * t)
        ok, front, *_ = head.ray_cast((x * M, -0.45, z * M), (0, 1, 0))
        assert ok
        hit, edge, *_ = eye.ray_cast((x * M, -0.45, z * M), (0, 1, 0))
        skin = front.y * 1000
        depth = min(skin - 0.75, edge.y * 1000 - 0.64) if hit else skin - 0.47
        r = cos(a) ** 0.56
        back = skin + 2.7
        return (x, mix(back, depth, 0.5 + 0.5 * cos(b)) if r > 0.0001 else back, z + 1.69 * r * sin(b))

    angles_x = [pi * (k / 12 - 0.5) for k in range(1, 12)]
    lash = sculpt(
        "lid_" + side,
        FACE,
        [[rim(a, b) for b in angles(5)] for a in angles_x],
        rim(-pi / 2, 0),
        rim(pi / 2, 0),
        "Lid",
    )
    lash["eye_side"] = sign


def sleepy_keys():
    face = bpy.data.objects[PREFIX + "head"]
    for obj in bpy.context.scene.objects:
        if "eye_side" not in obj:
            continue
        side = obj["eye_side"]
        obj.shape_key_add(name="Basis")
        lid = obj.shape_key_add(name="Slow Blink")
        for i, vert in enumerate(lid.data):
            x, y, z = vert.co * 1000
            local = (x - 36 * side) / 20.97
            middle = 305 + 2 * local * side + 2.4 * local**2
            height = (middle + (z - 306) * 0.136) * M
            depth = (y + 211.7 - 0.31 * (x - 36 * side) * side) * 0.214 + 4.49
            if obj.name.startswith(PREFIX + "lid_"):
                k = i % 5
                a = angles(5)[k]
                r = max(0.0, 1 - local * local) ** 0.31
                height = (middle + 1.9 * r * sin(a)) * M
                depth = -2.9 * cos(a) if i < 55 else 2.5
            elif not obj.name.startswith(PREFIX + "eye_"):
                depth += 1.4
            ok, location, *_ = face.ray_cast((x * M, -0.45, height), (0, 1, 0))
            assert ok
            vert.co = (x * M, location.y + depth * M, height)


TAIL_BONES = ("tail", "tail.02", "tail.03", "tail.04", "tail.05")


def weights(ob, vert):
    key = ob["joint"]
    x, y, z = vert.co * 1000
    if key == "spine":
        return blend_chain(["chest", "spine", "hips"], [(-12, 76), (110, 46)], y)
    if key == "skull":
        return blend_chain(["neck", "head"], [(252, 14)], z)
    if key == "plume":
        row = (
            vert.index // 14 + 1
            if vert.index < 14 * (len(BRUSH) - 2)
            else (0 if vert.index == len(ob.data.vertices) - 2 else len(BRUSH) - 1)
        )
        return blend_chain(TAIL_BONES, [(4, 1.65), (8, 2), (12, 1.9), (16, 1.75)], row)
    if key.startswith("wrist."):
        side = key[-1]
        return blend_chain(["mitt." + side, "reach." + side, "shoulder." + side], [(43, 13), (91, 28)], z)
    if key.startswith("hock."):
        side = key[-1]
        return blend_chain(["foot." + side, "hock." + side, "haunch." + side], [(39, 15), (92, 31)], z)
    return [(key, 1)]


def rigging():
    root = bpy.data.objects[ROOT]
    rig = item(PREFIX + "rig", bpy.data.armatures.new("Loaf • skeleton"), "01 • Earl Grey")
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

    bone("hips", None, (0, 199, 130), (0, 102, 137))
    bone("spine", "hips", (0, 102, 137), (0, -14, 145))
    bone("chest", "spine", (0, -14, 145), (0, -109, 164))
    bone("neck", "chest", (0, -109, 164), (0, -132, 258))
    bone("head", "neck", (0, -132, 258), (0, -229, 258))
    bone("bell", "neck", (0, -212, 209), (0, -217, 167))
    link = "hips"
    for name, i, j in zip(TAIL_BONES, [1, 4, 8, 12, 16], [4, 8, 12, 16, 21]):
        link = bone(name, link, BRUSH[i][:3], BRUSH[j][:3])
    for s, side in ((1, "l"), (-1, "r")):
        bone("ear." + side, "head", (s * 66, -139, 343), (s * 91, -112, 418))
        link = bone("shoulder." + side, "chest", (s * 71, -53, 155), (s * 91, -75, 87))
        link = bone("reach." + side, link, (s * 91, -75, 87), (s * 67, -122, 42))
        bone("mitt." + side, link, (s * 67, -122, 42), (s * 35, -147, 22))
        link = bone("haunch." + side, "hips", (s * 86, 136, 160), (s * 88, 87, 94))
        link = bone("hock." + side, link, (s * 88, 87, 94), (s * 90, 154, 48))
        bone("foot." + side, link, (s * 90, 154, 48), (s * 78, 66, 21))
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
        mod = ob.modifiers.new("Skin", "ARMATURE")
        mod.object = rig
    sleepy_keys()
    rig["Slow Blink"] = 0.0
    rig.id_properties_ui("Slow Blink").update(
        min=0.0, max=1.0, description="Close both eyelids and withdraw all four glints"
    )
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or not obj.data.shape_keys:
            continue
        lid = obj.data.shape_keys.key_blocks["Slow Blink"]
        driver = lid.driver_add("value").driver
        driver.type = "AVERAGE"
        variable = driver.variables.new()
        variable.type = "SINGLE_PROP"
        variable.targets[0].id = rig
        variable.targets[0].data_path = '["Slow Blink"]'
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

    for name in ("Loaf", "Teatime"):
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        ad.action = action
        for t in [1, 30] if name == "Loaf" else [1, 14, 19, 30]:
            peak = t in (14, 19)
            rotations = (
                {
                    "head": (-3, -7, 15),
                    "tail": (0, 0, 0),
                    "tail.02": (0, 0, 0),
                    "tail.03": (0, 0, -2),
                    "tail.04": (-5, 0, -4),
                    "tail.05": (-8, -5, -6),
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
    ad.action = bpy.data.actions["Loaf"]
    sc.frame_set(1)
    bpy.context.view_layer.update()
    return rig


def handoff():
    root = bpy.data.objects[ROOT]
    files = Path("/workspace/exports")
    bpy.ops.object.select_all(action="DESELECT")
    for ob in (root, *root.children_recursive):
        if ob.type in ("EMPTY", "MESH", "ARMATURE"):
            ob.select_set(True)
    bpy.context.view_layer.objects.active = root
    glb = files / "cat.glb"
    # glTF has one sheen colour factor. Blender 4.2 writes Tint, but
    # only uses Weight as an on/off switch. Fold the scalar into Tint in
    # this transient export process. The signed .blend stays untouched.
    for name in ("Ruff", "Saddle", "Mask", "Brush", "Boot", "Lynx", "Cheek"):
        sockets = material(name).node_tree.nodes["Principled BSDF"].inputs
        tint = sockets["Sheen Tint"].default_value
        weight = sockets["Sheen Weight"].default_value
        tint[:3] = tuple(channel * weight for channel in tint[:3])
        sockets["Sheen Weight"].default_value = 1.0
    bpy.ops.export_scene.gltf(
        filepath=str(glb),
        export_format="GLB",
        use_selection=True,
        export_texcoords=True,
        export_skins=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_morph=True,
        # Keep the eight manual GLB morphs independent of the skeletal clips.
        export_morph_animation=False,
        export_morph_normal=False,
        export_yup=True,
        export_materials="EXPORT",
    )
    spec = dict(
        title="Earl Grey • Four O’Clock",
        task="D02",
        root=ROOT,
        glb="exports/cat.glb",
        units="m",
        forward="-Y in Blender",
        meshes=sorted(o.name for o in root.children_recursive if o.type == "MESH"),
        bones=list(bpy.data.objects[PREFIX + "rig"].data.bones.keys()),
        actions=["Loaf", "Teatime"],
        expression="Slow Blink",
        blend_control='cat__root__rig["Slow Blink"]',
        glb_morphs="Set Slow Blink on both eyes, their upper lids and the four highlights together.",
        mat_included=False,
        hair="Native strand layers are in the .blend. The GLB carries the UV coat and morphs.",
        textures=TEXTURES,
        strand_count=sum(len(ob.data.curves) for ob in root.children_recursive if ob.type == "CURVES"),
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
            region.view_location = (-0.03, 0.012, 0.21)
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
                if node.type == "TEX_IMAGE" and not node.image.colorspace_settings.is_data:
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
        groom()
        studio()
    if step == 5:
        handoff()
        return
    save()
