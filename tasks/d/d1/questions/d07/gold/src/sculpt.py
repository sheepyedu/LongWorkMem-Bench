"""D07 / Night Mail. Profile stations in millimetres; all mesh coordinates in metres."""

from math import cos, sin, pi, tau, exp, radians
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = "cat__root"
OUT = Path.cwd()
ANIMAL = "01  |  Sora"
CARTON = "02  |  Night Mail"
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
    collection(CARTON if role.startswith("support") else ANIMAL).objects.link(part)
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


def sweep(role, path, n, mat, squash=1):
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
    return lathe(role, rings, [mat])


def spine():
    # One shell from the rear haunch, along the underside of the ribs to the upright neck.
    loft(
        "body",
        [
            (0.45, 0, 136, 41, 50),
            (14, 0, 119, 68, 82),
            (45, 0, 94, 84, 115),
            (77, 0, 60, 90, 160),
            (108, 0, 38, 91, 182),
            (141, 0, 20, 86, 184),
            (166, 0, 4, 84, 176),
            (190, 0, -18, 81, 158),
            (215, 0, -44, 79, 132),
            (238, 0, -76, 75, 100),
            (255, 0, -103, 68, 74),
            (268, 0, -116, 63, 62),
            (280, 0, -116, 62, 61),
            (292, 0, -116, 62, 61),
            (300, 0, -118, 63, 63),
            (310, 0, -130, 62, 64),
            (317, 0, -145, 53, 55),
        ],
        22,
        ["Cashmere", "Ivory bib"],
        split=lambda j: int(j >= 9),
    )

    for s, side in SIDE:
        loft(
            "foreleg_" + side,
            [
                (19, 45 * s, -145, 18, 22),
                (42, 45 * s, -137, 20, 24),
                (73, 46 * s, -131, 19, 23),
                (118, 48 * s, -122, 21, 28),
                (166, 52 * s, -110, 28, 41),
                (204, 49 * s, -93, 31, 44),
                (223, 42 * s, -86, 28, 37),
                (235, 39 * s, -83, 18, 25),
            ],
            12,
            ["Stockings"],
        )
        loft(
            "thigh_" + side,
            [
                (14, 72 * s, 64, 22, 45),
                (29, 75 * s, 74, 29, 62),
                (49, 77 * s, 83, 36, 76),
                (75, 74 * s, 93, 42, 89),
                (98, 72 * s, 98, 43, 88),
                (126, 68 * s, 100, 39, 78),
                (151, 62 * s, 105, 32, 62),
                (170, 55 * s, 107, 25, 49),
                (178, 50 * s, 107, 15, 30),
            ],
            12,
            ["Fawn"],
        )
        for end, x, y in [("f", 45, -165), ("b", 75, 10)]:

            def toes(p, t):
                dx = (p[0] - s * x) / 29
                scallop = sum(exp(-(((dx - c) / 0.079) ** 2)) for c in (-0.54, 0, 0.54))
                return p[0], p[1] + max(cos(t), 0) ** 2 * (5 * scallop + 6 * dx * dx), p[2]

            loft(
                "paw_" + end + side,
                [
                    (0, x * s, y, 20, 34),
                    (4, x * s, y, 27, 42),
                    (14, x * s, y, 29, 45),
                    (23, x * s, y + 2, 27, 43),
                    (32, x * s, y + 10, 23, 34),
                    (40, x * s, y + 18, 17, 23),
                ],
                20,
                ["Mittens"],
                tweak=toes,
            )

    sweep(
        "tail",
        [
            (0, 174, 84, 16),
            (2, 201, 84, 22),
            (10, 222, 95, 22),
            (25, 231, 116, 21),
            (44, 228, 139, 21),
            (61, 215, 162, 20),
            (79, 191, 184, 20),
            (95, 159, 207, 20),
            (111, 125, 224, 19),
            (133, 94, 238, 19),
            (160, 72, 249, 19),
            (184, 58, 253, 19),
            (210, 43, 250, 19),
            (232, 29, 238, 19),
            (245, 14, 217, 19),
            (251, -4, 190, 18),
            (251, -22, 159, 18),
            (246, -41, 130, 18),
            (243, -64, 104, 18),
            (241, -90, 87, 18),
            (241, -120, 79, 18),
            (241, -149, 81, 17),
            (243, -174, 92, 17),
            (245, -191, 108, 16),
            (247, -201, 126, 14),
            (247, -203, 136, 10),
            (247, -203, 141, 5),
        ],
        13,
        "Sable",
    )


# Heights and radii also define the UV space for painting the mask in W05.
SKULL = [
    (301, 0, -176, 14, 27),
    (305, 0, -174, 32, 40),
    (312, 0, -171, 47, 51),
    (320, 0, -168, 62, 65),
    (332, 0, -165, 76, 74),
    (344, 0, -163, 87, 77),
    (353, 0, -161, 92, 78),
    (364, 0, -160, 96, 78),
    (375, 0, -158, 98, 77),
    (388, 0, -156, 98, 76),
    (401, 0, -154, 96, 76),
    (413, 0, -152, 93, 74),
    (426, 0, -150, 86, 68),
    (437, 0, -148, 77, 61),
    (447, 0, -147, 63, 49),
    (455, 0, -146, 44, 34),
    (459, 0, -146, 23, 19),
]


def contour(p, t):
    x, y, z = p
    side = abs(x)

    # Malar arch, recessed eye socket, sloping bridge, whisker pads and chin.
    def g(dx, dz, a, b):
        return exp(-(((side - dx) / a) ** 2) - ((z - dz) / b) ** 2)

    return (
        x,
        y
        + max(0, cos(t))
        * (
            6 * g(43, 385, 26, 14)
            - 5 * g(41, 405, 36, 11)
            - 17 * g(0, 354, 16, 32)
            - 22 * g(21, 336, 24, 17)
            - 7 * g(0, 314, 30, 7)
            - 5 * g(64, 356, 29, 21)
        ),
        z,
    )


def face_y(x, z):
    hit = face_tree.ray_cast(Vector((x, -350, z)), Vector((0, 1, 0)))[0]
    assert hit, (x, z)
    return hit.y


def face_surface():
    global face_tree
    mesh = obj("head").data
    face_tree = BVHTree.FromPolygons(
        [v.co * 1000 for v in mesh.vertices], [p.vertices[:] for p in mesh.polygons]
    )


def eye(s, side):
    # Six contours roll from the dark eyelid over the corneal dome.
    rows = []
    for radius, offset in [
        (1, -4),
        (1.02, 1.1),
        (0.94, 2.4),
        (0.86, 2.9),
        (0.68, 6),
        (0.39, 8.6),
        (0.14, 9.8),
    ]:
        ring = []
        for i in range(24):
            a = tau * i / 24
            x = cos(a)
            z = sin(a) * (1 - 0.31 * x * x)
            px = (43 + 30 * radius * x) * s
            pz = 384 + radius * (5.4 * x + z * (19 if z > 0 else 16))
            py = face_y(px, pz) - offset
            if radius <= 0.86:
                dx, dz = px * s - 43, pz - 384
                py = min(
                    py if radius == 0.86 else py + 10,
                    -237.7 + 0.39 * dx + 0.18 * dz + 0.013 * dx**2 + 0.019 * dz**2,
                )
            ring.append((px, py, pz))
        rows.append(ring)
    lathe(
        "eye_" + side,
        rows,
        ["Lash", "Glacier"],
        split=lambda j: int(j >= 2),
        planar=lambda p: (0.5 + (p[0] * s - 43) / 68, 0.5 + (p[2] - 384) / 54),
    )


def pinna(s, side):
    # Bezier-like continuous rim with a recessed bowl and a convex back.
    border = [
        (39, 417),
        (55, 405),
        (77, 400),
        (92, 406),
        (107, 421),
        (119, 444),
        (129, 471),
        (135, 496),
        (137, 514),
        (135, 522),
        (129, 523),
        (117, 518),
        (99, 508),
        (80, 495),
        (63, 480),
        (50, 464),
        (40, 449),
        (35, 433),
    ]
    rows = []
    for scale, depth in [
        (0.25, 35),
        (0.65, 29),
        (0.94, 17),
        (1, 0),
        (0.97, -7),
        (0.86, -11),
        (0.75, -5),
        (0.64, 6),
        (0.40, 12),
        (0.15, 14),
    ]:
        ring = []
        for u, v in border:
            x = 82 + (u - 82) * scale
            z = 449 + (v - 449) * scale + (x - 65) * (0.035 if s == 1 else -0.025)
            y = -154 + (x - 85) * 0.36 + (z - 440) * 0.10 + depth * min(1, (555 - z) / 102)
            ring.append((x * s, y, z))
        rows.append(ring)
    lathe(
        "ear_" + side,
        rows,
        ["Seal", "Velvet"],
        split=lambda j: int(j >= 5),
        planar=lambda p: ((p[0] * s - 20) / 125, (p[2] - 390) / 145),
    )


def model():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    root = bpy.data.objects.new(ROOT, None)
    collection(ANIMAL).objects.link(root)
    root.empty_display_size = 0.04
    spine()
    loft("head", SKULL, 44, ["Mask"], tweak=contour)
    face_surface()
    for s, side in SIDE:
        eye(s, side)
        pinna(s, side)
    loft(
        "nose",
        [
            (345, 0, -260, 3, 3),
            (348, 0, -262, 8, 5),
            (353, 0, -262, 13, 7),
            (357, 0, -260, 15, 8),
            (360, 0, -258, 12, 6),
            (361, 0, -257, 7, 4),
        ],
        12,
        ["Truffle"],
    )
    carton()


def normalize():
    scene = bpy.context.scene
    scene.unit_settings.length_unit = "METERS"
    root = bpy.data.objects[ROOT]
    root.location = (0, 0, 0)
    for o in root.children:
        if o.type == "MESH":
            o.data.transform(o.matrix_basis)
            o.matrix_basis = Matrix.Identity(4)
    floor = max(p.co.z for p in obj("support").data.vertices)
    for side in ["fl", "fr", "bl", "br"]:
        mesh = obj("paw_" + side).data
        mesh.transform(Matrix.Translation((0, 0, floor - min(p.co.z for p in mesh.vertices))))
    assert abs(floor) < 1e-7
    assert 0.24 <= max(v.co.z for v in obj("body").data.vertices) <= 0.32
    assert (
        0.43
        <= max(v.co.y for v in obj("body").data.vertices)
        - min(v.co.y for v in obj("head").data.vertices)
        <= 0.66
    )


def topology():
    total = 0
    for part in bpy.data.objects[ROOT].children_recursive:
        if part.type != "MESH":
            continue
        clean(part)
        part.data.calc_loop_triangles()
        if not part.name.startswith(ROOT + "__support"):
            total += len(part.data.loop_triangles)
    print("Rendered triangles:", total)
    assert total <= 8000, total


def refine():
    face_surface()
    for s, side in SIDE:
        for i, (x, z, dx, dz) in enumerate(
            [
                (34, 340, 129, 18),
                (38, 337, 138, 0),
                (35, 333, 128, -19),
                (30, 330, 112, -37),
                (23, 329, 91, -51),
            ]
        ):
            path = []
            for t, r in [(0, 0.61), (0.17, 0.56), (0.38, 0.48), (0.58, 0.4), (0.82, 0.24), (1, 0.075)]:
                path.append(
                    (
                        (x + t * dx) * s,
                        face_y(s * x, z) + 1 - 52 * t + 75 * t * t,
                        z + dz * t + 21 * t * (1 - t),
                        r,
                    )
                )
            sweep("whisker_%s_%d" % (side, i), path, 3, "Porcelain")
        for i in range(2):
            x, z = 32 + 10 * i, 408 + i * 2
            sweep(
                "brow_%s_%d" % (side, i),
                [
                    (s * x, face_y(s * x, z) + 1, z, 0.48),
                    (s * (x + 6), face_y(s * x, z) - 9, z + 10, 0.39),
                    (s * (x + 15), -237, z + 19 - i * 2, 0.30),
                    (s * (x + 24), -233, z + 26 - i * 4, 0.20),
                    (s * (x + 35), -224, z + 31 - i * 6, 0.08),
                ],
                3,
                "Porcelain",
            )
        sweep(
            "smile_" + side,
            [
                (s * x, face_y(s * x, z) - 0.28, z, r)
                for x, z, r in [
                    (0, 331, 1.35),
                    (5, 328, 1.52),
                    (10, 326, 1.42),
                    (17, 325, 1.2),
                    (23, 326, 1.05),
                    (29, 328, 0.4),
                ]
            ],
            5,
            "Umber",
        )
        sweep(
            "nares_" + side,
            [
                (s * 5, -267.6, 350.7, 1),
                (s * 7, -267.35, 353, 1.85),
                (s * 10, -266.4, 354, 1.42),
                (s * 12, -265.1, 353.5, 0.42),
            ],
            5,
            "Umber",
        )
    sweep("philtrum", [(0, face_y(0, z) - 0.6, z, 1.17) for z in (332, 337, 344, 349)], 5, "Umber")
    accessories()
    # Smooth the junctions without welding away independently skinnable parts.
    mesh = obj("body").data
    body_tree = BVHTree.FromPolygons(
        [v.co for v in mesh.vertices], [p.vertices[:] for p in mesh.polygons]
    )
    for _, side in SIDE:
        for role in ("foreleg_", "thigh_"):
            limb = obj(role + side).data
            normals = []
            for vert in limb.vertices:
                _, normal, _, gap = body_tree.find_nearest(vert.co)
                weight = 0.92 * max(0, 1 - gap / 0.021) ** 2
                normals.append(vert.normal.lerp(normal, weight).normalized())
            limb.normals_split_custom_set_from_vertices(normals)


def accessories():
    # Rolled edges and recessed enamel stripe on a continuous oval copper band.
    profile = [(65, 64, 269), (69, 68, 269), (70, 69, 272), (70, 69, 288), (69, 68, 291), (65, 64, 291)]
    rings = [
        [(a * sin(i * tau / 32), -116 - b * cos(i * tau / 32), z) for i in range(32)]
        for a, b, z in profile
    ]
    lathe("collar", rings, ["Spun copper", "Patina"], split=lambda j: int(j == 2), loop=True)
    # A copper finial joins the suspension ring to the enamelled strip.
    loft(
        "keep",
        [(269, 0, -185, 3, 2.1), (272, 0, -185, 5.4, 3.4), (278, 0, -185, 5, 3), (281, 0, -185, 2, 1.7)],
        10,
        ["Spun copper"],
    )
    ring = []
    for i in range(12):
        t = tau * i / 12
        ring.append(
            [
                (
                    1.65 * sin(a),
                    -194.1 + (9.2 + 1.65 * cos(a)) * cos(t),
                    267 + (9.2 + 1.65 * cos(a)) * sin(t),
                )
                for a in [j * tau / 5 for j in range(5)]
            ]
        )
    lathe("jump_ring", ring, ["Spun copper"], loop=True)
    profile = [
        (226, 5),
        (229, 11),
        (235, 15),
        (241, 16),
        (242, 17.5),
        (245, 17.5),
        (246, 16),
        (251, 14),
        (255, 10),
        (258, 6),
        (259, 3),
    ]
    loft(
        "bell",
        [(z, 0, -198, r, r) for z, r in profile],
        16,
        ["Chime", "Spun copper"],
        split=lambda j: int(3 <= j <= 5),
    )


def carton():
    # Profiles are expressed in local panel coordinates: across, out, up.
    # The floor and each wall remain individual editable solids.
    def wall(name, origin, across, normal, width, height, slot=False, flap=0):
        half = width / 2
        base = Vector(origin)

        def world(x, y, z):
            return tuple(base + x * Vector(across) + y * Vector(normal) + Vector((0, 0, z)))

        vs, fs, ids, uvs = [], [], [], []

        def add(corners, mat):
            fs.append(corners)
            ids.append(mat)
            for k in corners:
                x, y, z = vs[k]
                if mat == 1:
                    uvs.append((0.5 + x / width, z / height))
                elif mat == 3:
                    uvs.append((x / width + 0.5, (z - height) / max(1, flap)))
                else:
                    uvs.append((x / width + 0.5, (z + y * 0.21) / height))

        # Corresponding rounded rectangular loops make an actual through-hole.
        rect = []
        cut = []
        for i in range(4):
            sx, sz = [(1, 1), (-1, 1), (-1, -1), (1, -1)][i]
            for j in range(6 if slot else 1):
                t = (i + j / 5) * pi / 2
                rect.append(
                    (sx * (half - 2) + 2 * cos(t), height / 2 + sz * (height / 2 - 2) + 2 * sin(t))
                )
                cut.append((sx * 44 + 17 * cos(t), height - 48 + sz * 1 + 17 * sin(t)))
        n = len(rect)
        for grid in [rect, cut] if slot else [rect]:
            for y in (0, 6):
                vs.extend((x, y, z) for x, z in grid)
        for i in range(n):
            j = (i + 1) % n
            add([i, j, n + j, n + i], 2)
            if slot:
                add([i, j, 2 * n + j, 2 * n + i], 0)
                add([i + n, j + n, 3 * n + j, 3 * n + i], 1)
                add([i + n * 2, j + n * 2, 3 * n + j, 3 * n + i], 2)
        if not slot:
            add(list(range(n)), 0)
            add(list(range(n, 2 * n)), 1)
        if flap:
            # Fold back along a score, with a small rolled edge.
            a = radians(55 if name == "left" else 32)
            poly = [
                (0, height),
                (1, height + 3),
                (flap * sin(a), height + flap * cos(a)),
                (flap * sin(a) + 5 * cos(a), height + flap * cos(a) - 5 * sin(a)),
                (6, height + 1),
                (6, height),
            ]
            start = len(vs)
            size = len(poly)
            for x in (-half + 3, half - 3):
                vs.extend((x, y, z) for y, z in poly)
            add([start + j for j in range(size)], 2)
            add([start + size + j for j in range(size)], 2)
            for i in range(size):
                j = (i + 1) % size
                add(
                    [start + i, start + j, start + size + j, start + size + i],
                    3 if i == 1 else 2 if i == 2 else 0,
                )
        part = skin(
            "support_" + name,
            [world(*p) for p in vs],
            fs,
            ["Kraft", "Mail " + name, "Flute", "Liner"],
            uvs,
            ids,
            False,
        )
        bevel = part.modifiers.new("Crushed edge", "BEVEL")
        bevel.width = 0.00085
        bevel.segments = 3
        bevel.limit_method = "ANGLE"
        part.modifiers.new("Panel normals", "WEIGHTED_NORMAL")

    wall("front", (0, -266, 0), (1, 0, 0), (0, -1, 0), 380, 194)
    wall("back", (0, 266, 0), (-1, 0, 0), (0, 1, 0), 380, 194, flap=81)
    wall("left", (-184, 0, 0), (0, -1, 0), (-1, 0, 0), 532, 194, True, 92)
    wall("right", (184, 0, 0), (0, 1, 0), (1, 0, 0), 532, 194, True)
    floor = skin(
        "support",
        [(x, y, z) for z in (-6, 0) for x, y in [(-190, -272), (190, -272), (190, 272), (-190, 272)]],
        [[0, 1, 2, 3], [4, 5, 6, 7]] + [[i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4] for i in range(4)],
        ["Kraft"],
        smooth=False,
    )
    edge = floor.modifiers.new("Fold", "BEVEL")
    edge.width = 0.0008
    edge.segments = 2
    floor.modifiers.new("Base normals", "WEIGHTED_NORMAL")
