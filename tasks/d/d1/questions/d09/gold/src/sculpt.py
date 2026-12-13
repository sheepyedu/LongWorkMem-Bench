"""D09 / Nocturne. Profile stations in millimetres; all mesh coordinates in metres."""

from math import cos, sin, tau, exp
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

ROOT = "cat__root"
OUT = Path.cwd()
ANIMAL = "01  |  Nox"
SIDE = [(1, "l"), (-1, "r")]


def obj(role):
    return bpy.data.objects[ROOT + "__" + role]


def collection(name):
    result = bpy.data.collections.get(name)
    if not result:
        result = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(result)
    return result


def material(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m


def skin(role, vertices, faces, materials, uv=None, indices=None, smooth=True):
    name = ROOT + "__" + role
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(x * 0.001 for x in pt) for pt in vertices], [], faces)
    mesh.update()
    part = bpy.data.objects.new(name, mesh)
    collection(ANIMAL).objects.link(part)
    part.parent = bpy.data.objects[ROOT]
    for mat in materials:
        mesh.materials.append(material(mat))
    for p in mesh.polygons:
        p.use_smooth = smooth
        if indices:
            p.material_index = indices[p.index]
    if uv:
        layer = mesh.uv_layers.new(name="UVMap")
        layer.uv.foreach_set("vector", np.asarray(uv, dtype="f").ravel())
    clean(part)
    return part


def clean(part):
    bm = bmesh.new()
    bm.from_mesh(part.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges), part.name
    assert bm.calc_volume(signed=True) > 0, part.name
    bm.to_mesh(part.data)
    bm.free()
    part.data.update()


def lathe(role, rings, mats, *, split=None, planar=None, vcoords=None, loop=False):
    """Stitch cyclic cross-sections. Poles have a separate UV corner per wedge."""
    n = len(rings[0])
    count = len(rings)
    verts = [p for r in rings for p in r]
    faces, uvs, slots = [], [], []

    def add(ids, coords, j):
        faces.append(ids)
        slots.append(split(j) if split else 0)
        uvs.extend([planar(verts[i]) for i in ids] if planar else coords)

    length = count if loop else count + 1
    vs = vcoords or [i / length for i in range(length + 1)]
    for j in range(count if loop else count - 1):
        a, b = j * n, (j + 1) % count * n
        for i in range(n):
            k = (i + 1) % n
            s, t = i / n, (i + 1) / n
            v, w = vs[j + int(not loop)], vs[j + 1 + int(not loop)]
            add([a + i, a + k, b + k, b + i], [(s, v), (t, v), (t, w), (s, w)], j)
    if not loop:
        for j in (0, count - 1):
            center = np.mean(rings[j], axis=0)
            pole = len(verts)
            verts.append(center)
            for i in range(n):
                v = vs[1 if j == 0 else -2]
                add(
                    [j * n + i, j * n + (i + 1) % n, pole],
                    [(i / n, v), ((i + 1) / n, v), ((i + 0.5) / n, vs[0 if j == 0 else -1])],
                    j if j else -1,
                )
    return skin(role, verts, faces, mats, uvs, slots)


def loft(role, stations, sides, mats, *, tweak=None, **kwargs):
    rings = []
    for z, x, y, a, b in stations:
        ring = []
        for i in range(sides):
            theta = (i / sides - 0.5) * tau
            point = (x + a * sin(theta), y - b * cos(theta), z)
            ring.append(tweak(point, theta) if tweak else point)
        rings.append(ring)
    return lathe(role, rings, mats, **kwargs)


def sweep(role, path, n, mat, squash=1, **kw):
    tangent = Vector((0, 0, 1))
    rings = []
    for i, pt in enumerate(path):
        axis = (
            Vector(path[min(len(path) - 1, i + 1)][:3]) - Vector(path[max(0, i - 1)][:3])
        ).normalized()
        if abs(axis.dot(tangent)) > 0.995:
            tangent = Vector((1, 0, 0))
        e2 = axis.cross(tangent).normalized()
        tangent = e2.cross(axis).normalized()
        rings.append(
            [
                tuple(
                    Vector(pt[:3])
                    + pt[3] * (tangent * cos(tau * k / n) * squash + e2 * sin(tau * k / n))
                )
                for k in range(n)
            ]
        )
    return lathe(role, rings, mat if isinstance(mat, list) else [mat], **kw)


# Longitudinal stations for the plated tail. The rigid tip rides the final link.
TRACK = [
    (0, 168, 76),
    (15, 210, 67),
    (49, 235, 55),
    (96, 243, 44),
    (144, 230, 35),
    (180, 201, 30),
    (199, 160, 30),
    (205, 114, 34),
    (206, 67, 44),
    (201, 22, 61),
    (193, -19, 85),
    (188, -54, 118),
    (193, -81, 154),
    (211, -98, 187),
    (239, -111, 209),
    (268, -120, 216),
]


def milled(name, outline, face, profile, mats, origin=None, uv=None):
    """Concentric outline stations. Each station has its own depth and land finish."""
    a, b = origin or np.mean(outline, axis=0)
    grid = [
        [face(a + (x - a) * scale, b + (y - b) * scale, d) for x, y in outline]
        for scale, d, _ in profile
    ]
    return lathe(name, grid, mats, split=lambda i: profile[max(0, i)][2], planar=uv)


def disc(name, sign, socket, radius, profile, mats, n=16):
    x, y, z = socket
    outline = [(radius * cos(i * tau / n), radius * sin(i * tau / n)) for i in range(n)]
    return milled(
        name,
        outline,
        lambda a, b, d: (sign * (x + d), y + sign * a, z + b),
        profile,
        mats,
        (0, 0),
        lambda p: (0.5 + sign * (p[1] - y) / (radius * 2.06), 0.5 + (p[2] - z) / (radius * 2.06)),
    )


def torso():
    # Neck is cylindrical for the rotating collar. The upper ceramic inlay narrows to a point.
    def chest(p, angle):
        limits = {
            46: 17,
            86: 23,
            122: 35,
            148: 43,
            154: 45,
            157: 46,
            163: 48,
            192: 56,
            222: 53,
            246: 50,
            262: 42,
        }
        x, y, z = p
        if z in limits and abs(angle) < 0.75 and abs(angle) > 0.01:
            x2 = (1 if x > 0 else -1) * limits[z] * abs(angle) / (tau / 9)
            y += (x2 * x2 - x * x) / 132
            return x2, y, z
        return p

    shell = loft(
        "body",
        [
            (0.28, 0, 104, 46, 59),
            (12, 0, 98, 66, 87),
            (46, 0, 71, 86, 125),
            (86, 0, 43, 94, 164),
            (122, 0, 27, 92, 165),
            (148, 0, 14, 87, 157),
            (154, 0, 10, 83, 151),
            (157, 0, 9, 83, 152),
            (163, 0, 6, 87, 154),
            (192, 0, -20, 86, 138),
            (222, 0, -49, 82, 116),
            (246, 0, -76, 73, 87),
            (262, 0, -89, 62, 63),
            (276, 0, -89, 60, 60),
            (291, 0, -89, 60, 60),
            (304, 0, -92, 60, 60),
            (316, 0, -102, 54, 55),
        ],
        18,
        ["Basalt", "Plastron", "Pulse", "Gasket", "Edge"],
        tweak=chest,
        split=lambda j: {5: 3, 6: 2, 7: 4, 11: 4, 12: 3, 13: 3, 14: 3}.get(j, 0),
    )
    for p in shell.data.polygons:
        if 3 <= p.index // 18 <= 11 and 7 <= p.index % 18 <= 10:
            p.material_index = 1

    for s, side in SIDE:
        # Hinged haunches, large enough to cradle the rear chassis.
        loft(
            "thigh_" + side,
            [
                (10, 77 * s, 66, 28, 48),
                (23, 85 * s, 72, 39, 75),
                (53, 88 * s, 74, 48, 96),
                (96, 85 * s, 70, 56, 101),
                (127, 79 * s, 68, 58, 90),
                (158, 73 * s, 69, 51, 74),
                (173, 69 * s, 73, 42, 56),
                (184, 60 * s, 82, 26, 35),
            ],
            14,
            ["Armour", "Gasket", "Edge"],
            split=lambda j: 1 if j < 1 else (2 if j == 5 else 0),
        )

        loft(
            "foreleg_" + side,
            [
                (26, 51 * s, -135, 19, 23),
                (43, 51 * s, -130, 24, 28),
                (48, 51 * s, -129, 24, 28),
                (52, 51 * s, -128, 23, 27),
                (57, 51 * s, -127, 25, 28),
                (119, 53 * s, -114, 24, 30),
                (134, 56 * s, -109, 26, 32),
                (140, 56 * s, -108, 23, 29),
                (149, 55 * s, -106, 23, 29),
                (181, 58 * s, -98, 30, 39),
                (219, 54 * s, -91, 37, 47),
                (238, 48 * s, -81, 28, 32),
            ],
            12,
            ["Armour", "Undercoat", "Pulse", "Edge", "Gasket"],
            split=lambda j: {-1: 4, 0: 4, 1: 2, 2: 4, 3: 3, 6: 3, 7: 4, 8: 1, 9: 1, 10: 1, 11: 1}.get(
                j, 0
            ),
        )
        # Individually keyed white gauntlets, flared at the knuckles.
        for end, xc, yc in [("f", 51, -151), ("b", 102, -35)]:
            outline = [
                (-32, -15),
                (-28, -33),
                (-18, -43),
                (-11, -37),
                (-7, -45),
                (7, -45),
                (11, -37),
                (18, -43),
                (28, -33),
                (32, -15),
                (29, 22),
                (20, 32),
                (-20, 32),
                (-29, 22),
            ]
            rings = []
            for z, r, offset in [
                (0, 0.83, 0),
                (5, 0.97, 0),
                (9, 1, 0),
                (24, 0.96, 3),
                (34, 0.78, 10),
                (39, 0.64, 16),
            ]:
                rings.append([(s * (xc + u * r), yc + v * r + offset, z) for u, v in outline])
            lathe(
                "paw_" + end + side,
                rings,
                ["Porcelain", "Sole", "Toe trim"],
                split=lambda j: 1 if j < 1 else 2 if j == 1 else 0,
            )

    # Sliding trapezoidal lands wrap a continuous black cable core.
    path = []
    for i, center in enumerate(TRACK[:-1]):
        a, b = Vector(center), Vector(TRACK[i + 1])
        rad = 18.8 - i * 0.32
        for f, r in [(0, rad * 0.80), (0.14, rad), (0.86, rad * 0.98)]:
            path.append((*a.lerp(b, f), r))
    path.extend([(*TRACK[-1], 11), (275, -122, 216, 7), (278, -122, 216, 3)])

    def link(j):
        if j >= 44:
            return 3
        if j < 0:
            return 0
        if j % 3 == 2:
            return 2 if j // 3 in (2, 5, 8, 11, 13) else 1
        if j % 3 == 0:
            return 4 if j // 3 in (5, 11, 14) else 1
        return 0

    sweep("tail", path, 8, ["Graphite", "Coupler", "Signal", "Tip", "Bronze"], split=link)


def skull():
    # Mask and mandible share tangent creases but have different finishes.
    def shape(point, t):
        x, y, z = point

        def g(cx, cz, w, h):
            return exp(-(((abs(x) - cx) / w) ** 2) - ((z - cz) / h) ** 2)

        if cos(t) > 0:
            y += cos(t) * (
                4 * g(42, 395, 28, 23)
                - 14 * g(0, 361, 17, 31)
                - 20 * g(23, 341, 24, 16)
                - 6 * g(45, 420, 37, 9)
                - 9 * g(0, 321, 36, 10)
            )
        return x, y, z

    part = loft(
        "head",
        [
            (299, 0, -126, 29, 28),
            (306, 0, -130, 46, 45),
            (321, 0, -131, 61, 63),
            (335, 0, -127, 77, 72),
            (350, 0, -120, 92, 79),
            (367, 0, -117, 105, 83),
            (388, 0, -114, 111, 84),
            (406, 0, -113, 111, 85),
            (426, 0, -109, 104, 83),
            (444, 0, -103, 93, 75),
            (459, 0, -100, 77, 64),
            (469, 0, -98, 57, 50),
            (475, 0, -98, 32, 30),
        ],
        30,
        ["Obsidian", "Undercoat", "Chin", "Dome"],
        tweak=shape,
        split=lambda j: 3 if j >= 8 else 1 if j <= 2 else 0,
    )
    for p in part.data.polygons:
        x, y, z = p.center * 1000
        if z <= 326 and y < -145 and abs(x) < 38:
            p.material_index = 2
    loft(
        "nose",
        [(344, 0, -214, 4, 5), (353, 0, -216, 15, 7), (358, 0, -214, 16, 8), (361, 0, -211, 11, 6)],
        10,
        ["Nose ceramic", "Nose edge"],
        split=lambda j: int(j == 1),
    )
    for s, side in SIDE:
        # Socket, unlit gasket, optical ring, glass and optically painted iris.
        rows = []
        for r, depth in [
            (1, -9),
            (1, 1),
            (0.94, 4),
            (0.86, 3),
            (0.8, 5),
            (0.70, 9),
            (0.41, 12),
            (0.13, 13),
        ]:
            row = []
            for i in range(22):
                a = tau * i / 22
                u = cos(a)
                v = sin(a) * (1 - 0.27 * u * u)
                x = 47 + 37 * r * u
                z = 392 + r * (9 * u + v * (27 if v > 0 else 22))
                y = -192 + 0.429 * (x - 47) + 0.0024 * (x - 47) ** 2 + 0.023 * (z - 392) - depth
                row.append((s * x, y, z))
            rows.append(row)
        lathe(
            "eye_" + side,
            rows,
            ["Eye well", "Eye edge", "Eye black", "Limbus", "Iris"],
            split=lambda j: {-1: 0, 0: 0, 1: 1, 2: 2, 3: 3}.get(j, 4),
            planar=lambda p: (0.5 + (s * p[0] - 47) / 80, 0.5 + (p[2] - 392) / 68),
        )
        rim = [
            (36, 437),
            (44, 420),
            (78, 405),
            (100, 410),
            (116, 443),
            (133, 544),
            (130, 553),
            (123, 552),
            (55, 491),
            (39, 469),
        ]
        milled(
            "ear_" + side,
            rim,
            lambda x, z, d: (s * x, -109 + (x - 79) * 0.39 + (z - 461) * 0.12 - d, z),
            [
                (0.38, -36, 0),
                (0.91, -22, 0),
                (1, 0, 1),
                (0.95, 5, 0),
                (0.79, 6, 2),
                (0.73, 5, 3),
                (0.63, -1, 4),
                (0.55, -5, 4),
                (0.16, -9, 4),
            ],
            ["Armour", "Edge", "Bronze", "Signal", "Sonar"],
            (81, 464),
            lambda p: ((s * p[0] - 33) / 106, (p[2] - 400) / 158),
        )


def model():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    world = bpy.context.scene
    world.unit_settings.system = "METRIC"
    root = bpy.data.objects.new(ROOT, None)
    root.empty_display_size = 0.045
    collection(ANIMAL).objects.link(root)
    torso()
    skull()


def normalize():
    root = bpy.data.objects[ROOT]
    root.location = (0, 0, 0)
    bpy.context.scene.unit_settings.length_unit = "METERS"
    for o in root.children:
        o.data.transform(o.matrix_basis)
        o.matrix_basis = Matrix.Identity(4)
        if o.name.startswith(ROOT + "__paw"):
            o.data.transform(Matrix.Translation((0, 0, -min(v.co.z for v in o.data.vertices))))
    shoulder = max(v.co.z for v in obj("body").data.vertices)
    length = max(v.co.y for v in obj("body").data.vertices) - min(
        v.co.y for v in obj("head").data.vertices
    )
    assert 0.24 <= shoulder <= 0.32 and 0.39 <= length <= 0.64, (shoulder, length)


def topology():
    total = 0
    for part in bpy.data.objects[ROOT].children_recursive:
        if part.type != "MESH":
            continue
        clean(part)
        part.data.calc_loop_triangles()
        total += len(part.data.loop_triangles)
    print("Rendered triangles:", total)
    assert total <= 8000, total


def hardware():
    # A recessed enamel band separates the copper rolls.
    profile = [(64, 269), (70, 269), (72, 272), (72, 287), (70, 290), (64, 290)]
    rings = [
        [(r * sin(i * tau / 24), -89 - r * cos(i * tau / 24), z) for i in range(24)] for r, z in profile
    ]
    lathe("collar", rings, ["Collar copper", "Code"], split=lambda j: int(j == 2), loop=True)
    rings = []
    for i in range(10):
        t = tau * i / 10
        rings.append(
            [
                (2.2 * sin(a), -169 + (10 + 2.2 * cos(a)) * cos(t), 265 + (10 + 2.2 * cos(a)) * sin(t))
                for a in (j * tau / 5 for j in range(5))
            ]
        )
    lathe("link", rings, ["Collar copper"], loop=True)
    loft(
        "bell",
        [
            (z, 0, -179, r, r)
            for z, r in [
                (228, 4),
                (231, 10),
                (239, 14),
                (241, 15),
                (244, 15),
                (246, 13),
                (251, 12),
                (255, 9),
                (257, 6),
                (260, 4),
            ]
        ],
        14,
        ["Jingle", "Collar copper", "Bell band"],
        split=lambda j: {2: 1, 3: 2, 4: 1, 5: 1, 6: 1, 7: 1, 8: 1, 9: 1}.get(j, 0),
    )


def refine():
    hardware()
    # Ceramic breast shield, compass inset and two matching gill plates.
    milled(
        "bib",
        [
            (-40, 203),
            (-42, 192),
            (-26, 144),
            (-8, 121),
            (8, 121),
            (26, 144),
            (42, 192),
            (40, 203),
            (0, 218),
        ],
        lambda x, z, d: (x, -165.8 + (216 - z) * 0.30 + 0.008 * x * x - d, z),
        [(0.92, -15, 0), (1, 2, 1), (0.91, 6, 2), (0.43, 8, 2)],
        ["Gasket", "Ivory rim", "Escutcheon"],
        (0, 179),
        lambda p: (0.5 + p[0] / 88, (p[2] - 116) / 108),
    )
    for s, side in SIDE:
        disc(
            "ear_drive_" + side,
            s,
            (115, -106, 390),
            40,
            [
                (0.84, -22, 0),
                (1, -4, 1),
                (0.94, 4, 2),
                (0.8, 7, 3),
                (0.71, 7, 4),
                (0.67, 9, 0),
                (0.57, 10, 5),
                (0.26, 10, 5),
            ],
            ["Gasket", "Armour", "Bronze", "Graphite", "Signal", "Antenna"],
            14,
        )
        disc(
            "hip_drive_" + side,
            s,
            (140, 67, 101),
            57,
            [
                (0.9, -22, 0),
                (1, -3, 1),
                (0.9, 5, 2),
                (0.79, 7, 3),
                (0.74, 8, 4),
                (0.69, 11, 5),
                (0.21, 11, 5),
            ],
            ["Gasket", "Edge", "Armour", "Pulse", "Bronze", "Nine"],
            16,
        )
        milled(
            "mantle_" + side,
            [
                (-159, 190),
                (-150, 213),
                (-121, 239),
                (-67, 251),
                (-34, 225),
                (-33, 195),
                (-58, 164),
                (-105, 151),
                (-140, 166),
            ],
            lambda y, z, d: (
                s
                * (
                    95
                    + 0.0027 * max(0, y + 100) ** 2
                    - 0.003 * (y + 106) ** 2
                    - 0.005 * (z - 201) ** 2
                    + d
                ),
                y,
                z,
            ),
            [(0.93, -28, 0), (1, -3, 1), (0.95, 1, 2), (0.86, 4, 3), (0.33, 7, 3)],
            ["Gasket", "Edge", "Graphite", "Intake"],
            (-95, 201),
            lambda p: ((p[1] + 164) / 137, (p[2] - 145) / 112),
        )
        disc(
            "rotor_" + side,
            s,
            (102, -103, 200),
            26,
            [(0.84, -7, 0), (1, -1, 1), (0.83, 4, 2), (0.69, 4, 3), (0.60, 5, 4)],
            ["Gasket", "Graphite", "Bronze", "Pulse", "Rotor"],
            12,
        )
        milled(
            "cheek_" + side,
            [(43, 350), (61, 364), (83, 372), (108, 365), (113, 348), (97, 334), (65, 318), (51, 321)],
            lambda x, z, d: (s * x, -193 + (x - 54) * 0.86 + (355 - z) * 0.18 - d, z),
            [(0.85, -13, 0), (1, 0, 1), (0.9, 5, 2), (0.50, 9, 2)],
            ["Undercoat", "Edge", "Louvers"],
            (79, 348),
            lambda p: ((s * p[0] - 39) / 78, (p[2] - 312) / 63),
        )
        # Three tapering wire whiskers on each side.
        for i in range(3):
            x = 29 + 5 * i
            z = 337 + 5 * i
            sweep(
                "filament_%d_" % i + side,
                [
                    ((x - (6 if i else 0)) * s, -200 if i else -185, z, 1.13),
                    ((x + 26) * s, -217, z - 5 + i * 5, 1.08),
                    ((x + 79) * s, -217, z - 15 + i * 14, 0.74),
                    ((x + 122) * s, -200, z - 31 + i * 23, 0.15),
                ],
                3,
                "Titanium",
            )
        sweep(
            "smile_" + side,
            [
                (0, -217, 335, 1.36),
                (s * 10, -218, 331, 1.5),
                (s * 21, -212, 330, 1.4),
                (s * 32, -206, 335, 0.55),
            ],
            4,
            "Lip",
        )
        milled(
            "brow_" + side,
            [(20, 414), (35, 434), (77, 450), (87, 433), (58, 426), (34, 419)],
            lambda x, z, d: (s * x, -191 + (x - 33) * 0.45 + (z - 429) * 0.51 - d, z),
            [(0.93, -10, 0), (1, 1, 1), (0.76, 5, 2)],
            ["Graphite", "Edge", "Armour"],
            (47, 433),
        )
        milled(
            "shin_" + side,
            [(-16, 119), (-15, 88), (-10, 67), (0, 59), (10, 67), (15, 88), (16, 119), (0, 131)],
            lambda x, z, d: (s * (52 + x), -157.5 + (z - 60) * 0.195 + 0.013 * x * x - d, z),
            [(0.93, -9, 0), (1, 0, 1), (0.87, 2, 2), (0.34, 4, 2)],
            ["Gasket", "Edge", "Strut"],
            (0, 98),
            lambda p: (0.5 + s * (s * p[0] - 52) / 36, (p[2] - 54) / 80),
        )
    # Raised helmet ridge whose centre line flows into the nose.
    milled(
        "crest",
        [(0, 382), (17, 415), (39, 451), (27, 467), (0, 474), (-27, 467), (-39, 451), (-17, 415)],
        lambda x, z, d: (
            x,
            -202.5
            - max(0, (460 - z) * 0.16)
            + 0.15 * (z - 386)
            + 0.0068 * (z - 396) ** 2
            + 0.003 * x * x
            - d,
            z,
        ),
        [(0.96, -18, 0), (1, 1, 1), (0.90, 4, 2), (0.54, 12, 2)],
        ["Gasket", "Bronze", "Compass"],
        (0, 437),
        lambda p: (0.5 + p[0] / 85, (p[2] - 378) / 100),
    )
    # Articulated dorsal service cover. Its upper face follows the shoulder slope.
    grid = []
    for y, z, width in [
        (0, 258, 23),
        (44, 244, 29),
        (74, 231, 33),
        (114, 213, 33),
        (140, 197, 30),
        (157, 182, 24),
        (163, 171, 20),
    ]:
        grid.append(
            [
                (width * a, y, z + h)
                for a, h in [
                    (-1, -13),
                    (-1, 0),
                    (-0.86, 6),
                    (-0.73, 7),
                    (0.73, 7),
                    (0.86, 6),
                    (1, 0),
                    (1, -13),
                ]
            ]
        )
    deck = lathe(
        "service",
        grid,
        ["Gasket", "Bronze", "Signal", "Service panel"],
        planar=lambda p: (0.5 - p[0] / 74, 1 - p[1] / 170),
    )
    for p in deck.data.polygons:
        if p.index < 48:
            p.material_index = [0, 1, 2, 3, 2, 1, 0, 0][p.index % 8]
    milled(
        "receiver",
        [(-51, 390), (-40, 421), (0, 442), (40, 421), (51, 390), (18, 357), (-18, 357)],
        lambda x, z, d: (x, -25 - 0.004 * x * x - 0.001 * (z - 394) ** 2 + 0.14 * (z - 394) + d, z),
        [(0.92, -13, 0), (1, 0, 1), (0.92, 4, 2), (0.51, 8, 2)],
        ["Gasket", "Edge", "Receiver"],
        (0, 396),
        lambda p: (0.5 - p[0] / 108, (p[2] - 350) / 99),
    )
    sweep("seam", [(0, -218, 333, 1.35), (0, -220, 341, 1.5), (0, -220, 348, 1.5)], 4, "Lip")
