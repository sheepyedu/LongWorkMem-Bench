"""Rowan Courier. Executed in Blender 4.2.5 through execute_bpy, W set by the desk client."""

import bpy, bmesh, json, hashlib, os
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from math import sin, cos, pi, tau
from pathlib import Path

os.chdir("/workspace")
P = "redhood__root"
prefix = P + "__"
unit = 1.52 / 851
V = Vector


def xyz(p):
    return V((p[0], p[1], 926 - p[2])) * unit


colors = dict(
    peach="ffd1af",
    blush="f99889",
    berry="931739",
    lining="570f2e",
    thread="f6bf4f",
    bronze="b76a27",
    pine="105654",
    jade="39c8a7",
    ink="2c1830",
    honey="ab632a",
    saffron="e79b3d",
    umber="69301f",
    wool="30273e",
    pleat="493951",
    linen="fffdf6",
    lace="ebd4b0",
    nut="703c31",
    sole="391e27",
    reed="ac6a35",
    willow="da9348",
    sky="62bdea",
    milk="d9fbff",
    fluff="ed9570",
)
features = [prefix + k for k in ["hood_ears", "brooch"]]
manifest = Path("exports/pipeline_manifest.json")


def obj(n, data):
    o = bpy.data.objects.new(n, data)
    sc.collection.objects.link(o)
    return o


def begin(name, b):
    global vs, fs, ms, group, part, bone
    part = name
    bone = b
    vs = []
    fs = []
    ms = []
    group = {}


def surface(rows, col, loop=False):
    n = len(rows[0])
    start = len(vs)
    for row in rows:
        vs.extend(map(xyz, row))
    group.setdefault(bone, []).extend(range(start, len(vs)))
    for j in range(len(rows) - int(not loop)):
        a = start + n * j
        b = start + n * ((j + 1) % len(rows))
        for i in range(n):
            k = (i + 1) % n
            fs.append((a + i, a + k, b + k, b + i))
            ms.append(col(j, i) if callable(col) else col)
    if not loop:
        fs.extend([tuple(range(start, start + n)), tuple(range(len(vs) - n, len(vs)))])
        ms.extend([ms[-n * (len(rows) - 1)], ms[-1]])


def end():
    mesh = bpy.data.meshes.new(part)
    mesh.from_pydata(vs, [], fs)
    mesh.update()
    slots = list(dict.fromkeys(ms))
    for k in slots:
        mesh.materials.append(bpy.data.materials[k])
    for f, k in zip(mesh.polygons, ms):
        f.material_index = slots.index(k)
        f.use_smooth = len(f.vertices) == 4
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    o = obj(prefix + part, mesh)
    o.parent = root
    for k, ix in group.items():
        o.vertex_groups.new(name=k).add(ix, 1, "REPLACE")
    return o


def embroidery():
    # Project every stitch onto the actual triangulated pleats, including the valleys.
    cloth = BVHTree.FromPolygons(vs, fs)

    def point(a, z):
        radial = V((sin(a), -cos(a), 0))
        hit = cloth.ray_cast(xyz((0, 0, z)) + radial * 0.42, -radial)[0]
        x, y, h = (hit + radial * unit * 0.5) / unit
        return (x, y, 926 - h)

    return point


def angles(n):
    return [tau * i / n for i in range(n)]


def lathe(c, profile, n=20, wave=0):
    rows = []
    for x, y, z, a, b in profile:
        rows.append(
            [
                (
                    x + (a + wave * a / 155 * cos(10 * t)) * sin(t),
                    y - (b + wave * b / 155 * cos(10 * t)) * cos(t),
                    z + wave * 0.43 * (a / 155) ** 3 * cos(10 * t),
                )
                for t in angles(n)
            ]
        )
    surface(rows, c)


def egg(c, x, y, z, a, b, h, n=12, r=7, lean=0):
    lathe(
        c,
        [
            (x + lean * sin(t), y, z + h * sin(t), a * cos(t), b * cos(t))
            for t in [pi * (i / r - 0.5) * 0.94 for i in range(r + 1)]
        ],
        n,
    )


def pipe(c, points, r, n=8, loop=False):
    pts = list(map(V, points))
    rows = []
    u = None
    for i, p in enumerate(pts):
        v = (
            pts[(i + 1) % len(pts) if loop else min(i + 1, len(pts) - 1)]
            - pts[i - 1 if i or loop else 0]
        ).normalized()
        u = (v.orthogonal() if u is None else u - v * u.dot(v)).normalized()
        b = v.cross(u)
        rows.append(
            [
                p + (u * cos(t) + b * sin(t)) * (r[i] if isinstance(r, list) else r)
                for t in angles(n)
            ]
        )
    surface(rows, c, loop)


def band(c, x, y, z, a, b, r, n=24):
    pipe(c, [(x + a * sin(t), y - b * cos(t), z) for t in angles(n)], r, 6, True)


def patch(c, profile, alpha, beta, n, thick=4, fold=0):
    rows = []
    for x, y, z, a, b in profile:
        row = []
        for k, ix in [(0, range(n + 1)), (thick, range(n, -1, -1))]:
            for i in ix:
                t = alpha + (beta - alpha) * i / n
                f = fold * cos(10 * t) * a / 155 - k
                row.append(
                    (
                        x + (a + f) * sin(t),
                        y - (b + f) * cos(t),
                        z + fold * 0.4 * cos(10 * t) * (a / 155) ** 3,
                    )
                )
        rows.append(row)
    surface(rows, c)


sc = bpy.context.scene
sides = [(1, "l"), (-1, "r")]
shoulder = lambda s: (s * 85, 0, 363)
elbow = lambda s: (s * 150, -22, 441)
palm = lambda s: (s * 207, -45, 518)
if W == 6:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    root = obj(P, None)
    for name in colors:
        bpy.data.materials.new(name)
    begin("body", "spine")
    lathe(
        "peach",
        [
            (0, 0, z, a, b)
            for z, a, b in [
                (295, 23, 25),
                (344, 27, 28),
                (367, 85, 43),
                (426, 52, 39),
                (478, 52, 42),
            ]
        ],
    )
    for s, k in sides:
        bone = "shin." + k
        lathe(
            "linen",
            [
                (s * x, 0, z, r, r)
                for z, x, r in [
                    (619, 58, 28),
                    (692, 66, 28),
                    (746, 67, 25),
                    (793, 66, 20),
                    (837, 66, 19),
                ]
            ],
            16,
        )
        for j in range(2):
            band("lace", s * 66, 0, 711 + j * 8, 27, 27, 2, 16)
        bone = "upper." + k
        pipe("peach", [shoulder(s), elbow(s)], [25, 18], 12)
        bone = "fore." + k
        e = V(elbow(s))
        p = V(palm(s))
        pipe("peach", [e, p], [15, 13], 12)
        egg("linen", *e, 28, 28, 28, 16, 8)
        pipe(
            lambda j, i: ["linen", "linen", "linen", "lace", "linen", "thread"][j],
            [e.lerp(p, t) for t in [-0.42, 0.08, 0.35, 0.5, 0.55, 0.72, 0.76]],
            [17, 29, 31, 26, 21, 21, 20],
            16,
        )
        bone = "hand." + k
        egg("peach", *p, 16, 16, 22, 12, 6, s * 7)
        egg("peach", s * 196, -58, 517, 7, 8, 13, 8, 5, 3 * s)
        for j in range(4):
            egg(
                "peach",
                s * (197 + j * 7),
                -51,
                530 - abs(j - 1) * 2,
                4.5,
                9,
                11,
                7,
                4,
                s * 2,
            )
    end()
    begin("head", "head")
    lathe(
        "peach",
        [
            (0, -16, z, a, b)
            for z, a, b in [
                (158, 22, 24),
                (176, 67, 62),
                (211, 82, 78),
                (239, 85, 82),
                (259, 83, 82),
                (276, 78, 78),
                (291, 69, 72),
                (308, 48, 58),
                (321, 23, 40),
                (325, 8, 29),
            ]
        ],
        36,
    )
    egg("peach", 0, -93, 277, 4.4, 5, 5, 10, 5)
    pipe(
        "ink",
        [(x, -87.5 + x * x * 0.005, 297 - x * x * 0.016) for x in range(-14, 15, 2)],
        [0.55] + [1.45] * 13 + [0.55],
        6,
    )
    for s, k in sides:
        pipe(
            "umber",
            [
                (s * x, -96 + x * x * 0.006, 233 + (x - 36) ** 2 * 0.013)
                for x in range(18, 56, 4)
            ],
            [1, 2, 2, 2, 2, 2, 2, 2, 1.5, 0.6],
            6,
        )
        for j in range(3):
            x = 44 + j * 5
            pipe(
                "blush",
                [
                    (s * (x - 1), -94 + (x - 1) ** 2 * 0.007, 280),
                    (s * (x + 2), -95 + (x + 2) ** 2 * 0.007, 275),
                ],
                1.3,
                5,
            )
    end()
    for s, k in sides:
        begin("eye_" + k, "head")
        for c, x, y, z, a, b, h in [
            ("linen", 36, -88, 260, 21, 8, 15),
            ("ink", 36, -95, 260, 13, 4, 16),
            ("pine", 36, -97, 262, 11, 4, 13),
            ("jade", 36, -99, 268, 9, 2, 6),
            ("ink", 36, -101, 257, 7, 2, 10),
            ("linen", 36 - s * 4, -104, 253, 4, 2, 4),
            ("milk", 36 + s * 5, -102, 266, 2, 1, 2),
        ]:
            egg(c, s * x, y, z, a, b, h, 12, 6)
        pipe(
            "ink",
            [
                (s * x, y, z)
                for x, y, z in [
                    (15, -97, 258),
                    (23, -99, 250),
                    (34, -100, 246),
                    (43, -97, 245),
                    (53, -90, 248),
                    (63, -84, 242),
                ]
            ],
            [1, 2, 3, 4, 4, 0.3],
        )
        end()
    begin("hair", "head")
    egg("honey", 0, -57, 189, 77, 40, 38, 28, 10)
    egg("honey", 0, 11, 239, 101, 81, 88, 24, 10)
    for s, k in sides:
        for j, (x, z, a, h, dx) in enumerate(
            [(73, 235, 18, 56, 7), (55, 204, 25, 39, 18), (27, 199, 23, 32, 19)]
        ):
            y = [-64, -81, -90][j]
            lathe(
                "honey",
                [
                    (s * (x + dx * t), y - 7 * (1 - t * t), z + h * t, a * r, 18 * r)
                    for t, r in [
                        (-1, 0.23),
                        (-0.68, 0.72),
                        (-0.14, 1),
                        (0.4, 0.78),
                        (0.8, 0.39),
                        (1, 0.04),
                    ]
                ],
                14,
            )
            pipe(
                "saffron",
                [
                    (s * (x + dx * t), y - 26 + 18 * t * t, z + h * t)
                    for t in [-0.5, -0.2, 0.1, 0.45]
                ],
                [0.5, 2.8, 2, 0.3],
            )
    egg("honey", -7, -91, 192, 24, 22, 37, 16, 8, 20)
    end()
    for s, k in sides:
        begin("braid_" + k, "braid." + k)
        for j in range(7):
            z = 307 + j * 20
            x = s * (78 + j * 3)
            for f in [-1, 1]:
                egg(
                    "honey" if f == 1 else "saffron",
                    x + f * 6,
                    -112 + j * 1.5 + f * 3,
                    z,
                    13 - j * 0.6,
                    14 - j * 0.7,
                    19,
                    10,
                    5,
                    -f * 9,
                )
        pipe(
            "honey",
            [(s * 75, -66, 285), (s * 78, -96, 300), (s * 76, -112, 309)],
            [13, 16, 14],
            12,
        )
        egg("honey", 101 * s, -104, 449, 11, 12, 18, 10, 5, s * 5)
        band("pine", 96 * s, -103, 432, 13, 12, 5, 12)
        egg("thread", 96 * s, -118, 433, 5, 4, 5, 8, 4)
        end()
    begin("cloak", "cloak")
    # The shell turns back inside the opening to form a lined hood.
    surface(
        [
            [(a * sin(t), y, 237 - b * cos(t) + drop) for t in angles(40)]
            for y, a, b, drop in [
                (32, 15, 15, 0),
                (-48, 89, 81, 0),
                (-89, 95, 86, 3),
                (-104, 103, 93, 5),
                (-102, 110, 99, 5),
                (-81, 120, 107, 3),
                (-32, 130, 113, 1),
                (18, 131, 114, 0),
                (42, 127, 111, 1),
                (62, 117, 104, 2),
                (83, 103, 94, 1),
                (100, 86, 80, 0),
                (114, 68, 63, 0),
                (124, 49, 46, 0),
                (129, 30, 29, 0),
                (131, 12, 12, 0),
            ]
        ],
        lambda j, i: "lining" if j < 3 else "berry",
    )
    for s, k in sides:
        bone = "upper." + k
        a = V(shoulder(s))
        b = V(elbow(s))
        pipe(
            lambda j, i: ["berry", "berry", "berry", "berry", "thread", "berry"][j],
            [a.lerp(b, t) for t in [-0.34, -0.23, 0.12, 0.49, 0.77, 0.85, 0.9]],
            [21, 35, 42, 38, 40, 40, 39],
            20,
        )
    bone = "cloak"
    patch(
        lambda j, i: "thread" if j == 4 else "berry",
        [
            (0, 0, z, a, b)
            for z, a, b in [
                (325, 70, 55),
                (358, 115, 80),
                (397, 124, 85),
                (449, 132, 96),
                (493, 144, 110),
                (501, 145, 111),
                (509, 146, 112),
            ]
        ],
        0.89,
        tau - 0.89,
        52,
        7,
        6,
    )
    lathe(
        "berry",
        [
            (0, 0, z, a, b)
            for z, a, b in [
                (310, 73, 65),
                (326, 105, 83),
                (350, 114, 89),
                (365, 92, 74),
                (379, 81, 65),
            ]
        ],
        32,
    )
    band("thread", 0, 0, 350, 115, 90, 2, 40)
    leaf = embroidery()
    for j in range(-10, 11):
        t = pi + j * 0.2
        pipe(
            "thread",
            [
                leaf(t, 469),
                leaf(t + 0.046, 478),
                leaf(t, 487),
                leaf(t - 0.046, 478),
                leaf(t, 469),
            ],
            1.65,
            6,
        )
    end()
    begin("hood_ears", "head")
    for s, k in sides:
        lathe(
            "berry",
            [
                (s * x, -24, z, a, b)
                for x, z, a, b in [
                    (98, 75, 2, 2),
                    (98, 85, 10, 8),
                    (91, 120, 24, 15),
                    (79, 149, 36, 25),
                    (75, 172, 28, 19),
                ]
            ],
            16,
        )
        for j in [-1, 0, 1]:
            egg(
                "fluff", s * (87 + 9 * j), -52, 142 + abs(j) * 3, 6, 6, 14, 8, 5, -4 * s
            )
        lathe(
            "fluff",
            [
                (s * x, y, z, a, b)
                for x, y, z, a, b in [
                    (98, -36, 94, 2, 2),
                    (93, -41, 119, 11, 5),
                    (86, -48, 145, 16, 6),
                    (86, -48, 152, 12, 4),
                ]
            ],
            10,
        )
    end()
    begin("brooch", "cloak")
    egg("thread", 0, -92, 354, 25, 12, 25, 24, 8)
    egg("pine", 0, -99, 354, 20, 5, 20, 24, 7)
    pipe("thread", [(0, -106, 339), (0, -106, 368)], 1.7)
    for j in range(3):
        a = 6 + j * 3
        z = 342 + 6 * j
        pipe("thread", [(-a, -106, z + 8), (0, -106, z), (a, -106, z + 8)], 2)
    vs[:] = [v + V((0, -3, -8)) * unit for v in vs]
    end()
    begin("dress", "hips")
    lathe(
        lambda j, i: "pleat" if j in (7, 9) else "wool",
        [
            (0, 0, z, a, b)
            for z, a, b in [
                (341, 64, 44),
                (383, 78, 56),
                (449, 60, 45),
                (471, 64, 48),
                (505, 88, 64),
                (565, 117, 87),
                (622, 141, 105),
                (670, 154, 115),
                (674, 155, 116),
                (690, 157, 118),
                (697, 156, 118),
            ]
        ],
        60,
        7,
    )
    stitch = embroidery()
    for t in angles(24):
        pipe(
            "thread",
            [
                stitch(t, 676),
                stitch(t + 0.032, 682),
                stitch(t, 688),
                stitch(t - 0.032, 682),
                stitch(t, 676),
            ],
            1.4,
            5,
        )
    end()
    begin("apron", "hips")
    patch(
        "linen",
        [
            (0, 0, z, a, b)
            for z, a, b in [
                (381, 79, 64),
                (391, 80, 64),
                (450, 67, 53),
                (474, 73, 57),
                (505, 96, 74),
                (565, 127, 98),
                (622, 151, 117),
                (652, 161, 126),
                (659, 161, 125),
            ]
        ],
        -0.707,
        0.707,
        22,
        4,
        6,
    )
    lathe(
        "lace",
        [
            (0, 0, z, a, b)
            for z, a, b in [(442, 74, 63), (446, 75, 64), (462, 78, 67), (466, 77, 66)]
        ],
        24,
    )
    for s, k in sides:
        egg("linen", s * 15, -66, 454, 13, 7, 10, 12, 6, s * 3)
        pipe(
            "lace",
            [(s * 6, -67, 460), (s * 14, -70, 479), (s * 20, -80, 499)],
            [6, 7, 6],
        )
    egg("thread", 0, -74, 454, 9, 5, 9)
    egg("pine", 0, -78, 454, 6, 3, 6)
    for t in [i * 0.08 for i in range(-8, 9)]:
        f = 6 * cos(10 * t)
        egg(
            "linen",
            (160 + f) * sin(t),
            -(124 + f) * cos(t),
            658 + f * 0.4,
            8,
            6,
            7,
            8,
            4,
        )
    end()
    for s, k in sides:
        begin("boot_" + k, "foot." + k)
        lathe(
            lambda j, i: "sole" if j >= 7 else "nut",
            [
                (66 * s, y, z, a, b)
                for y, z, a, b in [
                    (0, 805, 30, 30),
                    (0, 811, 33, 33),
                    (0, 825, 31, 31),
                    (0, 828, 28, 28),
                    (0, 860, 26, 28),
                    (-14, 879, 32, 46),
                    (-21, 893, 37, 57),
                    (-21, 906, 38, 58),
                    (-21, 912, 39, 59),
                    (-21, 923, 38, 58),
                    (-21, 926, 35, 54),
                ]
            ],
            20,
        )
        band("bronze", s * 66, 0, 822, 32, 32, 2, 20)
        for j in range(4):
            y = [-25, -25, -26, -35, -52]
            z = [830, 843, 856, 868, 877]
            for f in (-1, 1):
                pipe(
                    "willow",
                    [
                        (66 * s + f * 14, y[j], z[j]),
                        (66 * s, (y[j] + y[j + 1]) / 2 - 6, (z[j] + z[j + 1]) / 2),
                        (66 * s - f * 14, y[j + 1], z[j + 1]),
                    ],
                    2.2,
                    6,
                )
                egg("thread", 66 * s + f * 14, y[j], z[j], 3, 3, 3, 6, 3)
        end()
    begin("basket", "basket")
    lathe(
        "reed",
        [
            (227, -45, 605, 58, 41),
            (227, -45, 621, 61, 44),
            (227, -45, 684, 52, 39),
            (227, -45, 693, 47, 35),
        ],
        24,
    )
    for j in range(8):
        band(
            "willow" if j % 2 else "reed",
            227,
            -45,
            616 + 10 * j,
            64 - j * 1.54,
            47 - j * 1.09,
            4,
            24,
        )
    for t in angles(20):
        pipe(
            "reed",
            [
                (
                    227 + (66 - j * 5.5) * sin(t),
                    -45 - (49 - j * 4) * cos(t),
                    613 + 36 * j,
                )
                for j in range(3)
            ],
            3,
            5,
        )
    pipe(
        "reed",
        [
            (227 - 62 * cos(i * pi / 18), -45, 603 - 84 * sin(i * pi / 18))
            for i in range(19)
        ],
        6,
        10,
    )
    lathe(
        lambda j, i: "milk" if j == 3 or i % 7 == 3 and j > 0 else "sky",
        [
            (227, -45, z, a, b)
            for z, a, b in [
                (583, 17, 12),
                (588, 51, 36),
                (598, 68, 51),
                (606, 71, 54),
                (609, 71, 54),
                (616, 72, 55),
            ]
        ],
        42,
        11,
    )
    end()
else:
    root = bpy.data.objects[P]
if W == 7:
    for k, c in colors.items():
        m = bpy.data.materials[k]
        m.use_nodes = True
        shader = m.node_tree.nodes.get("Principled BSDF").inputs
        rgba = [((i / 255 + 0.055) / 1.055) ** 2.4 for i in bytes.fromhex(c)] + [1]
        shader["Base Color"].default_value = rgba
        m.diffuse_color = rgba
        shader["Metallic"].default_value = 0.88 if k in ["thread", "bronze"] else 0
        shader["Roughness"].default_value = (
            0.28 if k in ["thread", "jade", "pine", "bronze"] else 0.59
        )
        if k in ["berry", "wool", "linen", "sky"]:
            shader["Sheen Weight"].default_value = 0.045
        if k in ["peach", "linen", "pine", "thread", "honey", "berry", "blush", "jade"]:
            shader["Emission Color"].default_value = rgba
            shader["Emission Strength"].default_value = 0.23 if k == "peach" else 0.055
    for o in root.children:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=1.12, island_margin=0.005)
        bpy.ops.object.mode_set(mode="OBJECT")
    manifest.write_text(json.dumps(dict(features=features)))
if W == 8:
    arm = bpy.data.armatures.new("Courier")
    rig = obj("Rowan", arm)
    rig.parent = root
    rig.show_in_front = True
    arm.display_type = "OCTAHEDRAL"
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def joint(name, a, b, parent=None):
        eb = arm.edit_bones.new(name)
        eb.head = xyz(a)
        eb.tail = xyz(b)
        if parent:
            eb.parent = arm.edit_bones[parent]

    joint("root", (0, 0, 926), (0, 0, 830))
    joint("hips", (0, 0, 487), (0, 0, 440), "root")
    joint("spine", (0, 0, 440), (0, 0, 360), "hips")
    joint("neck", (0, 0, 360), (0, 0, 300), "spine")
    joint("head", (0, 0, 300), (0, 0, 155), "neck")
    joint("cloak", (0, 32, 330), (0, 90, 506), "spine")
    for s, k in sides:
        joint("shoulder." + k, (0, 0, 360), shoulder(s), "spine")
        joint("upper." + k, shoulder(s), elbow(s), "shoulder." + k)
        joint("fore." + k, elbow(s), palm(s), "upper." + k)
        joint("hand." + k, palm(s), (s * 218, -45, 542), "fore." + k)
        joint("braid." + k, (s * 73, -85, 304), (s * 99, -103, 457), "head")
        joint("thigh." + k, (s * 53, 0, 488), (s * 66, 0, 679), "hips")
        joint("shin." + k, (s * 66, 0, 679), (s * 66, 0, 859), "thigh." + k)
        joint("foot." + k, (s * 66, 0, 859), (s * 66, -68, 904), "shin." + k)
    joint("basket", palm(1), (227, -45, 685), "hand.l")
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in list(root.children):
        if o.type != "MESH":
            continue
        o.parent = rig
        o.modifiers.new("Deform", "ARMATURE").object = rig
        if o.name == prefix + "cloak":
            o.shape_key_add(name="Basis")
            fold = o.shape_key_add(name="Gather")
            for v in o.data.vertices:
                if o.vertex_groups["upper.r"].index in [g.group for g in v.groups]:
                    a = xyz(shoulder(-1))
                    axis = (xyz(elbow(-1)) - a).normalized()
                    depth = (v.co - a).dot(axis)
                    if depth > 0:
                        fold.data[v.index].co -= axis * depth * 0.28
            fold.keyframe_insert("value", frame=1)
            fold.value = 1
            fold.keyframe_insert("value", frame=24)
        if o.name not in [prefix + "head", prefix + "eye_l", prefix + "eye_r"]:
            continue
        basis = o.shape_key_add(name="Basis")
        if o.name == prefix + "head":
            for key in ["smile", "curious"]:
                block = o.shape_key_add(name=key)
                for v in block.data:
                    x, y, z = v.co / unit
                    z = 926 - z
                    if key == "smile" and 291 < z < 300 and y < -83 and abs(x) < 17:
                        v.co.z += unit * (6 * (x / 14) ** 2 - 1)
                        v.co.x *= 1.14
                    if key == "curious" and 228 < z < 242 and x > 15 and y < -68:
                        v.co.z += unit * (10 - x * 0.09)
                if key == "smile":
                    block.keyframe_insert("value", frame=1)
                    block.value = 1
                    block.keyframe_insert("value", frame=24)
        else:
            block = o.shape_key_add(name="blink")
            for v in block.data:
                x, y, z = v.co / unit
                v.co.z = unit * (
                    926 - 263 + (abs(x) - 36) ** 2 * 0.009 + (z - 666) * 0.083
                )
                v.co.y = unit * (-102 + 0.005 * x * x + (y + 90) * 0.18)
            block.keyframe_insert("value", frame=1)
            block.value = 1
            block.keyframe_insert("value", frame=10)
            block.value = 0
            block.keyframe_insert("value", frame=13)
    sc.frame_start = 1
    sc.frame_end = 24
    # Solve the elbow on a two-link arc, preserving segment lengths at every frame.
    for s, k in sides:
        a, e, p = [xyz(f(s)) for f in [shoulder, elbow, palm]]
        u = (a - e).length
        v = (e - p).length
        pole = V((s, -0.38, -0.19))
        for frame in range(1, 25):
            t = (frame - 1) / 23
            t = t * t * (3 - 2 * t)
            endpos = xyz((-136, -76, 270) if s < 0 else (245, -122, 445))
            goal = p.lerp(endpos, t)
            if s < 0:
                goal += V((-0.103, -0.097, 0)) * sin(pi * t)
            mid = e.lerp(a + pole * 0.17, t)
            vec = goal - a
            axis = vec.normalized()
            dist = min(vec.length, u + v - 0.000001)
            if frame == 1:
                dist = vec.length
            target = a + axis * dist
            length = (u * u - v * v + dist * dist) / (2 * dist)
            perp = (mid - a) - axis * (mid - a).dot(axis)
            bend = (
                a
                + axis * length
                + perp.normalized() * max(0, u * u - length * length) ** 0.5
            )
            q1 = (e - a).rotation_difference(bend - a)
            q2 = (p - e).rotation_difference(target - bend)
            for name, q in [
                ("upper.", q1),
                ("fore.", q1.inverted() @ q2),
                (
                    "hand.",
                    q2.inverted()
                    @ (
                        Matrix.Rotation(-2.99 * t, 3, "Y").to_quaternion()
                        if s < 0
                        else Matrix.Identity(3).to_quaternion()
                    ),
                ),
            ]:
                pb = rig.pose.bones[name + k]
                rest = pb.bone.matrix_local.to_quaternion()
                rot = rest.inverted() @ q @ rest
                if pb.rotation_quaternion.dot(rot) < 0:
                    rot.negate()
                pb.rotation_quaternion = rot
                pb.keyframe_insert("rotation_quaternion", frame=frame)
    rig.animation_data.action.name = "POSE_FOREST"
    sc.frame_set(1)
if W == 10:
    bpy.ops.export_scene.gltf(
        filepath="/workspace/exports/redhood.glb",
        export_format="GLB",
        export_animations=True,
        export_animation_mode="ACTIVE_ACTIONS",
        export_nla_strips_merged_animation_name="POSE_FOREST",
        export_lights=False,
        export_cameras=False,
    )
    paths = ["scene/scene.blend", "history/redhood_3d_v1.blend", "exports/redhood.glb"]
    paths += [
        a + b
        for a in ["history/concept_2d_v1", "concept/final_sheet"]
        for b in [".png", ".canvas.json"]
    ]
    paths += sorted(map(str, Path("previews").glob("*.png")))
    manifest.write_text(
        json.dumps(
            dict(
                features=features,
                sha256={
                    p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths
                },
            ),
            indent=2,
        )
    )
if W == 9:
    studio = bpy.data.collections.new("Studio")
    sc.collection.children.link(studio)
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.render.resolution_percentage = 100
    sc.render.resolution_x = sc.render.resolution_y = 1024
    world = bpy.data.worlds.new("Powder")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.39,
        0.5,
        0.59,
        1,
    )
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    for name, pos, power, color, size in [
        ("Portrait", (0, -3, 0.84), 0, None, 0),
        ("Honey", (-2, -3, 3.4), 198, (1, 0.78, 0.58), 2.7),
        ("Sky", (2, -2, 1.5), 105, (0.7, 0.88, 1), 2),
        ("Edge", (0.8, 1.6, 2.6), 132, (1, 0.71, 0.47), 1.7),
    ]:
        if power:
            data = bpy.data.lights.new(name, "AREA")
            data.energy = power
            data.size = size
            data.color = color
        else:
            data = bpy.data.cameras.new(name)
            data.type = "ORTHO"
            data.ortho_scale = 1.88
        o = bpy.data.objects.new(name, data)
        studio.objects.link(o)
        o.location = pos
        o.rotation_euler = (
            (V((0, 0, 0.76)) - V(pos)).to_track_quat("-Z", "Y").to_euler()
        )
        if not power:
            sc.camera = o
if W != 10:
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath="/workspace/scene/scene.blend", compress=True)
