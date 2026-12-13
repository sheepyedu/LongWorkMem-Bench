"""Folio • D01. Standalone Blender 4.2.5 script, units in millimetres until mesh creation.

Use publish.py to run the five successive work orders. For a quick local proof:
blender -b -t 8 --python-exit-code 1 -P build.py -- proof /tmp/folio 480
"""

from hashlib import sha256
import json
import math
import struct
import sys
import zlib
from math import cos, sin, pi, tau, exp, radians
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np

OP, DEST, *ARGS = sys.argv[sys.argv.index("--") + 1 :]
DEST = Path(DEST).resolve()
W = int(OP) if OP.isdigit() else 4
PROOF = OP == "proof"
for d in ("scene", "exports", "previews", "scratch", "notes"):
    (DEST / d).mkdir(parents=True, exist_ok=True)
FILE = DEST / "scene/scene.blend"
ROOT = "cat__root"
bpy.context.preferences.filepaths.save_version = 0


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def vec(p):
    return Vector(p) * 0.001


def link(c, name, data=None):
    obj = bpy.data.objects.new(name, data)
    c.objects.link(obj)
    return obj


def linear(code):
    return tuple(((b / 255 + 0.055) / 1.055) ** 2.4 if b > 10 else b / 3294.6 for b in bytes.fromhex(code)) + (
        1,
    )


def pigment(label, code, rough=0.62, metal=0):
    mat = bpy.data.materials.new(label)
    mat.use_nodes = True
    mat.diffuse_color = linear(code)
    tree = mat.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    return mat


def grid(w, h):
    return np.meshgrid((np.arange(w, dtype="f") + 0.5) / w, (np.arange(h, dtype="f") + 0.5) / h)


def wash(c, code, amount=1):
    """Glaze a design in sRGB before packing to a portable PNG."""
    rgb = np.array(list(bytes.fromhex(code)), dtype="f")
    return c + (rgb - c) * np.clip(np.asarray(amount, dtype="f"), 0, 1)[..., None]


def soft(x):
    t = np.clip(x, 0, 1)
    return t * t * (3 - 2 * t)


def gauss(t):
    return np.exp(-t * t)


def ellipse(x, y, a, b, blur=0.04):
    return soft((1 + blur - np.hypot(x / a, y / b)) / (2 * blur))


def spark(x, y, a, b):
    return soft((1.06 - np.sqrt(abs(x / a)) - np.sqrt(abs(y / b))) * 9)


def pack(mat, rgb):
    height, width, _ = rgb.shape
    assert np.isfinite(rgb).all()

    def block(tag, b):
        return struct.pack(">I", len(b)) + tag + b + struct.pack(">I", zlib.crc32(tag + b))

    data = b"".join(b"\0" + r.tobytes() for r in np.clip(rgb[::-1] + 0.5, 0, 255).astype("uint8"))
    path = DEST / "scratch" / (mat.name + ".png")
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + block(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + block(b"IDAT", zlib.compress(data, 7))
        + block(b"IEND", b"")
    )
    im = bpy.data.images.load(str(path))
    im.pack()
    im.filepath = "//pigments/" + path.name
    path.unlink()
    tree = mat.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.location = (-520, 370)
    tex.image = im
    # glTF has no separate fallback RGB for a fully textured slot. Keep
    # Blender's factory fallback consistent across export/import. The packed
    # image is the source of truth, verified by digest again during delivery.
    fresh = tree.nodes.new("ShaderNodeBsdfPrincipled")
    tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = fresh.inputs["Base Color"].default_value
    tree.nodes.remove(fresh)
    tree.links.new(tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])


def sculpt(role, rings, material, joint, *, ends=None, uv=None, cycle=False):
    """Loft ordered sections, close the poles, unwrap the seam in loop space."""
    m, n = len(rings), len(rings[0])
    verts = [v for row in rings for v in row]
    faces = []
    coords = []

    def point(i, j):
        if i == -1:
            return m * n
        if i == m and not cycle:
            return m * n + 1
        return (i % m) * n + j % n

    if not cycle:
        verts.extend(ends)
    for i in range(0 if cycle else -1, m):
        for j in range(n):
            strip = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            if i < 0:
                strip.pop(1)
            if i == m - 1 and not cycle:
                strip.pop(3)
            faces.append([point(a, b) for a, b in strip])

            def mapping(a, b):
                if not cycle and a in {-1, m}:
                    b = j + 0.5
                u, v = b / n, (a / m if cycle else (a + 1) / (m + 1))
                return uv(u, v, a, i, verts[point(a, int(b))]) if uv else (u, v)

            coords.extend(mapping(a, b) for a, b in strip)
    mesh = bpy.data.meshes.new(role + " | sections")
    mesh.from_pydata([vec(v) for v in verts], [], faces)
    mesh.materials.append(material)
    layer = mesh.uv_layers.new(name="Coat")
    layer.uv.foreach_set("vector", np.array(coords, dtype="f").ravel())
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    for face in mesh.polygons:
        face.use_smooth = False
    obj = link(parts, ROOT + "__" + role, mesh)
    obj.parent = root
    obj["driver_joint"] = joint
    return obj


def lathe(role, profile, n, material, joint, warp=None, offset=0):
    # Section entries are height, fore/aft centre, half-width, half-depth.
    rings = []
    for z, y, w, d in profile[1:-1]:
        row = []
        for j in range(n):
            a = tau * (j / n - 0.5)
            x = offset + w * sin(a)
            p = y - d * cos(a)
            row.append(warp(x, p, z, a) if warp else (x, p, z))
        rings.append(row)
    ends = [(offset, y, z) for z, y, *_ in (profile[0], profile[-1])]
    return sculpt(role, rings, material, joint, ends=ends)


def surface(x, z):
    # Match the base sections so bezels trace the curved cheeks in profile.
    y, w, d = (float(np.interp(z, [r[0] for r in SKULL], [r[k] for r in SKULL])) for k in (1, 2, 3))
    a = math.asin(max(-1, min(1, x / w)))
    return face(x, y - d * cos(a), z, a)[1]


# Chestnut-and-ivory coat. The cheeks swell below the eye line and narrow
# sharply at the chin. Values are (z, centre y, transverse and sagittal radii).
SKULL = [
    (321, -126, 0, 0),
    (327, -110, 78, 79),
    (343, -115, 126, 117),
    (366, -114, 159, 135),
    (390, -111, 180, 146),
    (410, -107, 192, 146),
    (439, -100, 196, 145),
    (469, -97, 193, 141),
    (502, -92, 181, 132),
    (530, -89, 156, 117),
    (551, -88, 126, 97),
    (566, -89, 93, 76),
    (576, -90, 61, 47),
    (580, -90, 30, 25),
    (582, -90, 0, 0),
]


def face(x, y, z, a):
    if abs(a) > pi / 2:
        return x, y, z

    def pad(dx, dz, w, h):
        return exp(-(((abs(x) - dx) / w) ** 2) - ((z - dz) / h) ** 2)

    d = (
        16 * pad(38, 393, 38, 27)
        + 11 * pad(0, 408, 22, 26)
        + 5 * pad(109, 403, 46, 29)
        - 4 * pad(76, 451, 41, 35)
    )
    return x, y - d * cos(a), z


def face_paint():
    u, v = grid(1536, 640)
    z, _, w, _ = (np.interp(v, np.linspace(0, 1, len(SKULL)), c).astype("f") for c in zip(*SKULL))
    a = tau * (u - 0.5)
    x = w * np.sin(a)
    t = abs(x)
    f = soft((1.68 - abs(a)) * 4)
    c = wash(0, "d27130", u * 0 + 1)
    c = wash(c, "ffa845", gauss(a / 1.9) * 0.85)
    c = wash(c, "a94422", soft((z - 478) / 111) * 0.66)
    # Three tapered tabby strokes below the crown.
    for start, end, width in [(0, 502, 12), (39, 515, 14), (82, 535, 10)]:
        y = soft((z - end) / 54)
        mask = soft((width * np.sqrt(y) - abs(t - start * (1.23 - y * 0.49))) * 1.3)
        c = wash(c, "79321f", mask * f * soft((z - end) / 3))
    for base, wide in [(467, 9), (429, 13), (397, 8)]:
        tick = z - base - 17 * np.sin(2 * abs(a) - 2)
        c = wash(
            c,
            "923820",
            soft((wide * soft((abs(a) - 0.79) / 0.83) - abs(tick)) * 1.65)
            * soft((abs(a) - 0.88) * 7)
            * soft((2.21 - abs(a) - 0.15 * np.sin((z - 383) / 37)) * 3.6),
        )
    for n in (0, 1, 2):
        tick = abs(a) - (2.32 + n * 0.314)
        c = wash(
            c,
            "8c3923",
            soft((0.113 - abs(tick + 0.056 * np.sin((z - 430) / 23))) * 71)
            * soft((z - 419 - 15 * n) / 66)
            * soft((570 - z) / 42),
        )
    white = 411 + 63 * gauss(x / 34) + 13 * gauss((t - 56) / 50) - 25 * (t / 163) ** 2
    chest = soft((white - z) * 1.25) * f + soft((365 - z) / 22)
    c = wash(c, "ffe8bb", chest)
    c = wash(c, "fff3da", f * gauss(x / 86) * gauss((z - 384) / 55))
    for X, Z, r in [(38, 399, 1.8), (49, 397, 1.75), (45, 391, 1.45), (56, 393, 1.55)]:
        c = wash(c, "9a5634", ellipse(t - X, z - Z, r, r, 0.37) * f)
    smile = 390 - 8 * np.sin(np.clip(t / 44, 0, 1) * pi).clip(0, 1) ** 0.73
    smile -= 1.5 * (t / 44)
    lines = gauss((z - smile) / 1.95) * soft((44 - t) / 7)
    c = wash(c, "512329", np.maximum(lines, gauss(x / 1.65) * soft((z - 388) / 3) * soft((405 - z) / 3)) * f)
    c = wash(c, "e39174", gauss((z - 374) / 4) * gauss(x / 17) * f)
    c = wash(c, "ff7558", gauss((t - 128) / 28) * gauss((z - 414) / 14) * f * 0.87)
    c = wash(c, "ffdf91", ellipse(t - 82, z - 505 + abs(t - 82) * 0.06, 16, 5, 0.2) * f)
    for i in range(3):
        c = wash(
            c,
            "753925",
            gauss((z - (410 - i * 9) + (abs(a) - 0.9) * (10 * i - 6)) / 1.4)
            * soft((abs(a) - 0.82) * 14)
            * soft((1.24 - abs(a)) * 9)
            * 0.74,
        )
    return c


def jewel(s):
    u, v = grid(512, 512)
    x = (u - 0.4) / 0.382
    z = (v - 0.5) / 0.48
    r = np.hypot(x, z)
    c = wash(0, "542420", r * 0 + 1)
    c = wash(c, "ffcc72", soft((0.972 - r - 0.039 * z) * 65))
    c = wash(c, "191922", soft((0.91 - r + 0.072 * z) * 45))
    pupil = np.hypot((x + 0.064) / 0.585, (z - 0.022) / 0.69)
    radius = np.hypot(x + 0.052, z + 0.01)
    angle = np.arctan2(z + 0.01, x + 0.052)
    c = wash(c, "158476", soft((0.83 - radius) * 41))
    c = wash(c, "84db86", soft((0.33 - z) * 1.04))
    rays = 0.42 + 0.24 * np.sin(44 * angle) + 0.12 * np.sin(75 * angle + radius * 9)
    c = wash(c, "d4f684", gauss((radius - 0.71) / 0.154) * rays)
    c = wash(c, "ffcf53", gauss((pupil - 1.05) / 0.12))
    c = wash(c, "23172a", soft((z + 0.08) * 1.7) * 0.84)
    c = wash(c, "141121", soft((1.014 - pupil) * 42))
    c = wash(c, "53404b", ellipse(x + 0.04, z - 0.38, 0.69, 0.39, 0.1) * 0.58)
    c = wash(
        c,
        "fffdeb",
        ellipse(x + 0.26 * s + 0.065, z - 0.35, 0.154, 0.163)
        + ellipse(x + 0.47 * s + 0.05, z - 0.17, 0.052, 0.057),
    )
    c = wash(
        c,
        "fffda5",
        spark(x - 0.315 * s, z + 0.43, 0.1, 0.119) + ellipse(x - 0.199 * s, z + 0.56, 0.04, 0.04, 0.18),
    )
    c = wash(c, "301b25", soft((r - 0.91 - 0.022 * z) * 50))
    return c


def eye(s, side, mat):
    n = 16
    # Convex sixteen-sided eye with a dark return behind the eyelid.
    profile = [(0.48, 15), (0.843, 10), (1.0, 5), (0.987, -10)]

    def pt(f, a, d):
        q = 46 * f * cos(a)
        z = 451 + 44 * f * sin(a) + q * 0.057
        x = 81 + q
        return (s * x, surface(x, z) - d, z)

    rings = [[pt(f, j * tau / n, d) for j in range(n)] for f, d in profile]

    def uv(u, v, a, i, p):
        f = profile[a][0] if 0 <= a < len(profile) else 0
        if i >= 2:
            if a == 2:
                f = 1
            elif a == 3:
                f = 0.68
            return 0.897 + 0.087 * f * cos(u * tau), 0.5 + 0.46 * f * sin(u * tau)
        return 0.4 + 0.382 * f * cos(u * tau), 0.5 + 0.48 * f * sin(u * tau)

    sculpt("eye_" + side, rings, mat, "head", ends=(pt(0, 0, 17), pt(0, 0, -27)), uv=uv)


def ear(s, side, mat):
    # A closed folded pinna: from buried heel up to a broad crest,
    # then forward and down over the temple. Width contracts at the tip.
    path = [
        (129, -44, 515, 43, 23),
        (143, -65, 541, 57, 27),
        (151, -101, 553, 62, 27),
        (155, -134, 545, 58, 22),
        (157, -161, 527, 48, 18),
        (159, -181, 500, 32, 13),
        (160, -192, 483, 15, 9),
    ]
    rings = []
    for i, (x, y, z, w, r) in enumerate(path):
        p = path[max(0, i - 1)]
        q = path[min(i + 1, len(path) - 1)]
        ny, nz = q[2] - p[2], p[1] - q[1]
        length = math.hypot(ny, nz)
        row = []
        for j in range(10):
            a = tau * (j / 10 - 0.5)
            k = w * sin(a)
            row.append(
                (s * (x + k), y + r * cos(a) * ny / length + k * 0.27, z + r * cos(a) * nz / length - k * 0.22)
            )
        rings.append(row)
    sculpt("ear_" + side, rings, mat, "ear." + side, ends=((s * 117, -48, 487), (s * 160, -198, 473)))


def ear_paint():
    u, v = grid(384, 384)
    a = tau * (u - 0.5)
    c = wash(0, "b35226", v * 0 + 1)
    c = wash(c, "6e3021", soft((v - 0.41) * 3.3))
    c = wash(c, "f69749", gauss((v - 0.49) / 0.21) * gauss(a / 1.1) * 0.92)
    c = wash(c, "ffbd68", gauss((v - 0.29) / 0.028) * gauss(a / 1.1) * 0.59)
    c = wash(c, "763321", gauss((v - 0.37) / 0.048) * gauss((a + 0.28) / 1.1) * 0.72)
    c = wash(c, "a84929", soft((abs(a) - 1.27) * 5) * soft((v - 0.6) * 6))
    return c


def nose(mat):
    def pt(f, j, y):
        a = tau * j / 8
        return (18 * f * cos(a), y, 405 + 11 * f * sin(a) + 5 * f * abs(cos(a)))

    rings = [[pt(f, j, y) for j in range(8)] for f, y in [(0.75, -279), (1, -273), (0.88, -257)]]
    sculpt("nose", rings, mat, "head", ends=((0, -281, 405), (0, -246, 405)))


def nose_paint():
    u, v = grid(192, 128)
    c = wash(0, "983f36", v * 0 + 1)
    c = wash(c, "e48163", gauss((u - 0.25) / 0.28))
    c = wash(
        c,
        "4c2529",
        ellipse((u + 0.07) % 1 - 0.08, v - 0.31, 0.072, 0.082, 0.17)
        + ellipse(u - 0.49, v - 0.31, 0.072, 0.082, 0.17),
    )
    return c


def markings(kind):
    u, v = grid(512, 512)
    a = (u - 0.5) * tau
    if kind == "tail":
        c = wash(0, "df7623", u * 0 + 1)
        for start in (0.11, 0.264, 0.43, 0.596, 0.762):
            c = wash(c, "80331e", soft((0.051 - abs(v - start - 0.011 * np.cos(a * 2))) * 180))
        c = wash(c, "ffeac6", soft((v - 0.834) * 157))
        return c
    c = wash(0, "fff0ce", v * 0 + 1)
    c = wash(c, "e9b270", gauss((v - 0.064) / 0.21))
    for d in [-0.47, 0.47]:
        c = wash(c, "9e5a3c", gauss((a - d) / 0.081) * gauss((v - 0.404) / 0.249))
    return c


def torso(profile, mat):
    """A single quilt of quads. Open four slots and grow limbs from their rims.

    Work in a half-frame on each side so that rings can be matched by angle
    rather than proximity. Keep a separate strip for each limb in the coat UV.
    """
    verts = []
    faces = []
    uvs = []

    def row(points):
        first = len(verts)
        verts.extend(map(Vector, points))
        return list(range(first, len(verts)))

    def patch(rings, slot, skip=None):
        n = max(map(len, rings))
        for i, (r, s) in enumerate(zip(rings, rings[1:])):
            for j in range(n):
                if skip and skip(i, j):
                    continue
                face = []
                uv = []
                for k, corner in ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)):
                    ring = rings[k]
                    idx = ring[corner % len(ring)]
                    if idx in face:
                        continue
                    face.append(idx)
                    u = ((j + 0.5) if len(ring) == 1 else corner) / n
                    v = k / (len(rings) - 1)
                    uv.append((0.01 + u * 0.98, (slot + 0.064 + 0.872 * v) / 5))
                faces.append(face)
                uvs.extend(uv)

    core = [
        row(
            [
                (w * sin(tau * (j / 16 - 0.5)), y - d * cos(tau * (j / 16 - 0.5)), z)
                for j in range(16 if w else 1)
            ]
        )
        for z, y, w, d in profile
    ]

    def slot(i, j):
        k = j - 8 if j >= 8 else 7 - j
        return (1 <= k < 3 and 4 <= i < 7) or (4 <= k < 7 and 1 <= i < 5)

    patch(core, 0, slot)

    def hole(sign, a, b, h, k):
        path = (
            [(j, h) for j in range(a, b)]
            + [(b, i) for i in range(h, k)]
            + [(j, k) for j in range(b, a, -1)]
            + [(a, i) for i in range(k, h, -1)]
        )
        return [core[i][8 + sign * j] for j, i in path]

    relax = {}
    for side, s in enumerate([1, -1]):
        rim = hole(s, 1, 3, 4, 7)
        band = [rim]
        relax.update({p: 0.64 for p in rim})
        n = len(rim)
        # Lower edge turns under the elbow, upper edge over the shoulder.
        for k, (z, x, y, w, d, tilt, bank) in enumerate(
            [
                (178, 60, -101, 45, 44, 44, 17),
                (140, 58, -109, 40, 38, 24, 11),
                (96, 53, -114, 34, 34, 6, 3),
                (56, 48, -117, 31, 31, 0, 0),
                (29, 46, -119, 28, 27, 0, 0),
            ]
        ):
            loop = []
            for j in range(n):
                a = tau * (j - 1) / n
                loop.append((s * (x + w * sin(a)), y + d * cos(a), z - tilt * cos(a) + bank * sin(a)))
            band.append(row(loop))
            if k < 3:
                relax.update({p: [0.64, 0.40, 0.18][k] for p in band[-1]})
        band.append(row([(s * 46, -119, 18)]))
        patch(band, 1 + side)
        rim = hole(s, 4, 7, 1, 5)
        band = [rim]
        relax.update({p: 0.53 for p in rim})
        n = len(rim)
        for k, (x, y, z, d, h) in enumerate(
            [
                (103, 68, 103, 93, 97),
                (127, 68, 97, 104, 98),
                (157, 65, 88, 85, 84),
                (177, 62, 79, 49, 48),
            ]
        ):
            loop = []
            for j in range(n):
                a = tau * (j - 1.5) / n
                loop.append((s * (x + 6 * cos(a)), y + d * sin(a), z - h * cos(a)))
            band.append(row(loop))
            if k < 2:
                relax.update({p: [0.64, 0.35][k] for p in band[-1]})
        band.append(row([(s * 184, 62, 85)]))
        patch(band, 3 + side)
    for i in range(1, 8):
        for j in range(16):
            relax.setdefault(core[i][j], 0.48 if i < 5 else 0.235)
    adjacent = {i: set() for i in relax}
    for f in faces:
        for i, j in zip(f, f[1:] + f[:1]):
            if i in relax:
                adjacent[i].add(j)
            if j in relax:
                adjacent[j].add(i)
    for _ in range(4):
        new = verts.copy()
        for i, w in relax.items():
            near = adjacent[i]
            if not near:
                continue
            mean = sum((verts[j] for j in near), Vector()) / len(near)
            new[i] = verts[i].lerp(mean, w)
        verts = new
    # A seated cat rests its haunches and belly on the same plane as the paws.
    for p in verts:
        if p.y > 0 and p.z < 46:
            p.z = max(0.0, (p.z - 13) * 46 / 33)
    mesh = bpy.data.meshes.new("Slab • breast, shoulders and folded legs")
    mesh.from_pydata([vec(v) for v in verts], [], faces)
    mesh.materials.append(mat)
    layer = mesh.uv_layers.new(name="Coat")
    layer.uv.foreach_set("vector", np.array(uvs, dtype="f").ravel())
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert bm.calc_volume(signed=True) > 0
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    for f in mesh.polygons:
        f.use_smooth = False
    obj = link(parts, ROOT + "__body", mesh)
    obj.parent = root
    obj["driver_joint"] = "spine"


def coat_map(obj):
    """Rasterize the continuous body pattern across all five UV islands."""
    mesh = obj.data
    layer = mesh.uv_layers.active
    w, h = 512, 1024
    xyz = np.zeros((h, w, 3), dtype="f")
    done = np.zeros((h, w), dtype=bool)
    for tri in mesh.loop_triangles:
        p, q, r = [np.array(layer.uv[i].vector) * (w, h) - 0.5 for i in tri.loops]
        a, b, c = [np.asarray(mesh.vertices[i].co) * 1000 for i in tri.vertices]
        x0, y0 = np.floor(np.minimum(np.minimum(p, q), r)).astype(int)
        x1, y1 = np.ceil(np.maximum(np.maximum(p, q), r)).astype(int)
        yy, xx = np.mgrid[y0 : y1 + 1, x0 : x1 + 1]
        s, t = np.linalg.inv(np.stack((q - p, r - p)).T) @ np.stack((xx.ravel() - p[0], yy.ravel() - p[1]))
        yes = (s >= -1e-5) & (t >= -1e-5) & (s + t <= 1.00001)
        i, j = yy.ravel()[yes], xx.ravel()[yes]
        done[i, j] = True
        xyz[i, j] = a + s[yes, None] * (b - a) + t[yes, None] * (c - a)
    # Pad the islands for the exported sampler's mip chain.
    for _ in range(9):
        for axis in range(2):
            for delta in (-1, 1):
                use = (~done) & np.roll(done, delta, axis)
                i, j = np.nonzero(use)
                xyz[i, j] = xyz[i - delta * (axis == 0), j - delta * (axis == 1)]
                done[use] = True
    x, y, z = xyz.transpose(2, 0, 1)
    t = abs(x)
    c = wash(0, "eb8836", x * 0 + 1)
    c = wash(c, "ac4427", soft((y + 43) / 215) * 0.67)
    # Rib markings taper to a point. Cream throat and little socks.
    for i in range(4):
        line = -28 + i * 44 - (z - 190) * 0.21 + 6 * np.cos(z / 21 + i)
        k = soft((z - 128 - 7 * i) / 90)
        c = wash(c, "8b3419", soft((14 * k - abs(y - line)) * 0.77) * soft((t - 22) / 46))
    for i in (0, 1, 2):
        line = i * 45 + 29 + 8 * np.sin(z / 35) - 0.49 * (z - 87)
        c = wash(c, "873523", soft((9 - abs(y - line)) * 0.8) * soft((t - 127) / 29) * soft((z - 48) / 56))
    for z0 in (83, 110, 139):
        c = wash(
            c,
            "9d3a1c",
            soft((6 - abs(z - z0 + 4 * np.sin(y / 19))) * 1.5) * soft((-y - 73) / 36) * soft((t - 43) / 28),
        )
    bib = soft((70 - t - ((z - 204) / 15) ** 2 + 4 * np.cos(z / 17)) * 1.4)
    c = wash(c, "ffeec5", np.maximum(bib * soft((-y - 39) / 39), soft((43 - t) * 0.23) * soft((24 - y) / 60)))
    c = wash(c, "fff2d6", soft((52 - z + 5 * np.sin(x / 23)) * 1.1) * soft((-y - 37) / 24))
    return c


def paw(s, side, front, mat):
    x, y = (46, -133) if front else (117, -25)
    p = [
        (0, y, 0, 0),
        (0, y, 30, 34),
        (12, y, 40, 47),
        (28, y, 38, 43),
        (41, y + 9, 24, 33),
        (44, y + 15, 0, 0),
    ]
    lathe(
        ("paw_f" if front else "paw_b") + side, p, 10, mat, ("hand." if front else "foot.") + side, offset=x * s
    )


TAIL = [
    (0, 125, 90, 0),
    (3, 151, 86, 28),
    (15, 183, 78, 34),
    (44, 214, 68, 38),
    (89, 229, 59, 41),
    (135, 229, 53, 43),
    (180, 213, 48, 44),
    (217, 184, 47, 45),
    (243, 145, 47, 45),
    (258, 97, 47, 45),
    (264, 46, 48, 46),
    (265, -5, 49, 46),
    (260, -54, 50, 46),
    (250, -101, 51, 46),
    (231, -145, 51, 46),
    (208, -180, 52, 46),
    (181, -208, 54, 45),
    (150, -227, 58, 44),
    (118, -237, 66, 40),
    (92, -238, 76, 34),
    (73, -234, 87, 21),
    (63, -232, 94, 0),
]


def tail(mat):
    rings = []
    axis = Vector((0, 0, 1))
    for k, (*point, r) in enumerate(TAIL[1:-1], 1):
        tangent = (Vector(TAIL[k + 1][:3]) - Vector(TAIL[k - 1][:3])).normalized()
        other = tangent.cross(axis).normalized()
        axis = other.cross(tangent).normalized()
        rings.append(
            [Vector(point) + r * (axis * cos(tau * j / 8) + other * sin(tau * j / 8)) for j in range(8)]
        )
    sculpt("tail", rings, mat, "tail", ends=(TAIL[0][:3], TAIL[-1][:3]))


def anatomy():
    global parts, root
    parts = collection("01 • Folio")
    root = link(parts, ROOT)
    root.empty_display_size = 0.03
    white = pigment("Pasteboard", "fff2de")
    profile = [
        (0, 82, 0, 0),
        (0, 83, 65, 70),
        (45, 79, 90, 101),
        (82, 65, 104, 106),
        (120, 42, 111, 125),
        (165, 12, 112, 141),
        (204, -18, 106, 134),
        (239, -42, 100, 116),
        (258, -61, 94, 97),
        (278, -75, 86, 83),
        (294, -79, 79, 77),
        (305, -79, 78, 75),
        (310, -79, 0, 0),
    ]
    torso(profile, white)
    lathe(
        "neck", [(295, -79, 0, 0), (303, -79, 81, 80), (343, -83, 86, 86), (368, -90, 0, 0)], 12, white, "neck"
    )
    lathe("head", SKULL, 20, white, "head", face)
    for s, side in [(1, "l"), (-1, "r")]:
        ear(s, side, white)
        paw(s, side, True, white)
        paw(s, side, False, white)
    tail(white)


def refine():
    global parts, root
    root = bpy.data.objects[ROOT]
    parts = root.users_collection[0]

    def replace(role, mat):
        bpy.data.objects[ROOT + "__" + role].data.materials[0] = mat

    replace("body", pigment("01 Marmalade", "ed853d"))
    replace("head", pigment("02 Chestnut", "f8984c"))
    replace("neck", pigment("Ruff", "ffe5b9"))
    replace("tail", pigment("09 Quill", "bd5821"))
    ear_mat = pigment("03 Cinnamon", "b7592b")
    toes = pigment("08 Socks", "ffe9c8")
    for s, side in [(1, "l"), (-1, "r")]:
        replace("ear_" + side, ear_mat)
        replace("paw_f" + side, toes)
        replace("paw_b" + side, toes)
        eye(s, side, pigment("05 Jade L" if s == 1 else "06 Jade R", "197375", 0.31))
    nose(pigment("04 Rosehip", "ac5659", 0.39))
    jewelry()


def jewelry():
    metal = pigment("Atelier copper", "c68256", 0.275, 0.83)
    enamel = pigment("10 Champlevé", "15545d", 0.265, 0.68)
    chime = pigment("11 Cast bell", "ebb36e", 0.245, 0.81)
    band = [(87, 289), (96, 289), (96, 316), (87, 316)]
    n = 16
    rings = [
        [(r * sin(tau * (j / n - 0.5)), -79 - r * cos(tau * (j / n - 0.5)), z) for j in range(n)]
        for r, z in band
    ]
    ribbon = sculpt("collar", rings, metal, "neck", cycle=True)
    ribbon.data.materials.append(enamel)
    for face in ribbon.data.polygons:
        if n <= face.index < 2 * n:
            face.material_index = 1
    # Two interlocked bails. The first is soldered to the front of the ribbon.
    for name, center, R, r in [("loop", (0, -178, 288), 9, 2.15), ("eyelet", (0, -181, 278), 9, 2.1)]:

        def point(a, b):
            x, y, z = center
            q = (R + r * cos(b)) * cos(a)
            p = r * sin(b)
            if name == "loop":
                q, p = p, q
            else:
                y -= 0.31 * R * (1 - sin(a))
            return (x + q, y + p, z + (R + r * cos(b)) * sin(a))

        sculpt(
            name,
            [[point(tau * j / 8, tau * i / 4) for j in range(8)] for i in range(4)],
            metal,
            "neck",
            cycle=True,
        )
    profile = [(224, 0), (228, 15), (241, 23), (243, 25), (248, 25), (250, 23), (266, 18), (274, 0)]
    lathe("bell", [(z, -192 + max(0, z - 250) * 0.27, r, r) for z, r in profile], 12, chime, "neck")


def goldleaf(bell=False):
    u, v = grid(1536, 384)
    c = wash(0, "db8550", u * 0 + 1)
    if bell:
        c = wash(c, "ffbd63", v * 0 + 1)
        c = wash(c, "ae5938", gauss((v - 0.325) / 0.067))
        c = wash(c, "ffde90", gauss((v - 0.49) / 0.08))
        x = (u + 0.25) % 0.5 - 0.25
        c = wash(
            c,
            "3f1820",
            soft((0.183 - v) * 101) * soft((0.016 - abs(x)) * 320) + ellipse(x, v - 0.183, 0.038, 0.069, 0.08),
        )
        # Open book mark repeated on the back of the bell.
        t = abs(x)
        y = v - 0.734 + 0.031 * np.cos(t * 36)
        c = wash(c, "0d4a40", soft((0.078 - abs(y)) * 172) * soft((0.086 - t) * 344))
        c = wash(
            c,
            "ffe0a5",
            soft((0.047 - abs(y - 0.011)) * 172) * soft((0.069 - t) * 344) * soft((t - 0.007) * 344),
        )
    else:
        a = (u * 16 + 0.5) % 1 - 0.5
        b = (v - 0.375) * 8
        c = wash(c, "ffcf80", soft((0.917 - abs(b)) * 31))
        c = wash(c, "0f443f", soft((0.772 - abs(b)) * 40))
        c = wash(c, "348b6f", gauss(b / 0.51) * 0.78)
        c = wash(c, "ffcf7c", spark(a, b, 0.248, 0.7) + ellipse(abs(a) - 0.49, b, 0.064, 0.12, 0.13))
        c = wash(c, "e86739", ellipse(a, b, 0.048, 0.088, 0.15))
    return c


def glaze():
    mats = bpy.data.materials
    for m in list(mats):
        tag = m.name[:2]
        if tag == "01":
            pack(m, coat_map(bpy.data.objects[ROOT + "__body"]))
        elif tag == "02":
            pack(m, face_paint())
        elif tag == "03":
            pack(m, ear_paint())
        elif tag == "04":
            pack(m, nose_paint())
        elif tag in ("05", "06"):
            pack(m, jewel(1 if tag == "05" else -1))
        elif tag in ("08", "09"):
            pack(m, markings({"08": "pedal", "09": "tail"}[tag]))
        elif tag in ("10", "11"):
            pack(m, goldleaf(tag == "11"))


def aim(obj, position, at):
    obj.location = vec(position)
    obj.rotation_euler = (vec(at) - obj.location).to_track_quat("-Z", "Y").to_euler()


def studio():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.seed = 17217
    scene.cycles.use_denoising = True
    scene.cycles.samples = 48
    scene.cycles.max_bounces = 6
    scene.cycles.adaptive_threshold = 0.022
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("Cloud")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = linear("dedcee")
    bg.inputs["Strength"].default_value = 0.19
    scene.world = world
    cameras = collection("03 • Lenses")
    lights = collection("04 • Softboxes")
    camera = link(cameras, "Orbit", bpy.data.cameras.new("90 mm"))
    scene.camera = camera

    def light(name, position, at, energy, size, color, shape="DISK"):
        light_data = bpy.data.lights.new(name, "AREA")
        light_data.shape = shape
        light_data.energy = energy
        light_data.color = linear(color)[:3]
        light_data.size = size * 0.001
        if shape == "RECTANGLE":
            light_data.size_y = 0.88
        aim(link(lights, name, light_data), position, at)

    light("Apricot key", (-640, -765, 1140), (0, -75, 345), 23, 760, "ffe7d3")
    light("Silk", (740, -460, 640), (0, -50, 312), 6.2, 450, "d6efff", "RECTANGLE")
    light("Halo", (310, 535, 970), (0, 0, 349), 24, 510, "ffe3be")
    light("Edge", (-674, 345, 532), (0, 0, 326), 10, 310, "b6e5ff", "RECTANGLE")
    collection("02 • Gallery")
    stage()
    view(0)


def stage():
    """A floor inlaid with two narrow lines of brass, level with the paws."""
    gallery = bpy.data.collections["02 • Gallery"]
    mat = pigment("Slate | reading room", "294952", 0.74)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.000015))
    obj = bpy.context.object
    obj.name = "Infinite sweep"
    obj.users_collection[0].objects.unlink(obj)
    gallery.objects.link(obj)
    obj.data.materials.append(mat)
    brass = pigment("Inlay | burnished brass", "edb36e", 0.32, 0.78)
    for j, r in enumerate([316, 325]):
        mesh = bpy.data.meshes.new("Reading circle")
        verts = []
        faces = []
        for i in range(144):
            a = tau * i / 144
            for k in (r, r + [1.0, 2.6][j]):
                verts.append(vec((8 + k * cos(a), -14 + k * sin(a), -0.01)))
            faces.append((2 * i, 2 * i + 1, (2 * i + 3) % 288, (2 * i + 2) % 288))
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(brass)
        link(gallery, "Inlay", mesh)


def view(number):
    camera = bpy.context.scene.camera
    a = number * pi / 4
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 0.754
    at = Vector((22, -28, 279))
    aim(camera, at + Vector((sin(a) * 2000, -cos(a) * 2000, 325)), at)


def render(path):
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def save():
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(FILE), compress=True)


def measure():
    total = 0
    for obj in bpy.data.objects[ROOT].children_recursive:
        if obj.type != "MESH":
            continue
        obj.data.calc_loop_triangles()
        total += len(obj.data.loop_triangles)
    print("TRIANGLES", total, flush=True)
    return total


def rig():
    """Weighted spine, four chains, pinnae and eight tapering tail links."""
    scene = bpy.context.scene
    cat = bpy.data.objects[ROOT]
    arm = bpy.data.armatures.new("Folio • articulation")
    arm.display_type = "STICK"
    rig = link(cat.users_collection[0], ROOT + "__rig", arm)
    rig.parent = cat
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, base, end, parent=None):
        b = arm.edit_bones.new(name)
        b.head, b.tail = vec(base), vec(end)
        if parent:
            b.parent = arm.edit_bones[parent]
            b.use_connect = (b.head - b.parent.tail).length < 1e-6
        if abs(b.vector.normalized().z) < 0.95:
            b.align_roll(Vector((0, 0, 1)))

    bone("pelvis", (0, 102, 73), (0, 36, 129))
    bone("spine", (0, 36, 129), (0, -42, 215), "pelvis")
    bone("chest", (0, -42, 215), (0, -79, 285), "spine")
    bone("neck", (0, -79, 285), (0, -89, 368), "chest")
    bone("head", (0, -89, 368), (0, -214, 368), "neck")
    for s, side in [(1, "l"), (-1, "r")]:
        bone("ear." + side, (s * 145, -75, 545), (s * 160, -194, 483), "head")
        bone("upper_arm." + side, (s * 55, -92, 225), (s * 58, -109, 142), "chest")
        bone("forearm." + side, (s * 58, -109, 142), (s * 46, -119, 33), "upper_arm." + side)
        bone("hand." + side, (s * 46, -119, 33), (s * 46, -164, 15), "forearm." + side)
        bone("thigh." + side, (s * 67, 83, 138), (s * 117, 22, 102), "pelvis")
        bone("shin." + side, (s * 117, 22, 102), (s * 117, 48, 34), "thigh." + side)
        bone("foot." + side, (s * 117, 48, 34), (s * 117, -48, 16), "shin." + side)
    links = [0, 3, 5, 8, 11, 14, 16, 18, 21]
    names = ["tail"] + [f"tail.{i:02}" for i in range(1, len(links) - 1)]
    for i, name in enumerate(names):
        bone(name, TAIL[links[i]][:3], TAIL[links[i + 1]][:3], names[i - 1] if i else "pelvis")
    bpy.ops.object.mode_set(mode="OBJECT")

    def ramp(t):
        t = min(max(t, 0), 1)
        return t * t * (3 - 2 * t)

    def split(a, b, k):
        return {a: 1 - k, b: k}

    def weights(role, joint, v, count):
        x, y, z = v.co * 1000
        side = "l" if x >= 0 else "r"
        x = abs(x)
        if role == "tail":
            t = v.index // 8 + 1 if v.index < count - 2 else (0 if v.index == count - 2 else 21)
            if t <= 1:
                return split("pelvis", "tail", 0.78 * t)
            for i, node in enumerate(links[1:-1]):
                if t <= node + 1.5:
                    return split(names[i], names[i + 1], ramp((t - node + 1.5) / 3))
            return {names[-1]: 1}
        if role == "body":
            if z > 246:
                return split("chest", "neck", ramp((z - 246) / 44))
            shoulder = ramp((z - 120) / 91) * ramp((-y + 84) / 95)
            torso = split("pelvis", "spine", ramp((z - y - 18) / 161))
            core = {k: v * (1 - shoulder) for k, v in torso.items()}
            core["chest"] = shoulder
            front = ramp((-y - 30) / 43) * ramp((x - 5) / 26) * ramp((240 - z) / 64)
            back = ramp((x - 48) / 48) * ramp((y + 51) / 46) * ramp((199 - z) / 60)
            if front > back:
                limb = split("forearm." + side, "upper_arm." + side, ramp((z - 104) / 68))
                if z < 61:
                    limb = split("hand." + side, "forearm." + side, ramp((z - 24) / 37))
            else:
                limb = split("shin." + side, "thigh." + side, ramp((z - 58) / 61))
                if z < 50:
                    limb = split("foot." + side, "shin." + side, ramp((z - 12) / 38))
            f = max(front, back)
            mix = {**{k: v * (1 - f) for k, v in core.items()}, **{k: v * f for k, v in limb.items()}}
            keep = sorted(mix, key=mix.get, reverse=True)[:4]
            return {k: mix[k] / sum(mix[i] for i in keep) for k in keep}
        if role.startswith("ear_"):
            return split("head", joint, ramp((-y - 68) / 104))
        if role == "neck":
            return split("neck", "head", ramp((z - 326) / 40))
        return {joint: 1}

    for obj in list(cat.children):
        if obj.type != "MESH":
            continue
        role = obj.name.removeprefix(ROOT + "__")
        obj.parent = rig
        mod = obj.modifiers.new("Pose • Folio", "ARMATURE")
        mod.object = rig
        for v in obj.data.vertices:
            for name, w in weights(role, obj["driver_joint"], v, len(obj.data.vertices)).items():
                if w > 0:
                    group = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
                    group.add([v.index], w, "REPLACE")
    scene.frame_start = 1
    scene.frame_end = 65

    def pose(frame, values):
        scene.frame_set(frame)
        for name, angles in values.items():
            b = rig.pose.bones[name]
            b.rotation_mode = "QUATERNION"
            b.rotation_quaternion = (
                Matrix.Rotation(radians(angles[0]), 3, "Z")
                @ Matrix.Rotation(radians(angles[1]), 3, "Y")
                @ Matrix.Rotation(radians(angles[2]), 3, "X")
            ).to_quaternion()
            b.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=name)

    curious = {
        "head": (15, 5, 2),
        "ear.l": (-3, 3, -2),
        "ear.r": (7, -4, 3),
        "tail": (-3, 0, 0),
        "tail.04": (4, 0, 0),
        "tail.05": (-7, 0, 9),
        "tail.06": (7, 2, 12),
        "tail.07": (-9, 3, 6),
    }
    rest = {name: (0, 0, 0) for name in curious}
    pose(1, rest)
    pose(33, curious)
    pose(65, rest)
    scene.timeline_markers.new("Still • front", frame=1)
    scene.timeline_markers.new("A little curious", frame=33)
    rig.animation_data.action.name = "Reading • pose study"
    scene.frame_set(1)
    # Keep the study in the Action library and the live rig free for editors.
    rig.animation_data.action.use_fake_user = True
    rig.animation_data.action = None
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def turn_study(on):
    rig = bpy.data.objects[ROOT + "__rig"]
    if on:
        rig.animation_data_create().action = bpy.data.actions["Reading • pose study"]
        bpy.context.scene.frame_set(33)
    else:
        bpy.context.scene.frame_set(1)
        rig.animation_data.action = None
        for b in rig.pose.bones:
            b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def examine():
    from mathutils.bvhtree import BVHTree

    output = {}
    graph = bpy.context.evaluated_depsgraph_get()
    for pose in ["neutral", "reading"]:
        if pose == "reading":
            turn_study(True)
        trees = {}
        measurements = {}
        for obj in bpy.data.objects[ROOT].children_recursive:
            if obj.type != "MESH":
                continue
            name = obj.name.removeprefix(ROOT + "__")
            ev = obj.evaluated_get(graph)
            mesh = ev.to_mesh()
            verts = [ev.matrix_world @ v.co for v in mesh.vertices]
            triangles = [tri.vertices[:] for tri in mesh.loop_triangles]
            tree = BVHTree.FromPolygons(verts, triangles, all_triangles=True)
            trees[name] = tree
            contacts = [
                (i, j) for i, j in tree.overlap(tree) if i < j and not set(triangles[i]) & set(triangles[j])
            ]
            uv = mesh.uv_layers.active

            def area(t):
                a, b, c = [uv.uv[i].vector.to_3d() for i in t.loops]
                return (b - a).cross(c - a).length * 0.5

            minimum = min(area(t) for t in mesh.loop_triangles)
            assert minimum > 0 and all(
                abs(sum(g.weight for g in v.groups) - 1) < 1e-5 for v in obj.data.vertices
            )
            measurements[name] = dict(
                triangles=len(triangles),
                self_intersections=len(contacts),
                z_mm=[round(min(v.z for v in verts) * 1000, 4), round(max(v.z for v in verts) * 1000, 4)],
                min_triangle_uv_area=round(minimum, 10),
            )
            ev.to_mesh_clear()
        joints = sorted([a + " / " + b for a in trees for b in trees if a < b and trees[a].overlap(trees[b])])
        output[pose] = dict(joints=joints, parts=measurements)
    turn_study(False)
    (DEST / "notes/fit.json").write_text(json.dumps(output, indent=2) + "\n")
    assert output["neutral"]["joints"] == output["reading"]["joints"]
    for data in output.values():
        assert all(item["self_intersections"] == 0 for item in data["parts"].values())
        assert all(item["z_mm"][0] >= -0.001 for item in data["parts"].values())
        assert not any(
            "collar" in joint and "loop" not in joint or "bell" in joint and "eyelet" not in joint
            for joint in data["joints"]
        )


def deliver():
    cat = bpy.data.objects[ROOT]
    expected = measure()
    path = DEST / "exports/cat.glb"
    bpy.ops.object.select_all(action="DESELECT")
    for o in [cat, *cat.children_recursive]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = cat
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_animations=False,
        export_skins=True,
        export_texcoords=True,
        export_materials="EXPORT",
        export_normals=True,
    )
    blob = path.read_bytes()
    size = struct.unpack_from("<I", blob, 12)[0]
    gltf = json.loads(blob[20 : 20 + size])
    data = blob[28 + size :]
    pngs = {}
    for image in gltf["images"]:
        view = gltf["bufferViews"][image["bufferView"]]
        start = view.get("byteOffset", 0)
        pngs[image["name"]] = sha256(data[start : start + view["byteLength"]]).hexdigest()
    packed = {
        Path(im.name).stem: sha256(im.packed_file.data).hexdigest() for im in bpy.data.images if im.packed_file
    }
    assert packed == pngs, (packed.keys(), pngs.keys())
    for m in gltf["materials"]:
        if m["name"] in packed:
            pbr = m["pbrMetallicRoughness"]
            tex = gltf["textures"][pbr["baseColorTexture"]["index"]]
            assert gltf["images"][tex["source"]]["name"] == m["name"]
            assert pbr.get("baseColorFactor", [1] * 4) == [1] * 4
    assert all(node.get("skin") == 0 for node in gltf["nodes"] if "mesh" in node)
    assert not gltf.get("cameras") and len(gltf["meshes"]) == 17
    assert len(gltf["skins"]) == 1 and len(gltf["skins"][0]["joints"]) == 27
    (DEST / "notes/glb.json").write_text(
        json.dumps(
            dict(
                triangles=expected,
                joints=27,
                meshes=len(gltf["meshes"]),
                glb_sha256=sha256(blob).hexdigest(),
                packed_png_sha256=pngs,
            ),
            indent=2,
        )
        + "\n"
    )
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=True)
    assert measure() == expected
    members = bpy.data.objects[ROOT].children_recursive
    assert all(m.data.uv_layers and m.vertex_groups for m in members if m.type == "MESH")
    print("REOPEN", len(members), "objects")


SET = "05 • The reading room"
CAMERAS = "03 • Lenses"
SHOTS = ("folio", "storytime", "cameo", "bookplate", "stacks", "sunbeam")


def build_set():
    """Optional photographic set. Local dimensions are in millimetres."""
    gallery = collection(SET)
    wall = link(gallery, "Stacks")
    volumes = link(gallery, "The atlas")
    volumes.rotation_euler.z = radians(-10)
    volumes.location = vec((8, -17, 0))
    desk = link(gallery, "Writing desk")

    def lit(label, color, power):
        mat = pigment(label, color, 0.34)
        bsdf = mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Emission Color"].default_value = linear(color)
        bsdf.inputs["Emission Strength"].default_value = power
        return mat

    gold = pigment("Tooling | gold", "eda75b", 0.32, 0.82)
    corners = pigment("Tooling | corner", "ca7e46", 0.35, 0.72)
    cover = pigment("Binding | malachite", "12574f", 0.45)
    maroon = pigment("Binding | claret", "722332", 0.53)
    paper = pigment("Paper | ivory", "f4c584", 0.7)
    sepia = pigment("Paper | aged edge", "b06938", 0.66)
    ribbon = pigment("Bookmark | poppy", "df3622", 0.43)
    wood = pigment("Writing desk | walnut", "713721", 0.42)
    oak = pigment("Shelves | oak", "50281a", 0.57)
    dark = pigment("Shelves | inset", "140e19", 0.77)
    sky = lit("Window | ochre", "ffc574", 3.1)
    bulb = lit("Lamp | candle", "ffb24b", 6)
    jade = lit("Lamp | green glass", "096042", 0.61)
    rng = np.random.default_rng(113)
    for mat, color1, color2 in ((wood, "3a1c1c", "a14b22"), (oak, "230e0f", "784222")):
        nodes = mat.node_tree.nodes
        wire = mat.node_tree.links
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "MULTIPLY"
        scale.inputs[1].default_value = (1, 22, 13)
        coord = nodes.new("ShaderNodeTexCoord")
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 5
        noise.inputs["Detail"].default_value = 4
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.24
        ramp.color_ramp.elements[1].position = 0.76
        ramp.color_ramp.elements[0].color = linear(color1)
        ramp.color_ramp.elements[1].color = linear(color2)
        for j, node in enumerate((coord, scale, noise, ramp)):
            node.location = (-1120 + 215 * j, 240)
        wire.new(coord.outputs["Object"], scale.inputs[0])
        wire.new(scale.outputs[0], noise.inputs[0])
        wire.new(noise.outputs[0], ramp.inputs[0])
        wire.new(ramp.outputs[0], nodes["Principled BSDF"].inputs["Base Color"])

    def solid(parent, label, mat, vertices, faces, bevel=0, position=(0, 0, 0)):
        m = bpy.data.meshes.new(label)
        m.from_pydata([vec(v) for v in vertices], [], faces)
        m.materials.append(mat)
        ob = link(gallery, label, m)
        ob.parent = parent
        ob.location = vec(position)
        if bevel:
            b = ob.modifiers.new("Fold", "BEVEL")
            b.width = 0.001 * bevel
            b.segments = 3
            ob.modifiers.new("Edge normals", "WEIGHTED_NORMAL")
        return ob

    def box(parent, label, mat, p, dim, bevel=0, rot=0):
        a, b, c = [i / 2 for i in dim]
        ob = solid(
            parent,
            label,
            mat,
            [(x, y, z) for z in (-c, c) for x, y in [(-a, -b), (a, -b), (a, b), (-a, b)]],
            [(0, 3, 2, 1), (4, 5, 6, 7)] + [(i, (i + 1) % 4, (i + 1) % 4 + 4, 4 + i) for i in range(4)],
            bevel,
            p,
        )
        ob.rotation_euler.z = radians(rot)
        return ob

    def turned(parent, label, mat, p, profile, n=40):
        v = [(r * cos(j * tau / n), r * sin(j * tau / n), z) for r, z in profile for j in range(n)]
        f = [
            (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
            for i in range(len(profile) - 1)
            for j in range(n)
        ]
        f += [tuple(range(n - 1, -1, -1)), tuple(range(len(v) - n, len(v)))]
        ob = solid(parent, label, mat, v, f, position=p)
        for poly in ob.data.polygons:
            poly.use_smooth = len(poly.vertices) == 4
        return ob

    def star(parent, p, w, h, mat=gold):
        v = [
            (
                w * cos(j * tau / 8) * (1 if j % 2 == 0 else 0.32),
                h * sin(j * tau / 8) * (1 if j % 2 == 0 else 0.32),
                0,
            )
            for j in range(8)
        ]
        return solid(parent, "Printer’s star", mat, v, [tuple(range(8))], position=p)

    def book(parent, mat, w, h, d, y):
        for z in [-6, -d + 6]:
            box(parent, "Board", mat, (0, y, z), (w, h, 12), 4)
        box(parent, "Text block", paper, (-2, y, -d / 2), (w - 19, h - 20, d - 22), 3)
        for i in range(15, d - 13, 4):
            box(parent, "Edge gilt", sepia, (-2, y, -i), (w - 18, h - 19, rng.uniform(0.3, 1.2)))
        box(parent, "Spine", mat, (-w / 2 + 6, y, -d / 2), (29, h, d), 13)
        for i in [-1, 1]:
            for space in (30, 42, 116):
                box(
                    parent,
                    "Raised band",
                    gold,
                    (-w / 2 + 6, y + i * (h / 2 - space), -d / 2),
                    (30, 4, d + 0.5),
                    1.8,
                )
            for inset in [21, 26]:
                box(parent, "Rule", gold, (0, y + i * (h / 2 - inset), 0.08), (w - 2 * inset, 1.3, 0.2))
                box(parent, "Rule", gold, (i * (w / 2 - inset), y, 0.08), (1.3, h - 2 * inset, 0.2))
            for s in [-1, 1]:
                x = i * (w / 2 - 48)
                t = y + s * (h / 2 - 48)
                star(parent, (x, t, 0.35), 15, 17)
                box(parent, "Corner", corners, (x + i * 36, t + s * 36, 0.15), (23, 23, 0.4), 0.1)
                for j in range(3):
                    star(parent, (x - i * (23 + 11 * j), t + s * 17, 0.37), 3, 3)
                    star(parent, (x + i * 17, t - s * (23 + 11 * j), 0.37), 3, 3)

    book(volumes, cover, 772, 673, 96, 0)
    lower = link(gallery, "In quarto")
    lower.location = vec((-12, 8, -96.6))
    lower.rotation_euler.z = radians(9)
    book(lower, maroon, 814, 715, 79, 0)
    # Shaped ribbon hangs over the fore edge of the atlas.
    path = [(-322, -41), (-338, -41), (-351, -45), (-370, -69), (-401, -86), (-422, -99), (-434, -143)]
    verts = [(-184 + d, y, z) for y, z in path for d in (-22, 22)] + [(-184, -430, -129)]
    f = [(2 * j, 2 * j + 1, 2 * j + 3, 2 * j + 2) for j in range(len(path) - 2)]
    f.extend([(10, 11, 14), (10, 14, 12), (14, 11, 13)])
    tape = solid(volumes, "Silk ribbon", ribbon, verts, f)
    tape.modifiers.new("Silk", "SOLIDIFY").thickness = 0.001
    box(desk, "Writing surface", wood, (0, 0, -198), (4500, 3500, 44), 9)

    # Separate shelves with a view through a leaded window.
    box(wall, "Alcove", dark, (0, 1380, 250), (4200, 100, 2450))
    box(wall, "Golden hour", sky, (-700, 1275, 650), (765, 32, 1800))
    for i in range(-2, 3):
        box(wall, "Mullion", oak, (-700 + 187 * i, 1240, 650), (35 if abs(i) == 2 else 18, 45, 1800), 3)
    for i in range(5):
        box(wall, "Transom", oak, (-700, 1240, i * 282 - 160), (766, 45, 21), 3)
    colors = [
        pigment("Cloth | " + str(i + 1), code, 0.49)
        for i, code in enumerate(
            ["a63d24", "522132", "1c5854", "9f6222", "5f271d", "303359", "964633", "954823", "173745", "465748"]
        )
    ]
    for left, right in [(-1950, -1105), (-309, 1850)]:
        for z in (-320, 107, 531, 961):
            box(wall, "Shelf", oak, ((left + right) / 2, 1105, z), (right - left, 415, 51), 7)
            box(wall, "Lip", gold, ((left + right) / 2, 896, z), (right - left, 5, 3))
            x = left + 7
            while x < right - 85:
                w = float(rng.uniform(40, 101))
                h = float(rng.uniform(222, 362))
                y = float(rng.uniform(942, 1003))
                mat = colors[int(rng.integers(0, len(colors)))]
                box(wall, "Library binding", mat, (x + w / 2, y + 98, z + 26 + h / 2), (w - 2, 196, h), 8)
                for k in [39, 49, h - 29, h - 41, h - 104]:
                    box(
                        wall,
                        "Spine tooling",
                        gold,
                        (x + w / 2, y - 1, z + 26 + k),
                        (w - 11, 3, rng.uniform(2, 6)),
                    )
                x += w
        for x in (left, right):
            box(wall, "Pillar", wood, (x, 1076, 456), (44, 428, 1860), 6)
    # Brass reading lamp with a faceted jade shade, turned column and opal diffuser.
    lamp = link(gallery, "Lamp")
    lamp.parent = wall
    lamp.location = vec((541, 436, -176))
    turned(
        lamp,
        "Column",
        gold,
        (0, 0, 0),
        [
            (140, 0),
            (144, 9),
            (139, 21),
            (111, 26),
            (100, 42),
            (62, 52),
            (45, 68),
            (35, 98),
            (16, 111),
            (12, 484),
            (35, 517),
            (32, 538),
            (16, 557),
            (16, 665),
            (29, 687),
            (12, 703),
        ],
    )
    turned(lamp, "Opal", bulb, (0, 0, 0), [(25, 499), (98, 519), (192, 538), (190, 554), (77, 601)])
    turned(
        lamp,
        "Bell glass",
        jade,
        (0, 0, 0),
        [(196, 536), (194, 555), (152, 620), (111, 652), (57, 670), (19, 671)],
        24,
    )
    for z, r in [(538, 197), (550, 195), (654, 107), (670, 45)]:
        turned(
            lamp, "Beading", gold, (0, 0, 0), [(r - 1, z - 4), (r + 1, z - 2), (r + 1, z + 3), (r - 3, z + 4)]
        )
    turned(lamp, "Pull", gold, (-111, 0, 0), [(4, 304), (9, 310), (10, 321), (2, 329), (2, 535)], 12)
    warm = bpy.data.lights.new("Reading light", "POINT")
    warm.color = linear("ffae50")[:3]
    warm.energy = 1.1
    warm.shadow_soft_size = 0.083
    light = link(gallery, "Reading light", warm)
    light.parent = lamp
    light.location = vec((0, 0, 432))
    for i in range(38):
        r = float(rng.uniform(1, 5))
        p = (rng.uniform(-780, 845), rng.uniform(385, 855), rng.uniform(0, 780))
        turned(wall, "Dust mote", bulb, p, [(r * 0.2, -r), (r, 0), (r * 0.2, r)], 6)


def portrait(name, configure_only=False):
    scene = bpy.context.scene
    # Azimuth, elevation, target, distance, focal length, f-number, focus adjustment and action.
    lenses = {
        "folio": (-18, 8, (6, -20, 178), 1870, 64, 1.86, -158, False),
        "storytime": (35, 12, (18, -10, 210), 1830, 62, 1.92, -135, True),
        "cameo": (-8, 7, (0, -126, 424), 1230, 79, 2.25, -99, False),
        "bookplate": (5, -1, (0, -164, 269), 976, 161, 7.4, -30, False),
        "stacks": (142, 16, (0, -12, 174), 1850, 61, 2.33, -95, False),
        "sunbeam": (-36, 31, (18, -15, 133), 2010, 59, 3.1, -77, True),
    }
    a, e, at, d, f, stop, trim, pose = lenses[name]
    a, e = radians(a), radians(e)
    if not configure_only:
        bpy.data.collections[SET].hide_render = bpy.data.collections[SET].hide_viewport = False
        bpy.data.collections["02 • Gallery"].hide_render = True
        bpy.data.objects["Stacks"].rotation_euler.z = a
        if pose:
            turn_study(True)
        power = {
            "stacks": (30, 6, 12, 5),
            "sunbeam": (15, 4, 44, 12),
            "storytime": (10.2, 5, 13, 19),
            "bookplate": (18, 4.2, 21, 6),
        }.get(name, (22, 4.1, 23, 8))
        for key, energy in zip(("Apricot key", "Silk", "Halo", "Edge"), power):
            bpy.data.lights[key].energy = energy
        lamp = bpy.data.objects["Lamp"]
        lamp.location.x = {"cameo": 0.85, "stacks": 0.52, "storytime": 0.524, "sunbeam": 1.05}.get(name, 0.541)
        sky = bpy.data.materials["Window | ochre"].node_tree.nodes["Principled BSDF"]
        night = name == "storytime"
        tone = "325ea2" if night else "ffc574"
        sky.inputs["Base Color"].default_value = linear(tone)
        sky.inputs["Emission Color"].default_value = linear(tone)
        sky.inputs["Emission Strength"].default_value = 1.37 if night else 3.1
        scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.075 if night else 0.19
        for fixture, tint, default in [
            ("Apricot key", "ffc381", "ffe7d3"),
            ("Halo", "ffae56", "ffe3be"),
            ("Edge", "669bff", "b6e5ff"),
        ]:
            bpy.data.lights[fixture].color = linear(tint if night else default)[:3]
        bpy.data.lights["Reading light"].energy = 6.5 if night else 1.1
        bpy.context.view_layer.update()
    cam = bpy.data.objects["Plate • " + name]
    scene.camera = cam
    lens = cam.data
    lens.lens = f
    lens.dof.use_dof = True
    lens.dof.focus_distance = (d + trim) * 0.001
    lens.dof.aperture_fstop = stop
    lens.dof.aperture_blades = 9
    aim(cam, Vector(at) + d * Vector((sin(a) * cos(e), -cos(a) * cos(e), sin(e))), at)
    return pose


def photos(args):
    mode, size, samples, *numbers = args
    sc = bpy.context.scene
    sc.render.resolution_x = sc.render.resolution_y = int(size)
    sc.cycles.samples = int(samples)
    sc.cycles.adaptive_threshold = 0.018
    sc.cycles.use_adaptive_sampling = True
    for name in numbers:
        if mode == "orbit":
            view(int(name))
            render(DEST / "previews" / f"view-{int(name):02}.png")
        elif mode == "studio":
            pose = portrait(name)
            render(DEST / "plates" / (name + ".png"))
            if pose:
                turn_study(False)
        else:
            raise ValueError(mode)


def prepare_desk():
    sc = bpy.context.scene
    # Store all six lenses. The orbit is the live neutral handover camera.
    for name in SHOTS:
        lens = bpy.data.cameras.new(name.title())
        lens.display_size = 0.06
        link(bpy.data.collections[CAMERAS], "Plate • " + name, lens)
        portrait(name, configure_only=True)
    sc.camera = bpy.data.objects["Orbit"]
    sc.camera.data.display_size = 0.06
    bpy.data.collections[SET].hide_render = bpy.data.collections[SET].hide_viewport = True
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.length_unit = "METERS"
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = bpy.data.objects[ROOT]
    sc.render.filepath = "//../previews/view-00.png"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.shading.color_type = "TEXTURE"
                space.shading.light = "STUDIO"
                space.region_3d.view_perspective = "CAMERA"
                space.region_3d.view_camera_zoom = 9


def main():
    bpy.context.preferences.filepaths.save_version = 0
    if OP == "edition":
        (name,) = ARGS
        if name not in SHOTS:
            raise ValueError(name)
        portrait(name)
        bpy.data.collections["02 • Gallery"].hide_viewport = True
        sc = bpy.context.scene
        sc.cycles.samples = 80
        sc.cycles.adaptive_threshold = 0.018
        sc.render.resolution_x = sc.render.resolution_y = 1536
        sc.render.filepath = "//../plates/" + name + ".png"
        bpy.ops.wm.save_as_mainfile(filepath=str(DEST / "scene" / (name + ".blend")), compress=True)
        return
    if OP == "photos":
        photos(ARGS)
        return
    if W == 1 or PROOF:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        anatomy()
    if W == 2 or PROOF:
        refine()
        assert measure() <= 3000
    if PROOF:
        glaze()
        studio()
        sc = bpy.context.scene
        sc.cycles.samples = 8
        sc.render.resolution_x = sc.render.resolution_y = int(ARGS[0])
        save()
        for i in ARGS[1:] or ["0", "1", "2", "4"]:
            view(float(i))
            render(DEST / f"proof-{i}.png")
        return
    if W == 3:
        glaze()
    if W == 4:
        rig()
        examine()
        studio()
        build_set()
        prepare_desk()
        save()
        return
    if W == 5:
        deliver()
        return
    save()


if __name__ == "__main__":
    main()
