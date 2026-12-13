"""Matsuri • hand drafted lofts in the coordinate system of the costume drawing.
Run through reproduce.py with Blender 4.2.5. No external textures or add-ons.
"""

import json
from pathlib import Path
from shutil import copyfile
from math import sin, cos, radians, pi
import bpy as b
import bmesh
from mathutils import Vector, Matrix

step = int(globals()["step"])
prefix = "char__root__"
roles = "body head hair eye_l eye_r outfit_top outfit_bottom shoes accessory ears tail obi inner".split()
unit = 1.56 / 752


def xyz(x, y, h):
    return Vector((unit * x, unit * y, unit * (792 - h)))


def rgb(code):
    return (
        *[max(0, ((x / 255 + 0.055) / 1.055) ** 2.4) for x in bytes.fromhex(code)],
        1,
    )


ink = "201A32"
indigo = "293985"
navy = "232033"
silk = "FFF6F3"
lilac = "C2AEDB"
rouge = "BD243D"
brass = "EAB559"
skin = "FFE3DE"
hair = "282339"
stripe = [lilac, "99CB59", "DE80BC", "F0DC68", "922337"]
parts = {k: ([], [], [], [], []) for k in roles + ["extra"]}
objects = b.data.objects
scene = b.context.scene
scene_path = "/workspace/scene/scene.blend"


def mat(role, color):
    group = {
        "body": "skin",
        "head": "skin",
        "eye_l": "eyes",
        "eye_r": "eyes",
        "extra": "obi",
    }.get(role, role)
    name = group + " • " + color
    if name in b.data.materials:
        return b.data.materials[name]
    m = b.data.materials.new(name)
    m.use_nodes = True
    color = rgb(color)
    m.diffuse_color = color
    p = m.node_tree.nodes.get("Principled BSDF").inputs
    p["Base Color"].default_value = color
    p["Roughness"].default_value = 0.28 if group == "eyes" else 0.56
    p["Specular IOR Level"].default_value = 0.095 if group != "eyes" else 0.32
    p["Emission Color"].default_value = color
    p["Emission Strength"].default_value = 0.54 if group in ("skin", "eyes") else 0.31
    return m


def shell(r, rows, color, bone, tag=""):
    vs, fs, cs, ws, tags = parts[r]
    if step == 1 and len(rows[0]) >= 8:
        rows = [row[::2] for row in rows]
    n = len(rows[0])
    base = len(vs)

    def face(indices, c):
        fs.append(indices)
        cs.append(c)

    def paint(i):
        return color[min(i, len(color) - 1)] if isinstance(color, list) else color

    for j, row in enumerate(rows):
        for v in row:
            vs.append(xyz(*v))
            ws.append(bone(v) if callable(bone) else bone)
            tags.append(tag)
        if j:
            for i in range(n):
                a = base + (j - 1) * n + i
                c = base + (j - 1) * n + (i + 1) % n
                face([a, c, c + n, a + n], paint(j - 1))
    face(list(range(base, base + n))[::-1], paint(0))
    face(list(range(len(vs) - n, len(vs))), paint(len(rows) - 2))


def loft(r, c, b, sections, n=12, warp=None, tag=""):
    rows = []
    for j, (x, y, h, rx, ry) in enumerate(sections):
        row = []
        for i in range(n):
            t = 2 * pi * i / n
            a = (x + rx * cos(t), y + ry * sin(t), h)
            row.append(warp(j, t, *a) if warp else a)
        rows.append(row)
    shell(r, rows, c, b, tag)


def oval(r, c, b, x, y, h, w, d, length, n=10, k=5, tag=""):
    loft(
        r,
        c,
        b,
        [
            (x, y, h - length * cos(t), w * sin(t), d * sin(t))
            for t in [0.13 + (pi - 0.26) * i / (k - 1) for i in range(k)]
        ],
        n,
        tag=tag,
    )


def cord(r, c, b, path, n=7, axis=(0, 1, 0), tag=""):
    # Swept elliptical cross-section. Path coordinates followed by width and optional depth.
    if step != 1 and (r == "tail" or (r == "hair" and len(path) >= 9)):
        original = path
        path = []
        colors = []
        for k in range(len(original) - 1):
            a, b0, c0, d = [
                Vector(original[max(0, min(len(original) - 1, k + f))][:3])
                for f in (-1, 0, 1, 2)
            ]
            for t in [0, 0.25, 0.5, 0.75] if r == "tail" else [0, 0.5]:
                pos = 0.5 * (
                    2 * b0
                    + (c0 - a) * t
                    + (2 * a - 5 * b0 + 4 * c0 - d) * t * t
                    + (-a + 3 * b0 - 3 * c0 + d) * t**3
                )
                path.append(
                    (
                        *pos,
                        *[
                            v * (1 - t) + w * t
                            for v, w in zip(original[k][3:], original[k + 1][3:])
                        ],
                    )
                )
                if isinstance(c, list):
                    left = bytes.fromhex(c[min(k, len(c) - 1)])
                    right = bytes.fromhex(c[min(k + 1, len(c) - 1)])
                    colors.append(
                        bytes(
                            round(u * (1 - t) + v * t) for u, v in zip(left, right)
                        ).hex()
                    )
        path.append(original[-1])
        if colors:
            c = colors
    rows = []
    for i, p in enumerate(path):
        v = Vector(p[:3])
        tangent = (
            Vector(path[min(i + 1, len(path) - 1)][:3])
            - Vector(path[max(0, i - 1)][:3])
        ).normalized()
        w = tangent.cross(Vector(axis)).normalized()
        d = w.cross(tangent)
        rows.append(
            [
                tuple(
                    v + w * p[3] * cos(2 * pi * j / n) + d * p[-1] * sin(2 * pi * j / n)
                )
                for j in range(n)
            ]
        )
    shell(r, rows, c, b, tag)


def ribbon(r, c, b, path, n=4, tag=""):
    cord(r, c, b, path, n, tag=tag)


def side(s):
    return ".L" if s > 0 else ".R"


def blend(a, b, start, end):
    def value(v):
        f = max(0, min(1, (v[2] - start) / (end - start)))
        return {a: 1 - f, b: f}

    return value


def body():
    r = "body"
    loft(
        r,
        skin,
        blend("chest", "spine", 236, 300),
        [
            (0, 1, 187, 13, 12),
            (0, 1, 201, 12, 13),
            (0, 1, 214, 23, 17),
            (0, 1, 227, 53, 25),
            (0, 1, 239, 50, 26),
            (0, 0, 265, 38, 24),
            (0, 1, 300, 30, 23),
            (0, 1, 338, 38, 27),
            (0, 3, 379, 44, 31),
            (0, 3, 397, 30, 19),
        ],
        16,
    )
    for s in (-1, 1):
        a = side(s)
        up = "upper_arm" + a
        lo = "lower_arm" + a
        hand = "hand" + a
        loft(
            r,
            skin,
            blend(up, lo, 290, 318),
            [
                (s * x, 0, h, w, d)
                for x, h, w, d in [
                    (51, 226, 6, 7),
                    (54, 238, 16, 16),
                    (60, 255, 16, 16),
                    (68, 280, 13, 13),
                    (75, 301, 11, 12),
                    (78, 309, 11, 11),
                    (86, 326, 12, 13),
                    (102, 356, 10, 10),
                    (117, 388, 7, 8),
                    (119, 395, 7, 7),
                ]
            ],
            10,
        )
        for h, c in [(264, rouge), (270, indigo), (277, rouge)]:
            x = 62 + (h - 264) * 0.32
            loft(r, c, up, [(s * x, 0, h, 16, 17), (s * (x + 1), 0, h + 3, 16, 17)], 10)
        cord(
            r,
            skin,
            hand,
            [
                (116 * s, 0, 386, 7, 6),
                (121 * s, -1, 399, 10, 6),
                (128 * s, -2, 410, 10, 5),
                (132 * s, -2, 414, 8, 4),
            ],
            9,
        )
        for i in range(4):
            x = 123 + i * 5
            h = 410 - i * 1.2
            length = [24, 30, 29, 23][i]
            cord(
                r,
                skin,
                hand,
                [
                    (s * (x - 2), -2, h - 4, 2.75),
                    (s * (x + 6 + i), -4, h + length * 0.54, 2.15),
                    (s * (x + 10 + i * 2), -8, h + length, 1.1),
                ],
                6,
            )
        cord(
            r,
            skin,
            hand,
            [
                (116 * s, -3, 399, 4.1),
                (112 * s, -7, 410, 3.1),
                (112 * s, -9, 421, 1.45),
            ],
            7,
        )
        u = "upper_leg" + a
        low = "lower_leg" + a
        foot = "foot" + a
        loft(
            r,
            skin,
            u,
            [
                (x * s, y, h, w, d)
                for x, y, h, w, d in [
                    (32, 0, 372, 22, 25),
                    (33, 0, 410, 29, 30),
                    (33, 0, 448, 27, 28),
                    (32, 0, 484, 22, 22),
                    (32, 0, 490, 19, 19),
                    (32, 0, 497, 17, 17),
                ]
            ],
        )
        loft(
            r,
            [
                "922338",
                silk,
                indigo,
                rouge,
                silk,
                rouge,
                "F4EAFB",
                "FFF6FD",
                "EEE4F7",
                "F2E9FB",
                "F9EFFF",
                "E4D9F0",
                "F0E6F9",
            ],
            blend(u, low, 536, 591),
            [
                (s * x, y, h, w, w * 1.04)
                for x, y, h, w in [
                    (32, 0, 483, 24),
                    (32, 0, 488, 24),
                    (32, 0, 490, 23),
                    (32, 0, 495, 23),
                    (32, 0, 498, 22),
                    (32, 0, 510, 21),
                    (32, 0, 515, 21),
                    (31, 0, 542, 19),
                    (31, -2, 564, 17),
                    (31, 0, 581, 18),
                    (31, 4, 609, 21),
                    (31, 6, 645, 18),
                    (31, 5, 693, 12),
                    (31, 4, 721, 11),
                    (31, 5, 731, 12),
                    (31, 5, 746, 11),
                    (31, 4, 757, 14),
                ]
            ],
        )
        ribbon(r, rouge, u, [(32 * s, -25, 485, 2, 1.5), (32 * s, -23, 515, 2, 1.5)], 5)
        for d in (-1, 1):
            ribbon(
                r,
                "C7AACB",
                low,
                [(31 * s, -21, 579, 1.2, 1), (31 * s + 13 * d, -14, 572, 0.6, 0.5)],
            )
        shoes = "shoes"
        loft(
            shoes,
            "F9EEFF",
            foot,
            [
                (s * 31, 3, 735, 11, 12),
                (s * 31, 0, 746, 13, 16),
                (s * 31, -11, 757, 16, 34),
                (s * 31, -14, 764, 17, 40),
                (s * 31, -14, 770, 17, 40),
            ],
        )
        loft(
            shoes,
            [rouge, ink, "372C4A", brass, ink],
            foot,
            [
                (s * 31, -14, h, w, d)
                for h, w, d in [
                    (760, 17, 40),
                    (763, 20, 44),
                    (768, 20, 45),
                    (777, 19, 44),
                    (779, 19, 43),
                    (781, 18, 42),
                ]
            ],
            14,
        )
        for y, d in [(-39, 17), (14, 14)]:
            loft(
                shoes,
                [ink, brass, navy],
                foot,
                [
                    (s * 31, y, h, w, d)
                    for h, w in [(775, 18), (788, 17), (790, 17), (792, 16)]
                ],
                10,
            )
        for d in (-1, 1):
            for j, c in [(0, indigo), (3, rouge)]:
                cord(
                    shoes,
                    c,
                    foot,
                    [
                        (s * 31 + d * 17, -14, 761 - j, 4),
                        (s * 31 + d * 13, -27, 752 - j, 4),
                        (s * 31, -44, 760 - j, 3.7),
                    ],
                    7,
                    axis=(0, 0, 1),
                )
        oval(shoes, brass, foot, s * 31, -46, 757, 3, 3, 3, 7, 4)


def portrait():
    r = "head"
    q = "head"
    loft(
        r,
        skin,
        q,
        [
            (0, -3, 98, 10, 11),
            (0, -5, 106, 20, 20),
            (0, -8, 120, 26, 28),
            (0, -8, 130, 35, 32),
            (0, -8, 149, 37, 34),
            (0, -7, 161, 36, 34),
            (0, -7, 170, 33, 33),
            (0, -7, 179, 28, 30),
            (0, -8, 188, 19, 25),
            (0, -15, 195, 8, 14),
            (0, -18, 196, 4, 8),
        ],
        24,
    )
    oval(r, "FFCEC8", q, 0, -40, 170, 1.85, 3.25, 3.2, 8, 5)
    for s in (-1, 1):
        # Eyelids follow the cheek curvature. Eyes are independently editable inset lenses.
        e = "eye_l" if s > 0 else "eye_r"
        oval(e, "FFF9EF", q, 17 * s, -36, 158, 11.4, 5.1, 8.9, 14, 7)
        for x, y, z, w, d, length, c in [
            (17, -40, 157.6, 7.4, 2.7, 8.65, "4A163B"),
            (17, -41, 158, 6.6, 2.2, 7.9, "D91B43"),
            (17, -42.1, 160.4, 5.8, 1.6, 5.2, "FF8945"),
            (17, -43, 156.6, 3.8, 1, 5.9, "56122A"),
            (17, -43.65, 156, 2.45, 0.75, 4.75, ink),
            (17, -43.6, 163.5, 3, 0.6, 1.65, "FFDA80"),
            (17 - 3 * s, -44.6, 153.8, 2, 0.55, 2.2, "FFFFFF"),
            (17 + 3 * s, -44.1, 160.7, 1, 0.35, 1.05, "FFFEE5"),
        ]:
            oval(e, c, q, x * s, y, z, w, d, length, 10, 5, tag="iris")
        ribbon(
            r,
            "311932",
            q,
            [
                (s * x, y, h, w, 1.15)
                for x, y, h, w in [
                    (5, -42, 156, 0.3),
                    (10, -43, 151, 1.2),
                    (17, -43, 149, 1.8),
                    (24, -41, 149, 2.1),
                    (28, -38, 153, 2.2),
                    (32, -35, 149, 0.23),
                ]
            ],
            6,
            "lid",
        )
        ribbon(
            r,
            "452237",
            q,
            [(s * 25, -40, 151, 1.6, 1), (s * 29, -39, 147, 0.2, 0.2)],
            5,
            "lid",
        )
        ribbon(
            r,
            "4F2946",
            q,
            [
                (s * 9, -42, 141, 0.6, 0.6),
                (s * 17, -40, 138, 1.4, 0.9),
                (s * 25, -35, 140, 0.35, 0.4),
            ],
            6,
            "brow",
        )
        for j in range(3):
            ribbon(
                r,
                "F59DA8",
                q,
                [
                    (s * (21 + 2 * j), -35 + j, 169, 0.45, 0.35),
                    (s * (19 + 2 * j), -36 + j, 171.5, 0.28, 0.35),
                ],
            )
    ribbon(
        r,
        "9E425B",
        q,
        [
            (-7, -36.5, 181, 0.4, 0.5),
            (-4, -37, 182, 1.15, 0.8),
            (0, -37.8, 182.6, 1.45, 0.95),
            (4, -37, 182, 1.15, 0.8),
            (7, -36.5, 181, 0.4, 0.5),
        ],
        8,
        "mouth",
    )
    oval(r, "F59294", q, 0, -38.7, 183, 3.6, 0.4, 0.68, 8, 4, "mouth")
    for s in (-1, 1):
        loft(
            "ears",
            ["756895", "514876", hair, ink, navy],
            q,
            [
                (s * x, y, z, w, d)
                for x, y, z, w, d in [
                    (29, 2, 40, 1, 1),
                    (29, 1, 47, 4, 4),
                    (27, 2, 58, 8, 8),
                    (25, 3, 72, 13, 11),
                    (23, 3, 88, 17, 14),
                    (23, 2, 102, 15, 11),
                ]
            ],
        )
        loft(
            "ears",
            ["423450", "574564", "756382"],
            q,
            [
                (29 * s, -3, 50, 1, 1),
                (27 * s, -7, 64, 3, 3),
                (24 * s, -9, 77, 8, 4),
                (23 * s, -10, 91, 12, 4),
            ],
            8,
        )
        for j in range(3):
            cord(
                "ears",
                "BFABC7",
                q,
                [
                    (s * (19 + j * 5), -13, 90, 3),
                    (s * (19 + j * 5), -14, 85, 3.2),
                    (s * (23 + j * 4), -12, 77 + j * 2, 0.25),
                ],
                5,
            )
    # Dark crown and graduated back mane.
    r = "hair"
    loft(
        r,
        hair,
        q,
        [
            (0, 2, 82, 10, 12),
            (0, 3, 88, 25, 25),
            (0, 1, 101, 38, 39),
            (0, 0, 114, 44, 46),
            (0, 0, 124, 46, 46),
            (0, 0, 125, 42, 43),
            (0, 0, 113, 37, 41),
            (0, 0, 100, 29, 31),
            (0, 0, 94, 18, 20),
        ],
        20,
        lambda j, t, x, y, h: (
            x,
            y,
            h + [0, 0, 0, 9, 20, 20, 9, 0, 0][j] * (1 + sin(t)),
        ),
    )
    loft(
        r,
        [hair, hair, hair, "332D49", "403958", "696182", "988DB3"],
        q,
        [
            (0, 32, 110, 31, 7),
            (0, 38, 148, 43, 10),
            (0, 37, 176, 44, 10),
            (0, 40, 198, 47, 10),
            (0, 47, 216, 50, 11),
            (0, 54, 230, 53, 10),
            (0, 62, 239, 51, 9),
            (0, 66, 249, 45, 6),
            (0, 70, 257, 36, 1),
        ],
        16,
        lambda j, t, x, y, h: (x, y, h + max(0, j - 4) * 1.25 * sin(5 * t)),
    )
    for s in (-1, 1):
        for j in range(3):
            ribbon(
                r,
                [hair, hair, "312945", "3B3351", "4D4262", "5F5476"],
                q,
                [
                    (s * x, y, h, w, d)
                    for x, y, h, w, d in [
                        (10 + j * 9, 33, 105, 6, 5),
                        (11 + j * 11, 40, 146, 11, 8),
                        (12 + j * 12, 46, 186, 13, 8),
                        (13 + j * 14, 61, 211, 14, 9),
                        (14 + j * 15, 71, 225, 13, 9),
                        (16 + j * 16, 76, 246 - j * 2, 11, 6),
                        (16 + j * 15, 78, 261 - j * 4, 0.6, 0.4),
                    ]
                ],
                8,
            )
        for j in (0, 1):
            path = [
                (s * x, y, h, w, d)
                for x, y, h, w, d in [
                    (39, -6, 108, 3, 4),
                    (47, 4, 165, 8, 10),
                    (52, 15, 190, 10, 10),
                    (68, 45, 214 + j * 6, 10, 11),
                    (95 - j * 14, 65, 232 + j * 9, 9, 8),
                    (116 - j * 20, 92, 247 + j * 6, 7, 8),
                    (108 - j * 18, 107, 267, 8, 7),
                    (104 - j * 13, 116, 278, 8, 6),
                    (113 - j * 18, 124, 291, 7, 6),
                    (109 - j * 19, 120, 301, 4, 4),
                    (100 - j * 22, 115, 302 - j * 12, 0.4, 0.5),
                ]
            ]
            ribbon(
                r,
                [
                    hair,
                    hair,
                    hair,
                    "312947",
                    "473D63",
                    "675983",
                    "897DAC",
                    "A99BCD",
                    "BCADD2",
                ],
                q,
                path,
                8,
            )
        ribbon(
            r,
            [hair, hair, hair, hair, hair, "37304E", "645575", "9585AC", "B8A6CB"],
            q,
            [
                (s * x, y, h, w, d)
                for x, y, h, w, d in [
                    (26, -31, 102, 6, 7),
                    (35, -35, 124, 7, 9),
                    (38, -31, 150, 6, 8),
                    (37, -32, 178, 6, 8),
                    (36, -38, 199, 8, 9),
                    (44, -44, 219, 9, 8),
                    (46, -51, 232, 7, 7),
                    (39, -60, 243, 6, 6),
                    (42, -65, 253, 5, 4),
                    (48, -65, 256, 2, 2),
                    (51, -64, 251, 0.3, 0.4),
                ]
            ],
            9,
        )
        for j in range(3):
            oval(r, "EADCF0", q, s * (43 + j), -15, 160 + j * 14, 5, 5, 9, 4, 3)
    for j, (a, x, h, w) in enumerate(
        [
            (-21, -35, 152, 9),
            (-14, -27, 145, 10),
            (-9, -17, 136, 8),
            (-4, 7, 146, 10),
            (5, 19, 147, 10),
            (11, 28, 144, 11),
            (22, 34, 140, 9),
        ]
    ):
        path = [
            (a * 0.55, -25, 94, 4, 3),
            (a, -39, 109, w, 5),
            (0.65 * a + 0.35 * x, -46 + j * 0.5, 124, w, 5),
            (0.25 * a + 0.75 * x, -46 + j * 0.45, h - 9, w * 0.56, 3),
            (x, -43 + j * 0.4, h, 0.35, 0.32),
        ]
        ribbon(r, "292139" if j % 2 else "302640", q, path, 8)
        ribbon(
            r,
            "665780",
            q,
            [
                (a, -46, 118, 0.3, 0.22),
                (
                    0.65 * a + 0.35 * x,
                    -51.5 + j * 0.5,
                    122 + 2 * sin(j),
                    w * 0.27,
                    0.35,
                ),
                (0.55 * a + 0.45 * x, -50 + j * 0.5, 126, 0.3, 0.21),
            ],
            5,
        )
    for s in (-1, 1):
        for j in range(2):
            ribbon(
                r,
                ink,
                q,
                [
                    (s * (34 + j * 4), -20, 114, 4, 2),
                    (s * (43 + j * 2), -10, 136, 2.1, 2),
                    (s * (44 + j * 3), -11, 166, 0.22, 0.25),
                ],
                6,
            )
    # Lacquer hair comb and knotted cords.
    for h, w, c in [(93, 4.3, rouge), (98, 2, indigo), (105, 2.7, rouge)]:
        ribbon(
            "accessory",
            c,
            q,
            [
                (
                    x,
                    -47 + 18 * (x / 46) ** 2,
                    h - 6 * (x / 46) ** 2,
                    w * (0.55 if abs(x) == 46 else 1),
                    2.8,
                )
                for x in [-46, -36, -24, -12, 0, 12, 24, 36, 46]
            ],
            8,
        )
    for s in (-1, 1):
        ribbon(
            "accessory",
            rouge,
            q,
            [
                (s * 22, -45, 99, 2, 1.8),
                (s * 24, -46, 108, 2, 2),
                (s * 35, -39, 114, 1, 2),
            ],
            6,
        )
        oval("accessory", brass, q, s * 26, -46, 104, 3, 2, 3, 7, 4)
    oval("accessory", rouge, q, 0, -49, 102, 5, 3, 6, 8, 5)


def costume():
    hips = "hips"
    ch = "chest"
    # Crossed under-jacket, corset and bell collar
    r = "inner"
    loft(
        r,
        ["263372", indigo, "213580", indigo, rouge, rouge],
        ch,
        [
            (0, y, h, w, d)
            for y, h, w, d in [
                (0, 231, 34, 26),
                (-4, 240, 43, 34),
                (-11, 258, 48, 43),
                (-10, 277, 45, 40),
                (-4, 288, 38, 33),
                (0, 303, 36, 28),
                (0, 337, 37, 29),
            ]
        ],
        18,
        lambda j, t, x, y, h: (x, y, h + (11 * abs(sin(t)) ** 6 if j == 0 else 0)),
    )
    ribbon(
        r,
        silk,
        ch,
        [(0, -37, 289, 17, 3), (0, -32, 305, 16, 3), (0, -31, 337, 18, 4)],
        8,
    )
    for s in [-1, 1]:
        ribbon(
            r,
            indigo,
            ch,
            [
                (s * 33, -23, 230, 5, 3),
                (s * 22, -46, 248, 5, 3),
                (0, -55, 267, 5, 3),
                (-s * 21, -38, 284, 5, 3),
            ],
            7,
        )
        ribbon(
            r,
            rouge,
            ch,
            [
                (s * 33, -26, 230, 1.6, 1),
                (s * 22, -50, 248, 1.6, 1),
                (0, -59, 267, 1.6, 1),
                (-s * 21, -41, 284, 1.6, 1),
            ],
            6,
        )
        ribbon(
            r,
            rouge,
            ch,
            [
                (s * 9, -15, 204, 2, 1.5),
                (s * 23, -23, 217, 2, 2),
                (s * 33, -26, 230, 2, 1.5),
            ],
            6,
        )
        for h in (311, 322, 332):
            oval(r, brass, ch, s * 10, -35, h, 2, 2, 2, 6, 4)
    loft(
        r,
        [ink, rouge, indigo, rouge],
        ch,
        [(0, 0, h, 16, 17) for h in [194, 196, 201, 204, 206]],
    )
    oval(r, brass, ch, 0, -18, 201, 3, 2, 4, 8, 4)
    r = "outfit_top"
    loft(
        r,
        silk,
        ch,
        [
            (0, y, h, w, d)
            for y, h, w, d in [
                (2, 199, 25, 21),
                (0, 210, 41, 30),
                (0, 226, 55, 36),
                (-4, 241, 55, 47),
                (-8, 258, 55, 55),
                (-7, 273, 52, 54),
                (-5, 289, 46, 43),
                (-2, 300, 41, 37),
            ]
        ],
        22,
    )
    for s in (-1, 1):
        a = side(s)
        up = "upper_arm" + a
        lo = "lower_arm" + a
        ribbon(
            r,
            ["F5E7F7", silk, silk, "FFFAF7"],
            ch,
            [
                (s * 23, -12, 200, 7, 5),
                (s * 24, -28, 211, 9, 4),
                (s * 13, -43, 229, 10, 4),
                (0, -56, 244, 10, 4),
                (-s * 12, -64, 262, 10, 4),
                (-s * 24, -56, 286, 9, 4),
            ],
            8,
        )
        ribbon(
            r,
            "C99FAE",
            ch,
            [
                (s * 17, -31, 208, 1, 1),
                (s * 9, -47, 225, 0.95, 0.9),
                (-s * 4, -60, 242, 0.94, 1),
                (-s * 17, -68, 261, 0.9, 0.8),
                (-s * 29, -60, 283, 0.7, 0.6),
            ],
            5,
        )

        # shouldercap and striped cuff, oblique seam
        def shoulder(j, t, x, y, h):
            return x, y, h - 12 * s * cos(t) * min(1, j / 3)

        loft(
            r,
            [silk, silk, lilac, stripe[1], stripe[2], stripe[3], stripe[4], ink],
            up,
            [
                (x * s, 0, h, w, d)
                for x, h, w, d in [
                    (46, 219, 9, 18),
                    (52, 230, 16, 27),
                    (59, 244, 22, 33),
                    (60, 248, 23, 34),
                    (61, 252, 24, 35),
                    (62, 256, 25, 36),
                    (63, 260, 26, 37),
                    (64, 263, 27, 38),
                    (65, 270, 29, 39),
                ]
            ],
            14,
            shoulder,
        )

        # Lantern sleeve with edge fluting
        def sleeve(j, t, x, y, h):
            q = (1.8 if j > 6 else 0.7) * sin(8 * t)
            return x + q * cos(t), y + q * sin(t), h + cos(t) * s * (10 - 3 * j) + q

        loft(
            r,
            [silk, silk, "FBF4FF", lilac, *stripe[1:], ink, "3B3048"],
            lo,
            [
                (s * x, y, h, w, d)
                for x, y, h, w, d in [
                    (80, -1, 303, 13, 19),
                    (85, 0, 318, 19, 24),
                    (93, 1, 337, 24, 28),
                    (99, 1, 353, 24, 32),
                    (101, 1, 357, 25, 33),
                    (102, 1, 361, 25, 34),
                    (103, 1, 365, 26, 35),
                    (104, 1, 369, 26, 36),
                    (105, 1, 373, 27, 36),
                    (106, 1, 379, 28, 38),
                    (106, 1, 385, 30, 39),
                ]
            ],
            20,
            sleeve,
        )
        # The outer waist drapes originate beneath the obi, behind the sleeves.
        for j, c in enumerate(stripe[::-1]):
            path = [
                (s * 31, 26 - 2 * j, 326, 12, 8),
                (s * 48, 45 - 2 * j, 347, 23, 12),
                (s * 78, 69 - 2.5 * j, 386, 27, 12),
                (s * (96 - 3 * j), 79 - j * 2, 437, 25, 11),
                (s * (109 - 4 * j), 88 - j * 2, 487, 22, 10),
                (s * (113 - 5 * j), 91 - j * 2, 519 - j * 4, 18, 10),
                (s * (112 - 5 * j), 93 - j * 2, 534 - j * 3, 17, 8),
            ]
            cord(r, c, hips, path, 8)
        cord(
            r,
            ["FFF7FE", silk, "F9F2FD", "E4DAFA", lilac],
            hips,
            [
                (s * 32, 23, 328, 13, 10),
                (s * 50, 40, 349, 25, 14),
                (s * 75, 53, 379, 26, 16),
                (s * 88, 60, 410, 25, 15),
                (s * 95, 68, 454, 22, 13),
                (s * 95, 69, 479, 19, 10),
            ],
            10,
        )
        # Diagonally wrapped white oversleeve and colored reverse welts.
        for j, col in enumerate([silk, lilac, *stripe[1:]]):
            ribbon(
                r,
                col,
                hips,
                [
                    (s * 55, 66, 355 + 6 * j, 5, 4),
                    (s * 72, 83, 375 + 6 * j, 6, 4),
                    (s * 92, 88, 394 + 6 * j, 6, 4),
                    (s * 106, 80, 408 + 6 * j, 4, 4),
                ],
                6,
            )
    # White hip peplum
    loft(
        r,
        [silk, "E6D4F1"],
        hips,
        [(0, 0, 323, 43, 36), (0, 0, 347, 51, 44), (0, 0, 352, 50, 44)],
        20,
        lambda j, t, x, y, h: (x, y, h - 7 * j * 0.5 * cos(2 * t)),
    )
    # Waist drape with waterfall hem stripes
    loft(
        r,
        [silk, silk, silk, *stripe],
        hips,
        [
            (0, y, h, w, d)
            for y, h, w, d in [
                (-47, 340, 38, 8),
                (-69, 365, 40, 8),
                (-85, 407, 42, 6),
                (-101, 457, 43, 5),
                (-104, 479, 43, 5),
                (-103, 499, 43, 5),
                (-101, 518, 42, 5),
                (-99, 537, 42, 5),
                (-97, 556, 42, 5),
            ]
        ],
        18,
        lambda j, t, x, y, h: (
            x,
            y + 3.6 * cos(6 * t) + 6 * cos(t) ** 2,
            h - 2 * cos(4 * t),
        ),
    )
    # Five individually scalloped silk skirt tiers
    for j in range(5):
        h = 341 + j * 19
        w = 65 + 10 * j

        def wave(i, t, x, y, h):
            v = (0.7 + 1.05 * i) * cos(20 * t + j * 0.56)
            return (
                x + v * cos(t),
                y + 0.85 * v * sin(t),
                h + 2 * sin(9 * t + j * 0.55) + 1.3 * sin(20 * t),
            )

        loft(
            "outfit_bottom",
            ["241D30", "342D42" if j % 2 else "3B3048", "534359", "1B1427"],
            hips,
            [
                (0, 0, h + k, w + m, (w + m) * 0.82)
                for k, m in [(-6, -15), (4, -10), (18, 1), (21, 2), (25, 3)]
            ],
            80,
            wave,
        )
    r = "obi"
    loft(
        r,
        [brass, brass, indigo, rouge, "233584", rouge, indigo],
        hips,
        [
            (0, -2, h, w, d)
            for h, w, d in [
                (288, 44, 48),
                (292, 46, 48),
                (299, 44, 44),
                (305, 43, 42),
                (312, 43, 41),
                (320, 43, 41),
                (328, 44, 42),
                (337, 45, 43),
            ]
        ],
        24,
    )
    ribbon(
        r,
        ink,
        hips,
        [
            (-44, -16, 309, 2.6, 2),
            (-34, -34, 312, 2.6, 2),
            (0, -48, 315, 2.6, 2),
            (34, -34, 312, 2.6, 2),
            (44, -16, 309, 2.6, 2),
        ],
        8,
    )
    oval(r, brass, hips, 0, -49, 315, 9, 3, 5, 8)
    oval(r, rouge, hips, 0, -52, 315, 5, 2, 3, 8)
    for s in (-1, 1):
        # Layered fan-shaped folded bow
        for j in [1, 0]:
            path = [
                (s * x, y + 17 * j, h + j * (x * 0.78), w, d)
                for x, y, h, w, d in [
                    (3, 66, 294, 11, 7),
                    (14, 72, 293, 18, 10),
                    (25, 73, 291, 22, 10),
                    (35, 72, 290, 25, 11),
                    (45, 69, 289, 28, 12),
                    (55, 65, 288, 29, 11),
                    (65, 59, 287, 25, 9),
                    (70, 53, 287, 14, 4),
                ]
            ]
            cord(
                r,
                [indigo, rouge, "253379", "9B1835", indigo, rouge, navy],
                hips,
                path,
                10,
            )
    oval(r, indigo, hips, 0, 47, 302, 29, 23, 19, 12, 6)
    for s in [-1, 1]:
        cord(
            r,
            [indigo, rouge, indigo, rouge],
            hips,
            [
                (s * 5, 91, 298, 7, 6),
                (s * 11, 91, 313, 14, 6),
                (s * 16, 88, 330, 17, 5),
                (s * 21, 85, 344, 19, 5),
                (s * 26, 85, 355, 19, 4),
            ],
            8,
        )

    loft(
        r,
        [indigo, rouge, indigo],
        hips,
        [
            (0, 74, h, w, d)
            for h, w, d in [(274, 10, 11), (280, 12, 14), (294, 12, 15), (304, 9, 12)]
        ],
    )
    # Flowing plume, with a silver lavender tip
    path = [
        (0, 57, 365, 19, 12),
        (-20, 81, 395, 34, 22),
        (-35, 102, 443, 47, 35),
        (-33, 119, 485, 50, 38),
        (-20, 132, 523, 57, 42),
        (0, 137, 552, 59, 45),
        (27, 144, 577, 55, 42),
        (55, 154, 596, 47, 38),
        (79, 172, 614, 40, 32),
        (96, 172, 636, 29, 25),
        (105, 167, 658, 18, 16),
        (111, 154, 681, 7, 8),
        (111, 144, 697, 0.7, 0.7),
    ]
    cord(
        "tail",
        [
            "201B2D",
            ink,
            navy,
            "302739",
            "42384E",
            "584E66",
            "72647C",
            "8E7F94",
            "AA99B4",
            "C3B4D0",
            "D7CAE5",
            "EBDDF2",
        ],
        hips,
        path,
        15,
    )


def build(r):
    v, f, c, w, t = parts[r]
    me = b.data.meshes.new(r)
    me.from_pydata(v, [], f)
    me.update()
    o = objects.new(prefix + r, me)
    scene.collection.objects.link(o)
    o.parent = objects["char__root"]
    names = list(dict.fromkeys(c))
    for code in names:
        me.materials.append(mat(r, code))
    for p, key in zip(me.polygons, c):
        p.material_index = names.index(key)
        p.use_smooth = len(p.vertices) == 4
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    for i, a in enumerate(w):
        for key, z in (a if isinstance(a, dict) else {a: 1}).items():
            if z > 0:
                g = o.vertex_groups.get(key) or o.vertex_groups.new(name=key)
                g.add([i], z, "REPLACE")
    for name in ("mouth", "lid", "brow"):
        if name in t:
            o[name] = [i for i, x in enumerate(t) if x == name]
    return o


def select(o):
    b.ops.object.select_all(action="DESELECT")
    b.context.view_layer.objects.active = o
    o.select_set(True)


def unwrap(o):
    select(o)
    b.ops.object.mode_set(mode="EDIT")
    b.ops.mesh.select_all(action="SELECT")
    b.ops.uv.smart_project(
        angle_limit=radians(62),
        island_margin=0.002,
        area_weight=0.15,
        scale_to_bounds=True,
    )
    b.ops.object.mode_set(mode="OBJECT")


def studio():
    scene.render.engine = "CYCLES"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -0.35
    scene.world = b.data.worlds.new("Pearl")
    scene.world.use_nodes = True
    world = scene.world.node_tree
    base = world.nodes.get("Background")
    base.inputs[0].default_value = (0.45, 0.42, 0.55, 1)
    base.inputs[1].default_value = 0.23
    mix = world.nodes.new("ShaderNodeMixShader")
    rays = world.nodes.new("ShaderNodeLightPath")
    bg = world.nodes.new("ShaderNodeBackground")
    bg.inputs[0].default_value = (0.94, 0.88, 0.94, 1)
    world.links.new(rays.outputs[0], mix.inputs[0])
    world.links.new(base.outputs[0], mix.inputs[1])
    world.links.new(bg.outputs[0], mix.inputs[2])
    world.links.new(mix.outputs[0], world.nodes.get("World Output").inputs[0])
    coords = world.nodes.new("ShaderNodeTexCoord")
    sep = world.nodes.new("ShaderNodeSeparateXYZ")
    ramp = world.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = rgb("CBC7DE")
    ramp.color_ramp.elements[1].color = rgb("FFF6F0")
    bg.inputs[1].default_value = 1.19
    world.links.new(coords.outputs["Window"], sep.inputs[0])
    world.links.new(sep.outputs[1], ramp.inputs[0])
    world.links.new(ramp.outputs[0], bg.inputs[0])
    for name in ["Cameras", "Lights"]:
        col = b.data.collections.new(name)
        scene.collection.children.link(col)
    for name, loc, power, size, color in [
        ("Spring", (-1.8, -2.4, 3.3), 169, 1.8, "FFF0E4"),
        ("Ice", (2.3, -1.7, 1.9), 56, 1.6, "DCDDFF"),
        ("Moon", (1, 1.5, 2.9), 145, 1.6, "FDEAFF"),
        ("Peach", (-1.7, 1.4, 1), 73, 2, "FFE7DF"),
        ("Portrait", (0, -3, 1.3), 0, 1, "FFFFFF"),
    ]:
        data = b.data.lights.new(name, "AREA") if power else b.data.cameras.new(name)
        obj = objects.new(name, data)
        b.data.collections["Lights" if power else "Cameras"].objects.link(obj)
        obj.location = loc
        obj.rotation_euler = (
            (Vector((0, 0, 0.8)) - obj.location).to_track_quat("-Z", "Y").to_euler()
        )
        if power:
            data.energy = power
            data.size = size
            data.color = rgb(color)[:3]
        else:
            scene.camera = obj
            data.type = "ORTHO"
            data.ortho_scale = 1.8
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True


def draft():
    global scene, objects
    b.ops.wm.read_factory_settings(use_empty=True)
    scene = b.context.scene
    objects = b.data.objects
    root = objects.new("char__root", None)
    scene.collection.objects.link(root)
    root.empty_display_size = 0.06
    scene.unit_settings.system = "METRIC"
    body()
    portrait()
    costume()
    for r in roles:
        build(r)
    print(
        "TRI",
        sum(len(o.data.loop_triangles) for o in scene.objects if o.type == "MESH"),
    )


def bind():
    arm = b.data.armatures.new("Festival • humanoid")
    rig = objects.new(prefix + "rig", arm)
    scene.collection.objects.link(rig)
    rig.parent = objects["char__root"]
    select(rig)
    b.ops.object.mode_set(mode="EDIT")

    def bone(name, base, end, parent):
        p = arm.edit_bones.new(name)
        p.head = xyz(*base)
        p.tail = xyz(*end)
        if parent:
            p.parent = arm.edit_bones[parent]

    last = None
    for name, h, k in [
        ("hips", 388, 338),
        ("spine", 338, 277),
        ("chest", 277, 227),
        ("neck", 227, 187),
        ("head", 187, 83),
    ]:
        bone(name, (0, 0, h), (0, 0, k), last)
        last = name
    for s in [-1, 1]:
        a = side(s)
        shoulder = (s * 52, 0, 232)
        elbow = (s * 77, 0, 306)
        wrist = (s * 118, 0, 391)
        knee = (s * 31, -1, 565)
        ankle = (s * 31, 4, 740)
        bone("shoulder" + a, (0, 0, 227), shoulder, "chest")
        bone("upper_arm" + a, shoulder, elbow, "shoulder" + a)
        bone("lower_arm" + a, elbow, wrist, "upper_arm" + a)
        bone("hand" + a, wrist, (s * 140, -4, 429), "lower_arm" + a)
        bone("upper_leg" + a, (s * 32, 0, 380), knee, "hips")
        bone("lower_leg" + a, knee, ankle, "upper_leg" + a)
        bone("foot" + a, ankle, (s * 31, -46, 764), "lower_leg" + a)
    b.ops.object.mode_set(mode="OBJECT")
    for role in roles:
        o = objects[prefix + role]
        o.modifiers.new("Skin", "ARMATURE").object = rig
    h = objects[prefix + "head"]
    h.shape_key_add(name="Basis")
    blink = h.shape_key_add(name="blink")
    for i in h["lid"]:
        v = blink.data[i].co
        v.z = (
            xyz(0, 0, 161).z
            + 0.54 * (v.z - xyz(0, 0, 151).z)
            + 0.008 * ((abs(v.x) / unit - 17) / 13) ** 2
        )
        v.y -= 0.004
    for i in h["brow"]:
        blink.data[i].co.z -= 0.004
    for key in ("smile", "mouth_a"):
        shape = h.shape_key_add(name=key)
        for i in h["mouth"]:
            v = shape.data[i].co
            x = abs(v.x) / unit
            v.x *= 1.36 if key == "smile" else 0.83
            v.z = xyz(0, 0, 182).z + (v.z - xyz(0, 0, 182).z) * (
                1.45 if key == "smile" else 3.1
            )
            if key == "smile":
                v.z += unit * ((x / 7) ** 2 * 3 - 0.6)
            else:
                v.z -= unit * 4.1 * (x / 7) ** 2
            v.y -= 0.003
    for name in ("eye_l", "eye_r"):
        o = objects[prefix + name]
        o.shape_key_add(name="Basis")
        lid = o.shape_key_add(name="close")
        for p in lid.data:
            p.co.z = xyz(0, 0, 160).z + 0.028 * (p.co.z - xyz(0, 0, 158).z)
            p.co.y += 0.021
        driver = lid.driver_add("value").driver
        var = driver.variables.new()
        var.name = "eyelid"
        var.type = "SINGLE_PROP"
        target = var.targets[0]
        target.id_type = "KEY"
        target.id = h.data.shape_keys
        target.data_path = 'key_blocks["blink"].value'
        driver.expression = "eyelid"


def pose():
    rig = objects[prefix + "rig"]
    for name, angle in [
        ("upper_arm.R", 44),
        ("lower_arm.R", 104),
        ("hand.R", -5),
        ("head", 9),
        ("upper_arm.L", -5),
    ]:
        p = rig.pose.bones[name]
        p.rotation_mode = "QUATERNION"
        q = p.bone.matrix_local.to_quaternion()
        p.rotation_quaternion = (
            q.inverted() @ Matrix.Rotation(radians(angle), 4, "Y").to_quaternion() @ q
        )
        p.keyframe_insert("rotation_quaternion", frame=1)
    face = objects[prefix + "head"].data.shape_keys
    smile = face.key_blocks["smile"]
    smile.value = 0.8
    smile.keyframe_insert("value", frame=1)
    for obj, name in [(rig, "POSE_SHOWCASE"), (face, "POSE_SHOWCASE_face")]:
        act = obj.animation_data.action
        act.name = name
        act.use_fake_user = True
        obj.animation_data.action = None
    for p in rig.pose.bones:
        p.matrix_basis = Matrix.Identity(4)
    smile.value = 0


def festival():
    for m in objects[prefix + "accessory"].data.materials:
        p = m.node_tree.nodes.get("Principled BSDF").inputs
        if m.name.endswith(rouge):
            p["Base Color"].default_value = rgb("F4B23B")
            p["Metallic"].default_value = 0.88
            p["Roughness"].default_value = 0.31
            p["Anisotropic"].default_value = 0.45
            p["Emission Color"].default_value = rgb("F99B28")
            p["Emission Strength"].default_value = 0.46
            m.diffuse_color = rgb("F4B23B")
    loft(
        "extra",
        "FFCD66",
        "hips",
        [
            (0, -2, h, w, d)
            for h, w, d in [
                (331, 44.7, 42.7),
                (332, 46, 44),
                (336, 46.5, 44.5),
                (337, 45.3, 43.4),
            ]
        ],
        24,
    )
    trim = build("extra")
    unwrap(trim)
    obi = objects[prefix + "obi"]
    select(obi)
    trim.select_set(True)
    b.ops.object.join()
    unwrap(obi)


def export():
    rig = objects[prefix + "rig"]
    face = objects[prefix + "head"].data.shape_keys
    data = dict(
        height_m=max(v.co.z for v in objects[prefix + "ears"].data.vertices),
        triangle_count=sum(
            len(o.data.loop_triangles) for o in scene.objects if o.type == "MESH"
        ),
        bone_count=len(rig.data.bones),
        shape_keys=list(face.key_blocks.keys())[1:],
        actions=["POSE_SHOWCASE", "POSE_SHOWCASE_face"],
    )
    for obj, name in [(rig, "POSE_SHOWCASE"), (face, "POSE_SHOWCASE_face")]:
        obj.animation_data_create().action = b.data.actions[name]
    folder = Path("/workspace/exports")
    path = str(folder / "character.glb")
    b.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_morph=True,
        export_animation_mode="ACTIONS",
        export_force_sampling=True,
    )
    (folder / "character_spec.json").write_text(json.dumps(data, indent=2))
    b.ops.wm.read_factory_settings(use_empty=True)
    b.ops.import_scene.gltf(filepath=path)
    assert all(prefix + k in b.data.objects for k in roles)
    assert any(action.name.startswith("POSE_SHOWCASE") for action in b.data.actions)
    (head,) = [
        o for o in b.context.scene.objects if o.type == "MESH" and o.data.name == "head"
    ]
    assert all(k in head.data.shape_keys.key_blocks for k in data["shape_keys"])


def commission():
    if step in (1, 2):
        draft()
        assert (
            sum(len(o.data.loop_triangles) for o in scene.objects if o.type == "MESH")
            <= 25000
        )
        for m in b.data.materials:
            m.node_tree.nodes.get("Principled BSDF").inputs[
                "Base Color"
            ].default_value = (0.56, 0.53, 0.6, 1)
            m.node_tree.nodes.get("Principled BSDF").inputs[
                "Emission Strength"
            ].default_value = 0
            m.diffuse_color = (0.56, 0.53, 0.6, 1)
    elif step == 3:
        for m in b.data.materials:
            value = rgb(m.name.split(" • ")[1])
            m.diffuse_color = value
            p = m.node_tree.nodes.get("Principled BSDF").inputs
            p["Base Color"].default_value = value
            p["Emission Strength"].default_value = (
                0.54 if m.name.startswith(("eyes", "skin")) else 0.31
            )
        for r in roles:
            unwrap(objects[prefix + r])
        top = objects[prefix + "outfit_top"]
        top.hide_render = True
        assert objects[prefix + "inner"].visible_get()
        assert all(
            len(objects[prefix + r].data.uv_layers.active.data) > 0 for r in roles
        )
        top.hide_render = False
    elif step == 4:
        bind()
    elif step == 5:
        pose()
    elif step == 6:
        festival()
    elif step == 7:
        studio()
    elif step == 8:
        export()
        return
    b.context.preferences.filepaths.save_version = 0
    b.ops.file.pack_all()
    b.ops.wm.save_as_mainfile(filepath=scene_path)
    if step == 4:
        copyfile(scene_path, "/workspace/history/character_v1.blend")
