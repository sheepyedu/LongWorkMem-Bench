"""Kiki • a cut-petal mechanical maquette. Dimensions in mm until mesh assembly.
Kiki by Tyson Tan, CC BY-SA 4.0. Original 3D adaptation under CC BY-SA 4.0.
The build runner supplies STEP. Each invocation runs in fresh offline Blender.
"""

import json
import math
import shutil
from math import cos, sin, pi, radians, sqrt
from pathlib import Path
from collections import defaultdict
from itertools import combinations
from mathutils.bvhtree import BVHTree
from mathutils import Euler
import bpy
import bmesh
from mathutils import Vector as V, Quaternion

STEP = int(globals().get("STEP", 1))
ROOT = "kiki__root"
P = ROOT + "__"
SCENE = "/workspace/scene/scene.blend"

E = 2 * pi
sc = bpy.context.scene
root = bpy.data.objects.get(ROOT)
rig = next((o for o in sc.objects if o.type == "ARMATURE"), None)
parts = bpy.data.collections.get("01   KIKI   /   Porcelain")
bpy.context.preferences.filepaths.save_version = 0
bpy.context.preferences.filepaths.use_file_compression = True
sc.unit_settings.system = "METRIC"
sc.unit_settings.scale_length = 1
sc.frame_start = 1
sc.frame_end = 48
sc.render.fps = 24
detail = STEP != 1
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
sides = [(1, "l"), (-1, "r")]


def xyz(v):
    return V(v) * 0.001


def signpow(a, p):
    return math.copysign(abs(a) ** p, a)


def blend(a, b, t):
    return a * (1 - t) + b * t


def curve(table, z):
    """Interpolate a section of a monotone profile."""
    if z <= table[0][0]:
        return table[0][1:]
    for a, b in zip(table, table[1:]):
        if a[0] <= z <= b[0]:
            return [blend(i, j, (z - a[0]) / (b[0] - a[0])) for i, j in zip(a[1:], b[1:])]
    return table[-1][1:]


# sRGB swatches, roughness, metallic, coat. All colour data are authored in scene
# linear space on a single BSDF. No procedural textures are lost on export.
swatches = {
    "porcelain": ("f2f7ff", 0.285, 0.04, 0.24),
    "pearl": ("d3e4f4", 0.32, 0.075, 0.2),
    "snow": ("fcfbff", 0.255, 0.028, 0.23),
    "face": ("fff6f1", 0.39, 0, 0.075),
    "hair": ("e4effb", 0.30, 0.055, 0.31),
    "ice": ("c3d0df", 0.32, 0.09, 0.22),
    "rim": ("939faa", 0.35, 0.12, 0.15),
    "ink": ("211f33", 0.37, 0, 0.14),
    "graphite": ("373749", 0.46, 0.06, 0.13),
    "lining": ("343852", 0.415, 0, 0.075),
    "slate": ("52627a", 0.31, 0.1, 0.16),
    "cyan": ("53c3ff", 0.33, 0.06, 0.22),
    "azure": ("318be2", 0.33, 0.09, 0.2),
    "energy": ("32b9ff", 0.31, 0.04, 0.26),
    "coral": ("ff758b", 0.295, 0.03, 0.22),
    "blush": ("ff9fac", 0.32, 0.035, 0.24),
    "rose": ("c85273", 0.32, 0.05, 0.28),
    "iris": ("ff7394", 0.19, 0, 0.41),
    "pool": ("36befd", 0.16, 0.05, 0.5),
    "sea": ("176cc8", 0.19, 0.02, 0.4),
    "spark": ("ffffff", 0.115, 0, 0.4),
    "plinth": ("253248", 0.275, 0.34, 0.31),
    "nickel": ("9bb7cf", 0.24, 0.65, 0.26),
    "ribbon": ("64d3fb", 0.235, 0.15, 0.23),
}


def lin(s):
    def linear(x):
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return tuple(linear(i / 255) for i in bytes.fromhex(s)) + (1.0,)


def paint(mat, key):
    hex_, r, m, coat = swatches[key]
    if STEP < 3:
        hex_, r, m, coat = "e4ebf1", 0.51, 0, 0.04
    rgb = lin(hex_)
    mat.diffuse_color = rgb
    bs = mat.node_tree.nodes.get("Principled BSDF")
    for name, val in [
        ("Base Color", rgb),
        ("Roughness", r),
        ("Metallic", m),
        ("Coat Weight", coat),
        ("Coat Roughness", 0.2),
        ("Emission Color", rgb),
        ("Emission Strength", 0.0),
    ]:
        bs.inputs[name].default_value = val


def finish(key):
    label = "Kiki • " + key.title()
    mat = bpy.data.materials.get(label)
    if not mat:
        mat = bpy.data.materials.new(label)
        mat.use_nodes = True
        mat["finish"] = key
        paint(mat, key)
    return mat


def collection(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


def start():
    global root, parts
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global sc
    sc = bpy.context.scene
    bpy.context.preferences.filepaths.save_version = 0
    sc.unit_settings.system = "METRIC"
    sc.frame_start = 1
    sc.frame_end = 48
    sc.render.fps = 24
    parts = collection("01   KIKI   /   Porcelain")
    root = bpy.data.objects.new(ROOT, None)
    parts.objects.link(root)
    root.empty_display_size = 0.06
    root["credit"] = "Kiki the Cyber Squirrel © Tyson Tan"
    root["license"] = "CC BY-SA 4.0 • https://creativecommons.org/licenses/by-sa/4.0/"
    root["reference"] = "https://cdn.kde.org/krita/marketing/kiki/electrichearts_20160903_kiki3D_03.png"
    root["changes"] = "New sculpt, hard-surface panelling, rig, expression keys and studio presentation."


class Part:
    """Closed, directly editable lofts. Each ring describes a manufacturing section."""

    def __init__(self, name, bone):
        self.name = name
        self.bone = bone
        self.verts = []
        self.faces = []
        self.weights = []
        self.tags = []
        self.hard = set()
        self.smooth = []

    def point(self, p, w):
        self.weights.append(w or self.bone)
        self.verts.append(xyz(p))
        return len(self.verts) - 1

    def face(self, inds, mat, smooth=True):
        self.faces.append(tuple(inds))
        self.tags.append(mat)
        self.smooth.append(smooth)

    def loft(self, rows, n, fn, mat, *, weights=None, creases=(), caps=None, smooth=True, closed=False):
        rings = []
        for j, row in enumerate(rows):
            weight = weights(j, row) if weights else None
            ring = []
            for i in range(n):
                ring.append(self.point(fn(row, E * i / n), weight))
            if j in creases or j - len(rows) in creases:
                self.hard.update(tuple(sorted((ring[i - 1], ring[i]))) for i in range(n))
            rings.append(ring)
        for j, a in enumerate(rings if closed else rings[:-1]):
            b = rings[(j + 1) % len(rings)]
            for i in range(n):
                k = (i + 1) % n
                tag = mat(j, (i + 0.5) * E / n) if callable(mat) else mat
                self.face((a[i], a[k], b[k], b[i]), tag, smooth)
        if not closed:
            for j in (0, -1):
                tag = caps[j] if caps else mat(0 if j == 0 else len(rows) - 2, 0) if callable(mat) else mat
                ids = rings[j]
                mid = sum((self.verts[k] for k in ids), V((0, 0, 0))) * (1000 / n)
                p = self.point(mid, self.weights[ids[0]])
                for i in range(n):
                    a, b = ids[i - 1], ids[i]
                    self.face((b, a, p) if j == 0 else (a, b, p), tag, smooth)
        return rings

    def lathe(self, profile, n=24, origin=(0, 0, 0), u=X, v=Y, w=Z, *, power=1, fn=None, **opts):
        # (axis position, lateral radius, depth, material up to next ring, lateral/depth offsets)
        o = V(origin)

        def point(row, t):
            h, rx, ry, tag, *off = row
            x, y = off if off else (0, 0)
            a = x + rx * signpow(cos(t), power)
            b = y + ry * signpow(sin(t), power)
            return fn(h, a, b, t) if fn else o + u * a + v * b + w * h

        def layer(j, t):
            mat = profile[j][3]
            return mat(t) if callable(mat) else mat

        opts.setdefault(
            "caps",
            (
                profile[0][3] if isinstance(profile[0][3], str) else layer(0, 0),
                profile[-1][3] if isinstance(profile[-1][3], str) else layer(len(profile) - 1, 0),
            ),
        )
        return self.loft(profile, n, point, layer, **opts)

    def make(self, col=None):
        mesh = bpy.data.meshes.new(self.name.title() + " • surface")
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update()
        names = list(dict.fromkeys(self.tags))
        for name in names:
            mesh.materials.append(finish(name))
        for f, tag, smooth in zip(mesh.polygons, self.tags, self.smooth, strict=True):
            f.material_index = names.index(tag)
            f.use_smooth = smooth
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges), self.name
        for edge in bm.edges:
            if tuple(sorted(v.index for v in edge.verts)) in self.hard or edge.calc_face_angle(0) > radians(
                68
            ):
                edge.smooth = False
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        o = bpy.data.objects.new(P + self.name, mesh)
        (col or parts).objects.link(o)
        o.parent = root
        if self.bone:
            bins = defaultdict(list)
            for i, w in enumerate(self.weights):
                for key, factor in ({w: 1} if isinstance(w, str) else w).items():
                    if factor > 0:
                        bins[(key, round(factor, 6))].append(i)
            for (key, factor), ids in bins.items():
                group = o.vertex_groups.get(key) or o.vertex_groups.new(name=key)
                group.add(ids, factor, "REPLACE")
        return o


# %% portrait
# Ceramic mask, curved inset eyes, swept shell locks, articulated auricles.
# z, radius, depth, centre in Y. Shallow facial plane and fuller occiput.
skull = [
    (716, 9, 9, -51),
    (718, 24, 25, -50),
    (724, 46, 49, -43),
    (737, 74, 78, -32),
    (753, 96, 99, -21),
    (772, 114, 113, -12),
    (791, 126, 123, -7),
    (812, 134, 130, -3),
    (837, 141, 134, 0),
    (862, 145, 137, 0),
    (887, 146, 138, 1),
    (909, 143, 136, 2),
    (930, 135, 130, 3),
    (948, 124, 120, 4),
    (965, 109, 105, 5),
    (980, 88, 87, 5),
    (991, 64, 65, 5),
    (998, 40, 42, 5),
    (1001, 16, 18, 5),
    (1002, 5, 5, 5),
]


def skin(x, z):
    rx, ry, y = curve(skull, z)
    return y - ry * max(0, 1 - (abs(x) / rx) ** (2 / 0.87)) ** (0.87 / 2)


def mask():
    o = Part("head", "head")

    def sculpt(row, t):
        z, a, b, y = row
        return (a * signpow(cos(t), 0.87), y + b * signpow(sin(t), 0.87), z)

    def colour(j, t):
        if skull[j][0] >= 909:
            return "hair"
        if sin(t) > 0.06:
            return "ink" if j < 5 else "hair"
        return "face"

    o.loft(skull, 48 if detail else 24, sculpt, colour, caps=("face", "hair"))
    o.make()


def lens(s, side):
    eye = Part("eye_" + side, "head")

    # Rear bowl, liner, lashes, sclera, limbal ring, corolla, pupil.
    # Sampling the face at every vertex makes a flush eye instead of a decal.
    def outline(t, dx, dz):
        u, v = cos(t), sin(t)
        x = 61 + dx * u
        z = 824 + dz * signpow(v, 0.98) * 0.94 + u * 4.4 * min(1, dx / 34)
        return x, z

    def surface(row, t):
        rx, rz, offset, petals, scale = row
        if scale:
            cut = 1 + petals * cos(6 * (t - pi / 6))
            x = 57 + rx * cos(t) * cut
            z = 826 + rz * sin(t) * cut * 0.95 + cos(t) * 1.8
        else:
            x, z = outline(t, rx, rz)
        x = 61 + (x - 61) * 1.065
        return (s * x, skin(x, z) - offset, z)

    profiles = [
        (2, 2, 2, 0, 0),
        (16, 16, 2.3, 0, 0),
        (30, 29, 2.5, 0, 0),
        (43, 38.7, 2.7, 0, 0),
        (44, 40.3, 3.8, 0, 0),
        (42.5, 36.5, 5.2, 0, 0),
        (41, 34.5, 5.8, 0, 0),
        (38.7, 31.2, 6.3, 0, 0),
        (35, 30, 7, 0, 0),
        (29, 28.6, 8, 0, 1),
        (27.8, 27.3, 8.7, 0, 1),
        (26, 26, 9.3, 0, 1),
        (22, 22, 10, 0.02, 1),
        (16.7, 17.4, 10.6, 0.215, 1),
        (15.6, 16.2, 10.9, 0.22, 1),
        (11, 11.5, 11.5, 0.19, 1),
        (6.4, 6.7, 11.9, 0, 1),
        (1.4, 1.4, 12, 0, 1),
    ]

    def colour(j, t):
        if sin(t) < 0 and cos(t) < 0.86 and j < 8:
            if (cos(t) > 0.015 and j == 6) or (cos(t) > 0.64 and j == 5):
                return "ink"
            return "face" if j <= 5 else "spark"
        if j < 3:
            return "ink"
        if j in (3, 4):
            return "coral" if sin(t) > 0.04 else "ink"
        if j in (5, 6):
            return "ink"
        if j <= 8:
            return "spark"
        if j == 9:
            return "rose"
        if j <= 11:
            return "iris" if sin(t) > -0.3 else "blush"
        if j == 12:
            return "iris"
        if j == 13:
            return "sea"
        if j == 14:
            return "pool"
        if j == 15:
            return "cyan" if sin(t) < 0 else "pool"
        return "pool"

    eye.loft(profiles, 42 if detail else 18, surface, colour, creases=(4, 7), caps=("ink", "pool"))
    if detail:
        # Pair of lacquer catchlights with a common screen-left key.
        for x, z, r in [(60 - s * 14, 842, 6.1), (61 + s * 13, 811, 3.55)]:

            def pin(h, a, b, t):
                return (s * (x + a), skin(x + a, z + b) - h, z + b)

            eye.lathe(
                [
                    (12.4, 0.82 * r, 0.66 * r, "spark"),
                    (12.8, r, 0.81 * r, "spark"),
                    (13.9, r * 0.6, r * 0.5, "spark"),
                ],
                12,
                fn=pin,
            )

        def ribbon(row, t):
            x, z, w = row
            return (s * x, skin(x, z) - 8.6 + 1.1 * cos(t), z + w * sin(t))

        eye.loft([(81, 852, 1.1), (93, 849, 2.3), (102, 846, 2.7), (110, 848, 0.5)], 8, ribbon, "ink")
    eye.make()


def features():
    part = Part("expression", "head")
    # Coral enamel nose with a tiny dark bottom bevel
    part.lathe(
        [
            (782, 1.1, 1, "rose"),
            (784, 4, 1.65, "coral"),
            (788, 7.1, 2.1, "blush"),
            (789.2, 6.1, 1.42, "blush"),
        ],
        12,
        fn=lambda z, x, y, t: (x, skin(x, z) - 3 + y, z),
    )
    lip = Part("smile", "head")
    line = [
        (-19, 767, 0.32),
        (-14, 764, 1),
        (-9, 762.3, 1.03),
        (0, 761.2, 1.02),
        (7, 762, 1),
        (13, 763.5, 0.88),
        (19, 768, 0.32),
    ]

    def smile(row, t):
        x, z, w = row
        return x, skin(x, z) - 1.65 - cos(t) * w, z + w * sin(t)

    lip.loft(line, 8, smile, "ink")
    lip.make()
    for s, side in sides:
        # Silvery brow
        def brow(row, t):
            x, z, w = row
            return s * x, skin(x, z) - 2 + cos(t) * 0.85, z + w * sin(t)

        part.loft(
            [(40, 874, 0.4), (50, 881, 1.55), (66, 886, 2.1), (79, 886, 1.9), (94, 881, 0.4)],
            8,
            brow,
            "rim",
        )
    part.make()


def coiffure():
    # Each plate rests on a separate band of scalp angles. Lower edges roll
    # forward into individual points above the eye line.
    for s, side in sides:
        for name, profile in [
            (
                "bang",
                [
                    (852, 0, 1, 1),
                    (869, 0, 10, 6),
                    (890, 1, 23, 12),
                    (911, 2, 34, 16),
                    (937, 4, 37, 18),
                    (961, 5, 36, 16),
                    (980, 6, 32, 13),
                    (993, 7, 25, 8),
                    (998, 8, 13, 3),
                ],
            ),
            (
                "fringe",
                [
                    (858, 63, 1, 2),
                    (872, 61, 5, 7),
                    (888, 57, 10, 11),
                    (910, 54, 12, 14),
                    (934, 53, 13, 16),
                    (958, 52, 11, 13),
                    (979, 50, 9, 10),
                    (991, 49, 5, 4),
                ],
            ),
        ]:
            if name == "bang" and s < 0:
                continue
            o = Part(name + "_" + side, "head")

            def lock(row, t):
                z, angle, width, thickness = row
                # An off-centre part and unequal points avoid a helmet-like seam.
                a = radians(angle + width * cos(t))
                if name == "bang":
                    a -= radians(3 + 6 * max(0, 920 - z) / 68)
                if name == "fringe" and s > 0:
                    z += max(0, 916 - z) * 0.34
                rx, ry, cy = curve(skull, z)
                rise = 4.4 + max(0, z - 974) * 0.31 + thickness * (0.5 + 0.5 * sin(t))
                return s * (rx + rise) * signpow(sin(a), 0.87), cy - (ry + rise) * signpow(cos(a), 0.87), z

            o.loft(
                profile,
                20 if name == "bang" else 14,
                lock,
                lambda j, t: "hair" if sin(t) > 0.1 else "pearl",
                caps=("ice", "pearl"),
            )
            o.make()
        sidepiece = Part("sidelock_" + side, "head")
        table = [
            (702, 102, -111, 1, 1.8),
            (730, 119, -107, 9, 12),
            (762, 132, -95, 15, 18),
            (805, 144, -77, 16, 22),
            (846, 153, -57, 15, 22),
            (882, 156, -42, 13, 22),
            (911, 155, -33, 12, 19),
            (938, 146, -27, 10, 14),
            (960, 130, -21, 6, 8),
            (970, 118, -18, 2, 3),
        ]

        def points(row, t):
            z, x, y, w, d = row
            return (s * (x + w * cos(t)), y + d * sin(t), z)

        sidepiece.loft(
            table,
            16,
            points,
            lambda j, t: "ink" if cos(t) < -0.6 and sin(t) > -0.25 else "pearl" if sin(t) > 0 else "hair",
        )
        sidepiece.make()
        rear = Part("nape_" + side, "head")
        table = [
            (702, 87, 70, 1, 2),
            (733, 111, 71, 11, 17),
            (765, 128, 68, 20, 27),
            (805, 145, 63, 22, 31),
            (848, 158, 53, 16, 28),
            (889, 162, 36, 13, 23),
            (918, 156, 23, 12, 19),
            (940, 144, 17, 8, 10),
            (951, 138, 14, 3, 5),
        ]
        rear.loft(
            table, 14, points, lambda j, t: "ink" if cos(t) < -0.6 else "pearl" if sin(t) < 0 else "hair"
        )
        rear.make()


def ear(s, side):
    # Sculpted three vanes in an oblique rising plane. Thin dark reveals
    # separate the white shields. The cyan inlay is a continuation of the tip.
    if detail:
        # A recessed bearing follows the upper arc at the edge of the skull.
        hinge = Part("auricle_pivot_" + side, "head")
        hinge.lathe(
            [
                (961, 2, 4, "graphite", 117, 4),
                (966, 6.6, 10, "slate", 115, 4),
                (970, 9, 12, "graphite", 113, 4),
                (971.7, 10, 10, "graphite", 111.5, 4),
            ],
            16,
            fn=lambda h, x, y, t: (s * x, y, h),
        )
        hinge.make()
    a = Part("ear_" + side, "ear_" + side)
    shape = [
        (972, 111, 11.2, 9),
        (978, 112, 20, 14),
        (995, 119, 32, 19),
        (1015, 128, 49, 25),
        (1042, 138, 66, 28),
        (1071, 148, 72, 30),
        (1101, 159, 70, 28),
        (1132, 173, 61, 25),
        (1156, 187, 47, 20),
        (1170, 196, 36, 17),
        (1177, 201, 30, 14),
        (1180, 203, 27, 13),
        (1191, 211, 16, 9),
        (1199, 217, 6, 4),
        (1200, 218, 3, 2),
    ]

    def shell(row, t):
        z, mid, rx, depth = row
        return (
            s * (mid + rx * signpow(cos(t), 0.88)),
            6 + depth * signpow(sin(t), 0.83) + 0.08 * (z - 980),
            z,
        )

    def colours(j, t):
        if j == 0:
            return "graphite"
        if j == 1:
            return "lining"
        if j >= 9:
            return "energy"
        if j == 8:
            return "coral"
        if j >= 7 and abs(cos(t)) > 0.6:
            return "coral"
        if abs(cos(t)) > 0.82:
            return "lining"
        if sin(t) > 0:
            return "pearl"
        return "porcelain"

    a.loft(shape, 24 if detail else 16, shell, colours, caps=("graphite", "energy"))
    if detail:
        # Inner petal, faceted leading ridge, two swept outriggers.
        panel = [
            (987, 115, -12, 2, 1),
            (1005, 122, -21, 18, 4),
            (1031, 132, -27, 39, 7),
            (1060, 142, -28, 52, 9),
            (1093, 154, -24, 54, 10),
            (1126, 168, -18, 47, 8),
            (1152, 183, -11, 31, 6),
            (1167, 192, -6, 15, 4),
            (1175, 197, -3, 2, 1),
        ]

        def point(row, t):
            z, x, y, w, d = row
            return (s * (x + w * cos(t)), y + d * sin(t), z)

        a.loft(
            panel, 16, point, lambda j, t: "snow" if sin(t) < -0.35 else "ice" if sin(t) > 0.15 else "pearl"
        )
        for flank in [-1, 1]:
            vane = []
            for z, add, w, d in [
                (990, 2.6, 1, 2),
                (1005, 7.5, 5, 6),
                (1030, 14, 10, 12),
                (1060, 16, 12, 16),
                (1090, 15, 11, 13),
                (1117, 9, 5, 8),
                (1133, 7, 1, 2),
            ]:
                x, r, _ = curve(shape, z)
                vane.append((z, x + flank * (r + add), 2 + 0.03 * (z - 980), w, d))
            a.loft(
                vane,
                12,
                point,
                lambda j, t: "coral"
                if j == 4 and sin(t) > 0.3
                else "ice"
                if cos(t) * flank < -0.3
                else "porcelain",
            )
    # Fan the blades progressively out from the hinge.
    for vert in a.verts:
        f = (vert.z - 0.972) / 0.228
        vert.x += s * (0.033 * f + 0.17 * min(1, f * 4) * (s * vert.x - 0.111 - 0.107 * f))
    a.make()


# %% costume
# Nested hard-surface tailoring. All sections are built as real solid shells.
def coat():
    # The bell hem turns inward through the blue lining to a recessed underside.
    skirt = Part("tunic", "hips")
    profile = [
        (461, 100, 73, "lining"),
        (452, 117, 86, "cyan"),
        (432, 134, 99, "cyan"),
        (422, 144, 105, "azure"),
        (422, 149, 110, "ink"),
        (426, 150, 111, "pearl"),
        (431, 151, 112, "snow"),
        (439, 150, 111, "porcelain"),
        (462, 140, 104, "porcelain"),
        (493, 117, 89, "porcelain"),
        (506, 103, 80, "pearl"),
        (508, 102, 79, "coral"),
        (512, 99, 77, "lining"),
        (514, 91, 73, "graphite"),
        (523, 84, 67, "rim"),
        (525, 79, 63, "lining"),
    ]

    def pleat(h, a, b, t):
        k = max(0, min(1, (494 - h) / 67))
        notch = (0.5 + 0.5 * cos(t * 8)) ** 1.5
        return a * (1 + 0.028 * notch * k), b * (1 + 0.018 * notch * k), h + (notch - 0.38) * 14 * k

    skirt.lathe(profile, 48 if detail else 24, fn=pleat, creases=(2, 3, 4, 6, 10, 12, 14))
    skirt.make()
    core = Part("body", "chest")
    frame = [
        (525.45, 75, 61, "graphite"),
        (530, 78, 64, "lining"),
        (534, 80, 65, "pearl"),
        (547, 83, 67, "porcelain"),
        (570, 88, 71, "porcelain"),
        (591, 93, 75, "porcelain"),
        (612, 96, 78, "pearl"),
        (626, 94, 76, "cyan"),
        (631, 93, 74, "graphite"),
        (639, 92, 73, "coral"),
        (643, 91, 72, "pearl"),
        (649, 89, 69, "porcelain"),
        (660, 82, 63, "graphite"),
        (668, 69, 53, "coral"),
        (672, 57, 46, "graphite"),
        (674, 45, 39, "graphite"),
        (684, 42, 37, "graphite"),
        (703, 39, 35, "graphite", 0, -9),
        (711, 37, 32, "slate", 0, -14),
        (715.5, 34, 29, "graphite", 0, -18),
    ]

    def textile(z, x, y, t):
        sash = max(0, 1 - abs(z - 636) / 25)
        return x + 2.2 * sash * cos(t) ** 9, y, z + sash * (-14 * abs(sin(t)) ** 3 + 6 * cos(t) ** 2)

    core.lathe(frame, 36 if detail else 20, fn=textile, creases=(2, 7, 10, 12, 15, 18))
    core.make()
    if not detail:
        return
    # A single bell-shaped central tongue turns the two side panels
    # into petal-shaped seams. A folded hem has its own blue reveal.
    center = Part("skirt_tab", "hips")
    section = [
        (398, 2, -129, 0.65),
        (405, 13, -130, 1.4),
        (422, 37, -131, 2.1),
        (433, 47, -130, 3.1),
        (442, 48, -129, 3.75),
        (465, 46, -118, 4.1),
        (487, 42, -107, 4.1),
        (503, 39, -97, 3.6),
        (519, 37, -84, 3.4),
        (529, 37, -78, 3.3),
        (545, 34, -75, 3.1),
        (559, 28, -75, 3.1),
        (568, 13, -77, 2.8),
        (579, 3, -77, 1),
    ]

    def tongue(row, t):
        z, w, y, d = row
        chevron = max(0, 1 - abs(z - 426) / 37) * (0.48 - abs(cos(t)))
        return w * cos(t), y + d * sin(t) + 0.002 * (w * cos(t)) ** 2, z - 14 * chevron

    center.loft(
        section,
        24,
        tongue,
        lambda j, t: "cyan"
        if j == 0
        else "ice"
        if j == 2 or sin(t) > 0.0 or abs(cos(t)) > 0.983
        else "snow"
        if j == 3
        else "porcelain",
        creases=(2, 3),
    )
    center.make()
    # A raised bodice seam and pointed apron panel, keyed to the front V.
    for s, side in sides:
        collar = Part("collar_" + side, "chest")

        def gorget(row, t):
            z, centre, span, dx, dy, r, d = row
            theta = radians(centre + span * cos(t))
            return (s * (dx + d * sin(t)) * sin(theta), -r - (dy + d * sin(t)) * cos(theta), z)

        collar.loft(
            [
                (672.6, 35, 32, 59, 53, 0, 1),
                (676, 36, 33, 58, 51, 1, 2.2),
                (682, 39, 37, 55, 49, 2, 4),
                (698, 37, 34, 50, 45, 8, 4.5),
                (705, 27, 24, 47, 42, 11, 3.2),
                (711, 18, 13, 46, 39, 14, 2),
                (714, 16, 3, 45, 37, 17, 1),
            ],
            20,
            gorget,
            lambda j, t: "coral" if j == 1 else "slate" if cos(t) > 0.42 else "graphite",
            creases=(2,),
        )
        collar.make()
        o = Part("placket_" + side, "chest")

        def dart(row, t):
            z, x, w, depth = row
            a = x + w * cos(t)
            width, radius = curve([(h, rx, ry) for h, rx, ry, *_ in frame], z)
            return (s * a, -radius * sqrt(max(0.03, 1 - (a / width) ** 2)) - 3.6 + depth * sin(t), z)

        o.loft(
            [
                (539, 34, 1, 0.4),
                (551, 39, 5, 1.2),
                (577, 50, 9, 1.5),
                (598, 60, 8, 1.5),
                (610, 70, 6, 1.6),
                (618, 77, 1, 0.4),
            ],
            10,
            dart,
            lambda j, t: "ice" if j == 3 else "snow",
        )
        o.make()
        # Four split skirt lames ride just outside the flutes.
        for q in range(2):
            blade = Part(("skirt_front_" if not q else "skirt_side_") + side, "hips")

            def lame(row, t):
                z, angle, span, dep = row
                u = radians(angle + span * cos(t))
                k = max(0, min(1, (494 - z) / 67))
                notch = (0.5 + 0.5 * cos(u * 8)) ** 1.5
                rx, ry = curve([(h, x, y) for h, x, y, _ in profile[4:]], z)
                off = (5.5 if q else 4.0) + dep * (1.14 if q else 1) * (1 + sin(t))
                return (
                    s * (rx * (1 + 0.028 * notch * k) + off) * sin(u),
                    -(ry * (1 + 0.018 * notch * k) + off) * cos(u),
                    z + (notch - 0.38) * 14 * k,
                )

            mid = 23 + 45 * q
            blade.loft(
                [
                    (431, mid, 1, 0.4),
                    (437, mid, 7, 1.1),
                    (441, mid, 11, 1.6),
                    (455, mid, 19, 2.7),
                    (485, mid, 19, 2.9),
                    (502, mid, 17, 1.9),
                    (506, mid, 3, 0.5),
                ],
                16,
                lame,
                lambda j, t: "coral" if j == 1 else "ice" if sin(t) < -0.1 else "porcelain",
            )
            blade.make()


def badge():
    gem = Part("chest_emblem", "chest")

    # Five individually bevelled rhombic petals on a scalloped bezel.
    def mount(row, t):
        radius, y = row
        r = radius * (1 + 0.135 * cos(5 * (t + pi / 2)))
        return r * cos(t), -y, 620 + r * sin(t)

    gem.loft(
        [(24, 78.45), (44, 83), (46, 85), (46, 88), (43, 91), (41, 93), (36, 94), (30, 94)],
        40,
        mount,
        lambda j, t: ("pearl", "energy", "energy", "lining", "graphite", "ink", "ink")[j],
        creases=(1, 3, 5),
        caps=("graphite", "ink"),
    )
    if detail:
        for i in range(5):
            a = -pi / 2 + i * E / 5

            def petal(row, t):
                width, y = row
                radial = 24 + width * 18 * signpow(cos(t), 1.48)
                cross = width * 13.6 * signpow(sin(t), 1.48)
                return radial * cos(a) - cross * sin(a), -y, 620 + radial * sin(a) + cross * cos(a)

            gem.loft(
                [(0.84, 94.5), (1, 95.4), (0.99, 97.3), (0.89, 99.4), (0.8, 101), (0.32, 102.3)],
                12,
                petal,
                lambda j, t: ("ice", "pearl", "energy", "energy", "snow")[j],
                creases=(1, 2, 4),
                caps=("pearl", "snow"),
            )
    gem.lathe(
        [(94.6, 4.9, 4.9, "slate"), (99, 5.2, 5.2, "energy"), (103, 3, 3, "energy")],
        12,
        origin=(0, 0, 620),
        u=X,
        v=Z,
        w=-Y,
    )
    gem.make()


def leg(s, side):
    # Tapered shank and round knee bearing. A narrow articulation gap
    # isolates the rotating module from the socket above and foot below.
    thigh = Part("thigh_" + side, "thigh_" + side)
    thigh.lathe(
        [
            (287, 32, 32, "graphite"),
            (296, 41, 39, "lining"),
            (302, 46, 43, "cyan"),
            (305, 47, 44, "pearl"),
            (310, 48, 45, "snow"),
            (333, 52, 49, "porcelain"),
            (370, 54, 52, "porcelain"),
            (399, 53, 50, "pearl"),
            (414, 49, 46, "graphite"),
            (427, 47, 44, "graphite"),
            (440, 44, 42, "graphite"),
            (448, 40, 37, "graphite"),
        ],
        22 if detail else 14,
        fn=lambda z, x, y, t: (s * (88 - (z - 287) * 0.09 + x), y + 1, z),
        creases=(1, 4, 8),
    )
    thigh.make()
    if detail:
        for i, angle in enumerate([-0.38, 0.39]):
            tab = Part(f"hip_plate_{i}_" + side, "thigh_" + side)

            def plate(row, t):
                z, w, depth = row
                theta = angle + w * cos(t)
                radius = 56.8 + depth * sin(t)
                return s * (88 - (z - 287) * 0.09 + radius * sin(theta)), 1 - radius * cos(theta), z

            tab.loft(
                [
                    (370, 0.015, 0.35),
                    (375, 0.18, 1.5),
                    (382, 0.28, 2),
                    (400, 0.29, 2.65),
                    (411, 0.28, 2.4),
                    (420, 0.16, 1.25),
                ],
                10,
                plate,
                lambda j, t: "ice"
                if j == 0
                else "lining"
                if j >= 3
                else "pearl"
                if sin(t) > 0
                else "porcelain",
            )
            tab.make()
    calf = Part("shin_" + side, "shin_" + side)

    def split(t):
        return "lining" if abs(cos(t)) > 0.976 else "porcelain"

    def bearing(t):
        return "slate" if abs(sin(t)) > 0.74 else "graphite"

    def shin(z, x, y, t):
        slant = max(0, 1 - abs(z - 244) / 32)
        return (
            s * (92 - (z - 110) * 0.022 + x),
            y + 5 + 6 * sin((z - 110) * pi / 165),
            z + (6 * sin(t) + 3 * cos(t)) * slant,
        )

    calf.lathe(
        [
            (106.5, 30, 28, "graphite"),
            (116, 33, 31, "lining"),
            (119, 39, 35, "coral"),
            (123, 40, 36, "pearl"),
            (128, 40, 37, "porcelain"),
            (148, 42, 39, split),
            (193, 46, 44, split),
            (218, 48, 47, "porcelain"),
            (233, 46, 47, "snow"),
            (239, 45, 46, "cyan"),
            (242, 44, 43, "lining"),
            (246, 37, 36, "graphite"),
            (252, 38, 37, bearing),
            (266, 41, 39, bearing),
            (277, 37, 36, "graphite"),
            (286, 32, 30, "graphite"),
        ],
        24 if detail else 14,
        fn=shin,
        creases=(2, 4, 9, 10, 11),
    )
    calf.make()
    if detail:
        for tag, r, cols in [("patella", 27, ("lining", "pearl", "porcelain", "snow"))]:
            plate = Part(tag + "_" + side, "shin_" + side)
            plate.lathe(
                [
                    (33, 13, 13, cols[0]),
                    (37, 24, 21, cols[1]),
                    (43, r, 24, cols[2]),
                    (47, 21, 19, cols[3]),
                    (50, 8, 9, cols[3]),
                ],
                12,
                origin=(s * 89, 0, 262),
                u=X,
                v=Z,
                w=-Y,
                power=1.26,
                creases=(1, 2),
            )
            plate.make()


def boot(s, side):
    o = Part("shoe_" + side, "foot_" + side)

    # The small cyan rhombus on the sole is integral to the tread.
    def foot(row, t):
        z, xr, yr, dy, power = row
        ax = signpow(cos(t), power)
        ay = signpow(sin(t), power)
        x = xr * ax * (1 - 0.115 * ay)
        y = dy + yr * ay
        arch = 2.5 * max(0, 1 - abs(y + 12) / 17) ** 2 if z <= 7 else 0
        lift = (4.5 if z < 8 else 6) * max(0, (-y - 95) / 28) ** 2
        zig = 6.3 * max(0, 1 - abs(z - 86) / 18) * cos(4 * t)
        return s * (92 + x - 0.06 * y), y, z + lift + arch + zig

    model = [
        (1, 7, 11, -42, 1.85),
        (0, 15, 21, -42, 1.85),
        (0, 19, 26, -42, 1.85),
        (0, 27, 39, -41, 0.87),
        (0, 36, 67, -39, 0.78),
        (0, 41, 76, -37, 0.78),
        (3, 45, 80, -37, 0.79),
        (8, 46, 81, -37, 0.78),
        (13, 47, 82, -37, 0.79),
        (17, 47, 81, -37, 0.8),
        (21, 48, 81, -37, 0.79),
        (26, 51, 83, -37, 0.78),
        (36, 52, 82, -36, 0.78),
        (47, 51, 76, -34, 0.79),
        (56, 49, 65, -24, 0.85),
        (67, 45, 51, -10, 0.9),
        (77, 42, 43, -2, 0.96),
        (83, 41, 41, 0, 0.92),
        (88, 42, 40, 1, 0.88),
        (94, 42, 40, 2, 0.91),
        (97, 41, 39, 2, 0.9),
        (100, 38, 36, 3, 0.93),
        (106, 30, 28, 5, 1),
    ]

    def colour(j, t):
        if j == 3:
            return "coral" if abs(sin(t)) > 0.84 else "lining"
        if j in (6, 7) and abs(sin(t)) < 0.5:
            return "ink"
        if 11 <= j <= 14 and (0.47 < sin(t) < 0.92 or -0.3 < sin(t) < -0.08):
            return "pearl"
        if 11 <= j <= 13 and sin(t) < -0.7 and abs(cos(t)) < 0.46:
            return "ice" if abs(cos(t)) < 0.16 else "pearl"
        if 14 <= j <= 15 and sin(t) < -0.6:
            return "cyan"
        return [
            "ink",
            "cyan",
            "ink",
            "lining",
            "graphite",
            "lining",
            "cyan",
            "azure",
            "ink",
            "pearl",
            "porcelain",
            "snow",
            "porcelain",
            "porcelain",
            "pearl",
            "porcelain",
            "cyan",
            "coral",
            "lining",
            "blush",
            "pearl",
            "graphite",
        ][j]

    o.loft(
        model,
        28 if detail else 16,
        foot,
        colour,
        creases=(1, 2, 5, 8, 10, 16, 18, 20),
        caps=("lining", "graphite"),
    )
    o.make()


def arm_frame(s):
    a = V((s * 122, 0, 648))
    d = V((s * 0.717, -0.067, -0.694)).normalized()
    u = V((s * 0.694, 0, 0.717)).normalized()
    v = d.cross(u).normalized() * s
    return a, d, u, v


def arm(s, side):
    a, d, u, v = arm_frame(s)
    sleeve = Part("sleeve_" + side, "upper_arm_" + side)

    def arm_point(h, x, y, t):
        scallop = max(0, min(1, (h - 126) / 50))
        edge = 4 * cos(5 * t) * scallop if x * x + y * y > 2000 else 0
        return a + d * (h + edge) + u * x + v * y

    def panel(t):
        return "pearl" if cos(t * 5) < -0.88 else "porcelain"

    sleeve.lathe(
        [
            (-23, 8, 8, "graphite"),
            (-19, 19, 19, "graphite"),
            (-10, 26, 26, "graphite"),
            (-1, 30, 30, "slate"),
            (2, 31, 31, "cyan"),
            (8, 32, 32, "graphite"),
            (14, 34, 34, "pearl"),
            (21, 39, 39, "snow"),
            (29, 41, 41, "porcelain"),
            (39, 41, 41, "coral"),
            (44, 42, 42, "lining"),
            (47, 40, 40, "ice"),
            (52, 43, 43, "porcelain"),
            (75, 48, 48, panel),
            (111, 56, 55, panel),
            (143, 69, 65, "porcelain"),
            (159, 79, 72, "pearl"),
            (163, 80, 74, "lining"),
            (167, 81, 75, "cyan"),
            (174, 84, 78, "porcelain"),
            (178, 85, 79, "blush"),
            (185, 86, 80, "coral"),
            (188, 83, 76, "pearl"),
            (186, 78, 72, "ice"),
            (176, 72, 65, "cyan"),
            (164, 63, 56, "lining"),
            (156, 44, 41, "lining"),
            (154, 33, 33, "graphite"),
            (156, 23, 23, "graphite"),
            (165, 19, 19, "graphite"),
        ],
        30 if detail else 16,
        fn=arm_point,
        creases=(5, 6, 9, 10, 12, 16, 17, 19, 21, 22, 23, 25, 27, 29),
    )
    sleeve.make()
    fore = Part("forearm_" + side, "forearm_" + side)
    fore.lathe(
        [
            (166, 15, 15, "graphite"),
            (175, 19, 18, "slate"),
            (182, 21, 19, "graphite"),
            (188, 20, 18, "pearl"),
            (194, 21, 19, "porcelain"),
            (212, 18, 16, "coral"),
            (215, 17, 15, "graphite"),
            (219, 15, 13, "slate"),
        ],
        14,
        a,
        u,
        v,
        d,
        creases=(3, 6),
    )
    fore.make()
    hand = Part("hand_" + side, "hand_" + side)
    hand.lathe(
        [
            (219.5, 14, 12, "pearl"),
            (225, 16, 12, "porcelain"),
            (238, 18, 11, "snow"),
            (243, 16, 9, "porcelain"),
        ],
        14,
        a,
        u,
        v,
        d,
        power=0.83,
    )
    fingers = [(-12, 21), (-4, 26), (4, 27), (12, 24)] if detail else [(-8, 22), (0, 27), (8, 24)]
    for k, (x, length) in enumerate(fingers):
        start = 244
        tip = start + length

        def finger(z, q, b, t):
            f = (z - start) / length
            return a + d * z + u * (q + x * (1 + 0.43 * f)) + v * (b + (4 if k == 0 else 2) * f * f)

        hand.lathe(
            [
                (start, 3.3, 6, "snow"),
                (start + 6, 3.55, 6, "porcelain"),
                (tip - 8, 3.55, 5, "ice"),
                (tip - 6.5, 3.6, 5, "coral"),
                (tip - 2, 3.4, 4, "blush"),
                (tip, 2, 2, "cyan"),
            ],
            8,
            fn=finger,
        )
    hand.lathe(
        [
            (0, 3.8, 4, "porcelain"),
            (7, 5.3, 6, "snow"),
            (15, 4.7, 5, "coral"),
            (19, 4.1, 4, "blush"),
            (21, 2, 2, "blush"),
        ],
        10,
        a + d * 227 + u * 20.4,
        (u * 0.86 - d * 0.51),
        v,
        d * 0.86 + u * 0.51,
    )
    # Slightly oversized articulated gloves, anchored at the wrist seam.
    pivot = xyz(a + d * 219.25)
    for i, b in enumerate(hand.verts):
        delta = b - pivot
        taper = min(1, max(0, delta.dot(d) * 1000 / 5))
        hand.verts[i] = pivot + delta * (1.12 + 0.36 * taper) + d * delta.dot(d) * (0.33 - 0.36 * taper)
    hand.make()


def clothing():
    coat()
    badge()
    for s, side in sides:
        leg(s, side)
        boot(s, side)
        arm(s, side)


# %% plume
# A tapered scroll. Paired rails keep the concave and convex shells fair.
# X centre, YZ outside, YZ inside, half-span, fairing gauge
rails = [
    (0, 98, 499, 98, 555, 28, 1),
    (0, 106, 494, 106, 560, 33, 1),
    (0, 115, 491, 115, 563, 36, 1),
    (0, 120, 491, 120, 563, 36, 1),
    (0, 127, 493, 127, 561, 34, 1),
    (-2, 143, 484, 141, 565, 41, 1),
    (-5, 149, 481, 146, 569, 44, 1),
    (-8, 154, 480, 150, 570, 45, 1),
    (-14, 176, 469, 162, 578, 54, 1),
    (-27, 213, 451, 185, 592, 71, 1),
    (-41, 258, 438, 203, 606, 84, 1),
    (-57, 311, 433, 222, 620, 96, 1),
    (-76, 373, 437, 241, 638, 105, 1),
    (-96, 438, 452, 260, 659, 114, 1),
    (-115, 492, 478, 275, 679, 123, 1),
    (-133, 535, 513, 286, 699, 132, 1),
    (-147, 572, 560, 298, 719, 141, 1),
    (-162, 600, 617, 310, 749, 151, 1),
    (-175, 619, 679, 320, 777, 160, 1),
    (-185, 628, 740, 327, 806, 168, 1),
    (-192, 629, 787, 330, 827, 173, 1),
    (-198, 628, 822, 331, 844, 176, 1),
    (-208, 621, 876, 330, 859, 182, 1),
    (-222, 605, 931, 326, 873, 186, 1),
    (-237, 577, 981, 318, 885, 190, 1),
    (-253, 539, 1029, 307, 895, 191, 1),
    (-270, 493, 1066, 293, 902, 191, 1),
    (-288, 442, 1095, 277, 905, 188, 1),
    (-306, 386, 1111, 262, 905, 183, 1),
    (-323, 329, 1114, 249, 902, 174, 1),
    (-337, 278, 1107, 236, 894, 162, 1),
    (-349, 234, 1090, 225, 884, 148, 1),
    (-359, 198, 1065, 214, 870, 132, 1),
    (-367, 169, 1032, 204, 853, 111, 1),
    (-370, 149, 994, 193, 834, 89, 1),
    (-370, 139, 951, 183, 817, 66, 1),
    (-366, 138, 905, 174, 803, 43, 1),
    (-359, 143, 862, 165, 794, 26, 1),
    (-353, 151, 822, 161, 788, 13, 1),
    (-349, 155, 792, 159, 784, 4, 1),
]
# Centrelines at the four knuckles are also used to lay out the actual skeleton.
knuckles = [0, 11, 19, 29, 39]


def spine_point(k):
    x, y1, z1, y2, z2, _, _ = rails[k]
    return V((x, (y1 + y2) / 2, (z1 + z2) / 2))


def tail():
    pivot = Part("tail_socket", "hips")
    pivot.lathe(
        [
            (66.6, 7, 4, "graphite"),
            (74.5, 13, 13, "graphite"),
            (81.5, 19, 20, "slate"),
            (84, 22, 23, "graphite"),
            (86, 25, 24, "cyan"),
            (87, 25, 24, "graphite"),
            (94, 27, 27, "lining"),
            (97.5, 27, 27, "graphite"),
        ],
        20,
        origin=(0, 0, 529),
        u=X,
        v=Z,
        w=Y,
        creases=(2, 4, 5, 7),
    )
    pivot.make()
    o = Part("tail", "tail_01")

    def p(row, t):
        x, y1, z1, y2, z2, width, g = row
        f = 0.5 + 0.5 * g * signpow(cos(t), 0.87)
        return (x + width * g * signpow(sin(t), 0.88), blend(y2, y1, f), blend(z2, z1, f))

    def plate(j, t):
        if j < 5:
            return ["graphite", "slate", "coral", "graphite", "lining"][j]
        if j < 7:
            return "graphite" if j == 5 else "slate"
        q = cos(t)
        if q < -0.36:
            return "energy"
        if q < -0.03:
            return "lining"
        if q < 0.10:
            return "ice"
        if j in (11, 19, 28) and q < 0.25:
            return "pearl"
        if j >= 36:
            return "pearl"
        return "porcelain"

    def skinning(j, row):
        for k in (1, 2, 3):
            f = (j - knuckles[k] + 4) / 8
            if f <= 0:
                return f"tail_{k:02d}"
            if f < 1:
                f = f * f * (3 - 2 * f)
                return {f"tail_{k:02d}": 1 - f, f"tail_{k + 1:02d}": f}
        return "tail_04"

    def split(j, t):
        k, i, v = panels[j]
        if i == 1 and cos(t) > 0.07:
            return "rim"
        if i == 2 and cos(t) > 0.09:
            return "pearl"
        return plate(k, t)

    panels = []
    for j, row in enumerate(rails):
        panels.append((j, 0, row))
        if detail and j in (11, 20, 29):
            for i, alpha, g in ((1, 0.13, 0.991), (2, 0.21, 0.991), (3, 0.32, 1)):
                ring = tuple(blend(x, y, alpha) for x, y in zip(row, rails[j + 1]))
                panels.append((j, i, (*ring[:-1], g)))
    o.loft(
        panels,
        36 if detail else 20,
        lambda row, t: p(row[2], t),
        split,
        weights=lambda j, row: skinning(row[0] + row[1] * 0.08, row[2]),
        creases=(1, 2, 4, 5, 7),
        caps=("graphite", "ice"),
    )
    o.make()


def sculpt():
    start()
    mask()
    for s, side in sides:
        lens(s, side)
        ear(s, side)
    if detail:
        features()
        coiffure()
    clothing()
    tail()
    bpy.context.view_layer.update()
    print("Editable faces:", sum(len(o.data.polygons) for o in root.children if o.type == "MESH"))


# %% enamel
def enamel():
    for mat in bpy.data.materials:
        if mat.get("finish"):
            paint(mat, mat["finish"])
    bpy.ops.object.select_all(action="DESELECT")
    for o in root.children:
        if o.type == "MESH":
            o.select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects[P + "body"]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=radians(55), island_margin=0.0015, area_weight=0.18, scale_to_bounds=True
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")


# %% rig
ARCHIVE = Path("/workspace/history/kiki_v1.blend")


def freeze_opening():
    assert not ARCHIVE.exists()
    shutil.copyfile(SCENE, ARCHIVE)


def expressions():
    for suffix in ("eye_l", "eye_r", "smile"):
        o = bpy.data.objects[P + suffix]
        o.shape_key_add(name="Basis")
        key = o.shape_key_add(name="Joy" if suffix == "smile" else "Blink")
        for v in key.data:
            x, y, z = v.co * 1000
            if suffix == "smile":
                h = z + 6 * (abs(x) / 19) ** 1.65 - 1.2
            else:
                # Bend the entire eyelid (including swept liner and glints)
                # into a crescent, preserving the curvature of the mask.
                h = 818 + 5.4 * (1 - ((abs(x) - 62) / 43) ** 2) + 0.095 * (z - 824)
            v.co = xyz((x, y + skin(x, h) - skin(x, z), h))


def bind():
    global rig
    expressions()
    data = bpy.data.armatures.new("Kiki • skeleton")
    rig = bpy.data.objects.new(P + "rig", data)
    parts.objects.link(rig)
    rig.parent = root
    data.display_type = "STICK"
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, a, b, parent=None, connected=False):
        e = data.edit_bones.new(name)
        e.head = xyz(a)
        e.tail = xyz(b)
        if parent:
            e.parent = data.edit_bones[parent]
            e.use_connect = connected

    bone("hips", (0, 0, 445), (0, 0, 525))
    bone("spine", (0, 0, 525), (0, 0, 592), "hips", True)
    bone("chest", (0, 0, 592), (0, 0, 669), "spine", True)
    bone("neck", (0, 0, 669), (0, -51, 716), "chest", True)
    bone("head", (0, -51, 716), (0, 0, 978), "neck", True)
    for s, side in sides:

        def limb(key, start, end, parent, connect=False):
            bone(
                key + "_" + side,
                start,
                end,
                parent if parent in ("chest", "head", "hips") else parent + "_" + side,
                connect,
            )

        a, d, u, v = arm_frame(s)
        limb("shoulder", (s * 18, 0, 648), a, "chest")
        limb("upper_arm", a, a + d * 165.5, "shoulder", True)
        limb("forearm", a + d * 165.5, a + d * 219.25, "upper_arm", True)
        limb("hand", a + d * 219.25, a + d * 290, "forearm", True)
        limb("thigh", (s * 74, 1, 448), (s * 88, 2, 286.5), "hips")
        limb("shin", (s * 88, 2, 286.5), (s * 92, 5, 106.25), "thigh", True)
        limb("foot", (s * 92, 5, 106.25), (s * 98, -93, 26), "shin", True)
        limb("ear", (s * 111, 6, 972), (s * 251, 24, 1200), "head")
    for j, (a, b) in enumerate(zip(knuckles, knuckles[1:]), 1):
        bone(
            f"tail_{j:02d}",
            spine_point(a),
            spine_point(b),
            "hips" if j == 1 else f"tail_{j - 1:02d}",
            j > 1,
        )
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in list(root.children):
        if o.type != "MESH":
            continue
        o.parent = rig
        mod = o.modifiers.new("Articulation", "ARMATURE")
        mod.object = rig
        for v in o.data.vertices:
            assert (
                abs(sum(g.weight for g in v.groups if o.vertex_groups[g.group].name in data.bones) - 1)
                < 1e-5
            )
    rig.animation_data_create()
    register("NEUTRAL", {})
    register(
        "TAIL_SWEEP",
        {"tail_02": (0, -4, 24), "tail_03": (2, 5, 9), "tail_04": (3, -4, -6), "head": (0, 0, -6)},
    )
    pose("NEUTRAL")


def pose(name):
    rig.animation_data.action = bpy.data.actions["POSE_" + name]
    sc.frame_set(1)
    bpy.context.view_layer.update()


def register(name, rotations):
    clip = bpy.data.actions.new("POSE_" + name)
    clip.use_fake_user = True
    rig.animation_data.action = clip
    for b in rig.pose.bones:
        r = b.bone.matrix_local.to_3x3()
        angles = rotations.get(b.name, (0, 0, 0))
        q = (
            Quaternion(arm_frame(1)[1], radians(angles)).to_matrix()
            if isinstance(angles, int)
            else Euler(tuple(map(radians, angles)), "XYZ").to_matrix()
        )
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = (
            (r.inverted() @ q @ r).to_quaternion() if b.name in rotations else Quaternion()
        )
        for frame in (1, 12):
            b.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=b.name)
    sc.frame_set(1)


# %% exhibition
def exhibition():
    base = Part("stand", None)

    def inlay(t):
        a = cos(t * 12)
        return "nickel" if a > 0.8 else "plinth"

    base.lathe(
        [
            (-51, 207, 207, "plinth"),
            (-49, 219, 219, "plinth"),
            (-46, 221, 221, "nickel"),
            (-43, 221, 221, "plinth"),
            (-41, 219, 219, "plinth"),
            (-39, 211, 211, "plinth"),
            (-33, 211, 211, "ribbon"),
            (-30, 211, 211, "plinth"),
            (-27, 216, 216, "plinth"),
            (-26, 228, 228, "plinth"),
            (-23, 231, 231, inlay),
            (-15, 231, 231, "plinth"),
            (-12, 228, 228, "nickel"),
            (-9, 226, 226, "plinth"),
            (-5, 221, 221, "plinth"),
            (-3, 213, 213, "plinth"),
            (-3, 206, 206, "ribbon"),
            (-3, 202, 202, "plinth"),
            (-3, 192, 192, "nickel"),
            (-1, 189, 189, "plinth"),
            (0, 185, 185, "plinth"),
        ],
        120,
        creases=(0, 2, 3, 5, 6, 7, 9, 10, 11, 13, 15, 18, 20),
    )
    base.make(collection("02   DISPLAY   /   Tide"))
    register(
        "HERO",
        {
            "forearm_l": 29,
            "upper_arm_l": (0, -83, -19),
            "upper_arm_r": (0, -9, 17),
            "head": (0, 3, 14),
            "tail_02": (10, -3, 25),
            "tail_03": (-7, 5, -14),
            "tail_04": (-8, 5, 3),
        },
    )
    pose("NEUTRAL")


# %% charge
def charge():
    for key in ("graphite", "slate", "lining"):
        sockets = finish(key).node_tree.nodes["Principled BSDF"].inputs
        sockets["Metallic"].default_value = 0.89
        sockets["Roughness"].default_value = {"graphite": 0.32, "slate": 0.26, "lining": 0.38}[key]
        next(sock for sock in sockets if sock.name.startswith("Anisotropic")).default_value = 0.34
    sockets = finish("energy").node_tree.nodes["Principled BSDF"].inputs
    sockets["Emission Color"].default_value = lin("16b1ff")
    sockets["Emission Strength"].default_value = 0.84


# %% review
# Non-adjacent triangle contacts and closed component containment, per pose.
def display_mesh():
    return next((o.name[len(P) :] for o in root.children if o.type == "MESH"), None)


def inspect_pose():
    support = display_mesh()
    graph = bpy.context.evaluated_depsgraph_get()
    meshes = {}
    counts = {}
    pairs = []
    for obj in sc.objects:
        if obj.type != "MESH" or not obj.name.startswith(P):
            continue
        name = obj.name[len(P) :]
        inst = obj.evaluated_get(graph)
        me = inst.to_mesh()
        me.calc_loop_triangles()
        vs = [inst.matrix_world @ v.co for v in me.vertices]
        faces = [tuple(f.vertices) for f in me.loop_triangles]
        counts[name] = len(me.polygons)
        tree = BVHTree.FromPolygons(vs, faces, all_triangles=True)
        adj = list(range(len(vs)))

        def group(i):
            while adj[i] != i:
                adj[i] = adj[adj[i]]
                i = adj[i]
            return i

        for f in faces:
            a, b, c = f
            adj[group(b)] = group(a)
            adj[group(c)] = group(a)
        roots = {group(i) for i in range(len(adj))}
        samples = {i: vs[i] for i in roots}
        bb = [(min(d), max(d)) for d in zip(*vs)]
        meshes[name] = tree, vs, faces, bb, samples
        hits = [(i, j) for i, j in tree.overlap(tree) if i < j and not set(faces[i]).intersection(faces[j])]
        if hits:
            pairs.append((name, name, len(hits), [faces[i] for h in hits[:3] for i in h]))
        inst.to_mesh_clear()
    for a, b in combinations(meshes, 2):
        t, v, f, box, samples = meshes[a]
        t2, v2, f2, box2, samples2 = meshes[b]
        if any(q < x or y < p for (p, q), (x, y) in zip(box, box2)):
            continue
        # Exact tangent contact between the flat base and a sole is intended.
        if support in (a, b) and any(k.startswith("shoe_") for k in (a, b)):
            lower, upper = (box, box2) if a == support else (box2, box)
            if abs(lower[2][1] - upper[2][0]) <= 1.0e-7:
                continue
        hit = t.overlap(t2)
        if hit:
            pairs.append((a, b, len(hit), [(f[i], f2[j]) for i, j in hit[:2]]))
            continue
        for shape, other, points, target, bounds in [(a, b, samples, t2, box2), (b, a, samples2, t, box)]:
            for k, point in points.items():
                if not all(lo < c < hi for c, (lo, hi) in zip(point, bounds)):
                    continue
                signs = []
                for r in [(1, 0.21, 0.36), (0.37, 1, -0.25), (-0.65, 0.23, 1)]:
                    ray = V(r).normalized()
                    x = point
                    n = 0
                    for _ in range(100):
                        h = target.ray_cast(x, ray)[0]
                        if h is None:
                            break
                        n += 1
                        x = h + ray * 1e-6
                    signs.append(n % 2)
                if sum(signs) >= 2:
                    pairs.append((shape, other, "nested", [k]))
    return dict(
        faces=sum(v for k, v in counts.items() if k != support),
        parts=counts,
        contacts=pairs,
        bounds_mm={k: [[round(1000 * x, 4) for x in pair] for pair in m[3]] for k, m in meshes.items()},
    )


def check_motion(steps=5):
    records = {}
    for action in sorted(bpy.data.actions.keys()):
        pose(action[5:])
        records[action] = inspect_pose()
        rotations = {b.name: b.rotation_quaternion.copy() for b in rig.pose.bones}
        rig.animation_data.action = None
        if action == "POSE_NEUTRAL":
            continue
        for q in range(1, steps):
            for b in rig.pose.bones:
                b.rotation_quaternion = Quaternion().slerp(rotations[b.name], q / steps)
            bpy.context.view_layer.update()
            records[action + f" {q}/{steps}"] = inspect_pose()
    pose("NEUTRAL")
    for i in range(1, steps + 1):
        for key in bpy.data.shape_keys:
            key.key_blocks[1].value = i / steps
        bpy.context.view_layer.update()
        records[f"EXPRESSION {i}/{steps}"] = inspect_pose()
    for key in bpy.data.shape_keys:
        key.key_blocks[1].value = 0
    bpy.context.view_layer.update()
    return records


def uv_audit():
    report = {}
    for o in root.children_recursive:
        if o.type != "MESH" or o.parent != rig:
            continue
        me = o.data
        me.calc_loop_triangles()
        uv = me.uv_layers.active.data
        areas = []
        for tri in me.loop_triangles:
            a, b, c = (uv[i].uv for i in tri.loops)
            areas.append(0.5 * abs((b - a).cross(c - a)))
        report[o.name] = dict(
            count=len(areas),
            min_area=min(areas),
            area=sum(areas),
            degenerate=sum(a < 1.0e-14 for a in areas),
        )
    return report


def certify(steps):
    records = check_motion(steps)
    hits = {k: v["contacts"] for k, v in records.items() if v["contacts"]}
    assert not hits, hits
    for v in records.values():
        dims = v["bounds_mm"]
        if display_mesh() in dims:
            assert all(
                abs(dims[display_mesh()][2][1] - dims["shoe_" + side][2][0]) < 0.0002 for _, side in sides
            )
    audit = uv_audit()
    assert not any(v["degenerate"] for v in audit.values())
    data = dict(
        poses={k: v for k, v in records.items() if " " not in k},
        samples=list(records),
        contacts=hits,
        uv=audit,
    )
    Path("/workspace/notes/clearance.json").write_text(json.dumps(data, indent=2))
    print(len(records), "pose and expression samples,", len(audit), "UV maps")


# %% studio
def look(o, pos, target):
    o.location = V(pos)
    o.rotation_euler = (V(target) - o.location).to_track_quat("-Z", "Y").to_euler()


def studio():
    col = collection("03   STUDIO   /   Dawn")
    world = sc.world = bpy.data.worlds.new("North • skylight")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.66, 0.79, 1, 1)
    bg.inputs["Strength"].default_value = 0.54
    # The sky is uniform. Let the BSDF sample it. Only the softboxes
    # need explicit sampling, the thin cyan trim receives indirect rays.
    world.cycles.sampling_method = "NONE"
    sc.cycles.light_sampling_threshold = 0
    sc.cycles.sample_clamp_indirect = 1.8
    sc.cycles.sample_clamp_direct = 4
    finish("energy").cycles.emission_sampling = "NONE"
    sc.render.engine = "CYCLES"
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.resolution_percentage = 100
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.cycles.samples = 96
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.015
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = -0.26
    camera = bpy.data.objects.new("Portrait • 85", bpy.data.cameras.new("Lens"))
    col.objects.link(camera)
    sc.camera = camera
    camera.data.lens = 85
    camera.data.clip_start = 2.0
    look(camera, (-1.53, -3.16, 1.04), (-0.065, 0.112, 0.593))
    for name, pos, size, height, power, colour in [
        ("Softbox • key", (-1.4, -1.86, 2.43), 1.36, 1.85, 103, (1, 0.88, 0.78)),
        ("Kick • arctic", (-0.66, 1.28, 1.86), 0.6, 1.48, 79, (0.52, 0.85, 1)),
        ("Strip • rose", (1.09, 0.84, 0.89), 0.35, 1.40, 37, (1, 0.65, 0.65)),
    ]:
        data = bpy.data.lights.new(name, "AREA")
        data.energy = power
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = height
        data.color = colour
        o = bpy.data.objects.new(name, data)
        col.objects.link(o)
        look(o, pos, (0, 0, 0.62))
        # Grazing cards reflect along the ceramic bevels.
        o.visible_diffuse = name.startswith("Softbox")

    # The paper cylinder is open above and below. Extend it well below
    # ground for orthographic rays that start below the plinth.
    n = 128
    vs = [(2.34 * cos(E * i / n), 2.34 * sin(E * i / n), z) for z in (-1.0, 5.0) for i in range(n)]
    fs = [(i, i + n, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    m = bpy.data.meshes.new("Paper sweep")
    m.from_pydata(vs, [], fs)
    for f in m.polygons:
        f.use_smooth = True
    wall = bpy.data.objects.new("Cyclorama", m)
    col.objects.link(wall)
    wall.visible_diffuse = wall.visible_shadow = wall.visible_glossy = False
    mat = bpy.data.materials.new("Paper • blue dusk")
    mat.use_nodes = True
    m.materials.append(mat)
    tree = mat.node_tree
    nodes = tree.nodes
    surface = nodes["Principled BSDF"]
    surface.inputs["Roughness"].default_value = 0.77
    surface.inputs["Specular IOR Level"].default_value = 0.0
    geo = nodes.new("ShaderNodeNewGeometry")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    limits = nodes.new("ShaderNodeMapRange")
    limits.inputs[1].default_value = -0.48
    limits.inputs[2].default_value = 1.42
    colour = nodes.new("ShaderNodeValToRGB")
    ramp = colour.color_ramp
    ramp.elements[0].color = lin("90b4cc")
    ramp.elements[1].color = lin("23314e")
    ramp.elements.new(0.46).color = lin("587ea7")
    for i, node in enumerate((colour, limits, sep, geo)):
        node.location = (-600 - 280 * i, 260)
    tree.links.new(geo.outputs["Position"], sep.inputs[0])
    tree.links.new(sep.outputs[2], limits.inputs[0])
    tree.links.new(limits.outputs[0], colour.inputs[0])
    tree.links.new(colour.outputs[0], surface.inputs[0])
    # A freestanding studio table. Its upper plane supports the display.
    profile = [(-521, 580), (-90, 580), (-67, 580), (-59, 579), (-53, 574), (-51, 565)]
    vs = [xyz((r * cos(E * i / n), r * sin(E * i / n), z)) for z, r in profile for i in range(n)]
    fs = [
        (j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
        for j in range(len(profile) - 1)
        for i in range(n)
    ]
    fs.extend((tuple(reversed(range(n))), tuple(range(len(vs) - n, len(vs)))))
    m = bpy.data.meshes.new("Studio table")
    m.from_pydata(vs, [], fs)
    for f in m.polygons:
        f.use_smooth = len(f.vertices) == 4
    col.objects.link(bpy.data.objects.new("Dais", m))
    mat = bpy.data.materials.new("Linen")
    mat.use_nodes = True
    bs = mat.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = lin("7996bc")
    bs.inputs["Roughness"].default_value = 0.74
    bs.inputs["Specular IOR Level"].default_value = 0.06
    m.materials.append(mat)


# %% handoff
def handover():
    import struct

    path = Path("/workspace/exports/kiki.glb")
    selected = [root, rig, *rig.children_recursive]
    meshes = sorted(o.name for o in selected if o.type == "MESH")
    bones = sorted(rig.data.bones.keys())
    actions = sorted(bpy.data.actions.keys())
    spec = dict(
        root=ROOT,
        glb="exports/kiki.glb",
        actions=actions,
        stand_included=False,
        credit="Tyson Tan",
        license="CC BY-SA 4.0",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
        source=root["reference"],
        changes=root["changes"] + " Overdrive circuit and brushed gunmetal joints.",
        title="Kiki • First Light",
        units="metres",
        character_meshes=meshes,
        bones=bones,
        expressions={"Blink": [P + "eye_l", P + "eye_r"], "Joy": [P + "smile"]},
    )
    bpy.ops.object.select_all(action="DESELECT")
    for o in selected:
        o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        use_selection=True,
        export_extras=True,
        export_copyright="Kiki by Tyson Tan. 3D adaptation CC BY-SA 4.0.",
        export_animation_mode="ACTIONS",
        export_force_sampling=True,
        export_morph=True,
        export_optimize_animation_size=False,
    )
    raw = path.read_bytes()
    magic, version, total, n, typ = struct.unpack_from("<4sIII4s", raw)
    assert (magic, version, total, typ) == (b"glTF", 2, len(raw), b"JSON")
    desc = json.loads(raw[20 : 20 + n])
    assert all("uri" not in b for b in desc["buffers"])
    assert all("uri" not in i for i in desc.get("images", []))
    assert sorted(a["name"] for a in desc["animations"]) == actions
    assert P + "stand" not in {node.get("name") for node in desc["nodes"]}
    assert not desc.get("cameras") and len(desc["skins"]) == 1
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    objects = bpy.context.scene.objects
    assert P + "stand" not in objects
    assert all(objects[k].type == "MESH" and objects[k].data.uv_layers.active for k in meshes)
    assert sorted(objects[P + "rig"].data.bones.keys()) == bones
    assert all(any(k in a.name for a in bpy.data.actions) for k in actions)
    assert all(
        key in objects[k].data.shape_keys.key_blocks
        for key, items in spec["expressions"].items()
        for k in items
    )
    bpy.ops.wm.open_mainfile(filepath=str(ARCHIVE))
    assert P + "stand" not in bpy.context.scene.objects and "POSE_HERO" not in bpy.data.actions
    assert bpy.data.objects[P + "rig"].animation_data.action.name == "POSE_NEUTRAL"
    for mat in bpy.data.materials:
        if not mat.get("finish"):
            continue
        inputs = mat.node_tree.nodes["Principled BSDF"].inputs
        assert inputs["Emission Strength"].default_value == 0
        assert inputs["Metallic"].default_value < 0.8
    path.with_name("kiki_spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n")
    print(
        "Reopened",
        len(meshes),
        "skinned meshes,",
        len(bones),
        "bones and",
        len(actions),
        "clips. Opening edition intact.",
    )
