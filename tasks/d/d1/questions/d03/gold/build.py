"""Nacre • D03. Standalone Blender 4.2.5 script, units in millimetres until mesh creation.

Use publish.py to run the five successive work orders. For a quick local proof:
blender -b -t 8 --python-exit-code 1 -P build.py -- proof /tmp/nacre 480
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


def pigment(label, code, rough=0.62, metal=0, clay=False):
    mat = bpy.data.materials.new(label)
    mat.use_nodes = True
    mat.diffuse_color = linear(code)
    tree = mat.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    if clay:
        shader.inputs["Subsurface Weight"].default_value = 0.092
        shader.inputs["Subsurface Scale"].default_value = 0.0038
        shader.inputs["Subsurface Radius"].default_value = (1.0, 0.44, 0.23)
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.location = (-680, -230)
        noise.inputs["Scale"].default_value = 450
        noise.inputs["Detail"].default_value = 2.6
        coord = tree.nodes.new("ShaderNodeTexCoord")
        coord.location = (-920, -230)
        bump = tree.nodes.new("ShaderNodeBump")
        bump.location = (-315, -230)
        bump.inputs["Strength"].default_value = 0.33
        bump.inputs["Distance"].default_value = 0.00032
        tree.links.new(coord.outputs["Object"], noise.inputs["Vector"])
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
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
    if mat.name[:2] in ("01", "02", "03", "08", "09"):
        rng = np.random.default_rng(17217)
        # Speckled slip, sized in texture space with a sparse darker fraction.
        grit = rng.normal(0, 1.75, (height, width)).astype("f")
        mottling = rng.random((height, width)) < 0.0025
        grain = mottling * 14.0
        for axis in (0, 1):
            for shift in (-1, 1):
                grain += np.roll(mottling, shift, axis) * 6.0
        rgb += (grit - grain)[..., None]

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
    layer = mesh.uv_layers.new(name="Slip")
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
        face.use_smooth = True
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


SKULL = [
    (329, -140, 0, 0),
    (332, -146, 32, 43),
    (339, -148, 53, 62),
    (348, -142, 73, 79),
    (358, -133, 91, 94),
    (368, -126, 105, 103),
    (378, -118, 119, 109),
    (391, -110, 131, 112),
    (405, -107, 138, 113),
    (424, -104, 141, 115),
    (442, -103, 140, 116),
    (455, -102, 137, 115),
    (466, -100, 133, 111),
    (478, -99, 127, 105),
    (489, -98, 119, 97),
    (500, -96, 108, 87),
    (510, -95, 95, 74),
    (519, -93, 77, 58),
    (525, -93, 55, 42),
    (529, -92, 33, 26),
    (531, -92, 0, 0),
]


def face(x, y, z, a):
    if abs(a) > pi * 0.5:
        return x, y, z
    u = abs(x)

    def pad(dx, dz, rx, rz):
        return exp(-(((u - dx) / rx) ** 2) - ((z - dz) / rz) ** 2)

    # Paired whisker pads, little break at the nose stop and recessed orbits.
    h = (
        22 * pad(26, 370, 24, 19)
        + 16 * pad(0, 389, 19, 34)
        + 6 * pad(88, 393, 31, 22)
        - 8 * pad(58, 422, 37, 22)
        + 5 * pad(68, 458, 45, 13)
        + 4 * pad(0, 348, 40, 8)
    )
    return x, y - h * cos(a) ** 0.6, z


def surface(x, z):
    # Match the base sections so bezels trace the curved cheeks in profile.
    y, w, d = (float(np.interp(z, [r[0] for r in SKULL], [r[k] for r in SKULL])) for k in (1, 2, 3))
    a = math.asin(max(-1, min(1, x / w)))
    return face(x, y - d * cos(a), z, a)[1]


def face_paint():
    u, v = grid(2048, 896)
    z, _, w, _d = (np.interp(v, np.linspace(0, 1, len(SKULL)), col).astype("f") for col in zip(*SKULL))
    a = (u - 0.5) * tau
    x = w * np.sin(a)
    t = abs(x)
    front = soft(2.6 - abs(a) * 1.8)

    def pad(dx, dz, rx, rz):
        return gauss((t - dx) / rx) * gauss((z - dz) / rz) * front

    c = wash(0, "ebaa91", u * 0 + 1)
    mantle = soft((z - 389 - 62 * front * gauss(x / 89)) / 119)
    c = wash(c, "714a66", mantle * 0.93)
    c = wash(c, "633f5e", 0.57 * pad(116, 465, 30, 77) + 0.3 * pad(50, 466, 40, 59))
    c = wash(c, "fff0d1", 0.79 * pad(16, 345, 64, 52) + 0.57 * pad(0, 380, 47, 24) + 0.28 * pad(0, 422, 25, 70))
    c = wash(c, "c14953", 0.84 * pad(95, 392, 31, 16) + 0.5 * pad(0, 388, 15, 31))
    c = wash(c, "8e4651", 0.7 * pad(63, 426, 53, 41))
    c = wash(c, "fbd5af", 0.84 * pad(59, 459 + 0.14 * t, 32, 9))
    for i in range(3):
        fold = 472 + i * 12 + 0.0027 * t * t + 1.9 * np.cos(x / 12 + i * 0.8)
        fade = soft((76 - 9 * i - t) / 39) * front
        c = wash(c, "864654", 0.49 * gauss((z - fold) / 1.7) * fade)
        c = wash(c, "ffd7ac", 0.62 * gauss((z - fold - 3) / 2.4) * fade)
    # Porcelain moon surrounded by four flecks of gold slip.
    moon = ellipse(x, z - 482, 12, 12) * (1 - ellipse(x - 4, z - 487, 10.4, 10.4)) * front
    c = wash(c, "a65b2f", moon)
    c = wash(c, "ffda7c", moon * soft((z - 476) / 11))
    c = wash(
        c,
        "ffdd87",
        front * (spark(x, z - 463, 3.6, 6) + spark(t - 18, z - 484, 2.2, 3.4) + spark(x, z - 502, 2, 3)),
    )
    for i, (px, pz, r) in enumerate(
        [(78, 393, 1.7), (88, 395, 1.2), (83, 388, 1), (94, 391, 1.3), (100, 399, 0.85)]
    ):
        c = wash(c, "ffdcaa", ellipse(t - px, z - pz, r, r, 0.28) * front)
    for px, pz, r in [(27, 374, 1.15), (37, 373, 1.45), (44, 368, 1.1), (32, 367, 1)]:
        c = wash(c, "94504f", ellipse(t - px, z - pz, r, r, 0.32) * front * 0.87)
    # Smile and philtrum, widened slightly at the two corners.
    lip = 366 - 6 * abs(np.sin(np.minimum(1, t / 40) * pi)) ** 0.68
    ink = gauss((z - lip) / (1.2 + 0.35 * gauss(t / 12))) * soft((41 - t) / 5)
    c = wash(c, "522c3b", front * np.maximum(ink, gauss(x / 1.2) * soft((z - 364) / 2) * soft((380 - z) / 3)))
    c = wash(c, "ba655e", 0.4 * pad(0, 353, 15, 3))
    return c


def jewel(s):
    u, v = grid(768, 768)
    # Outer, closed back is reserved on the right of the atlas.
    a = (u - 0.39) / 0.385
    b = (v - 0.5) / 0.49
    rho = np.hypot(a, b)
    x = a * 47
    z = b * 34 * (1 - 0.19 * a * a) + x * 0.205
    r = np.hypot(x + 3.0, z) / 32.3
    angle = np.arctan2(z, x + 3)
    c = wash(0, "e3b38a", u * 0 + 1)
    c = wash(c, "26182c", soft((1.065 - r) * 28))
    c = wash(c, "09515a", soft((0.981 - r) * 32))
    c = wash(c, "12b9ae", soft((0.36 - z / 37)) * 0.89)
    c = wash(c, "afefa0", soft((-z - 6) / 22))
    c = wash(c, "eebb55", gauss((r - 0.65) / 0.15) * 0.77)
    fibers = (
        0.37
        + 0.21 * np.cos(angle * 83)
        + 0.19 * np.cos(angle * 47 + 0.8 * np.sin(r * 15))
        + 0.16 * np.cos(113 * angle - r * 6)
    )
    c = wash(c, "ffed99", fibers * gauss((r - 0.748) / 0.17) * 0.62)
    c = wash(c, "112338", soft((z + 3) / 28) * 0.73)
    pupil = np.hypot((x + 3.7) / 15.5, z / 26.2)
    c = wash(c, "081120", soft((1.04 - pupil) * 25))
    c = wash(c, "34415d", ellipse(x + 6, z - 12, 26, 17, 0.3) * 0.38)
    c = wash(c, "191121", soft((rho - 0.825 + 0.08 * b) * 25))
    c = wash(c, "733b48", soft((rho - 0.924 + 0.048 * b) * 29))
    c = wash(c, "f2b492", soft((rho - 0.971 + 0.038 * b) * 31))
    c = wash(c, "fbd2aa", gauss((rho - 0.97) / 0.04) * soft(-1.5 * b))
    # Fixed miniature slip highlights supplement the real soft box reflections.
    c = wash(c, "dbfff9", ellipse(x + 3 + 10 * s, z - 12, 5.8, 6.8) * 0.96)
    c = wash(c, "fffbee", ellipse(x + 3 + 3 * s, z - 17.5, 1.9, 2))
    c = wash(c, "defad1", ellipse(x + 3 - 13 * s, z + 13, 2, 2) + spark(x + 3 - 18 * s, z + 7, 2.4, 3.7))
    c = wash(c, "ebb093", soft((u - 0.78) * 150))
    return c


def eye(s, side, mat):
    n = 28

    def pt(f, a, d):
        X = 47 * f * cos(a)
        x = s * (59 + X)
        z = 423 + X * 0.205 + 34 * f * sin(a) * (1 - 0.19 * (X / 47) ** 2)
        return x, surface(x, z) - d, z

    # Double return at the edge forms a raised eyelid and inset glass cabochon.
    profile = [
        (0.30, 14.6),
        (0.57, 11.8),
        (0.766, 8.3),
        (0.87, 5.5),
        (0.925, 5.9),
        (0.984, 4.4),
        (1.046, 0.1),
        (1.07, -8),
    ]
    rings = [[pt(f, j * tau / n, d) for j in range(n)] for f, d in profile]

    def uv(u, v, a, i, p):
        f = 0 if a in (-1, len(profile)) else profile[a][0]
        if i == len(profile) - 1:
            return 0.895 + 0.092 * f * cos(tau * u), 0.5 + 0.44 * f * sin(tau * u)
        return 0.39 + 0.363 * f * cos(tau * u), 0.5 + 0.46 * f * sin(tau * u)

    sculpt("eye_" + side, rings, mat, "head", ends=(pt(0, 0, 16), pt(0, 0, -21)), uv=uv)


def ear_paint():
    u, v = grid(1024, 704)
    x = np.where(u < 0.6, (u - 0.30) / 0.29, (u - 0.8) / 0.19)
    z = (v - 0.5) / 0.49
    r = np.hypot(x, z)
    theta = np.arctan2(z, x)
    c = wash(0, "ebae91", u * 0 + 1)
    c = wash(c, "624664", soft((z + 0.05) / 1.06))
    c = wash(c, "f8c49f", gauss((r - 0.9) / 0.067) * 0.52)
    c = wash(c, "b46863", soft((0.866 - r) / 0.16))
    c = wash(c, "fa8f83", soft((0.73 - r) / 0.22))
    c = wash(c, "833e52", 0.84 * gauss((x + 0.09) / 0.5) * gauss((z + 0.23) / 0.39))
    c = wash(
        c, "ffd8af", gauss((r - 0.42 - 0.086 * np.sin(3 * theta)) / 0.043) * 0.48 * soft((0.24 - z) / 0.21)
    )
    for i in range(3):
        c = wash(
            c, "ffdaa8", ellipse(x - 0.53 + 0.018 * i, z + 0.065 - 0.115 * i, 0.025 - i * 0.003, 0.023, 0.18)
        )
    back = wash(0, "e6a687", u * 0 + 1)
    back = wash(back, "684662", soft((z + 0.66) / 1.25))
    back = wash(
        back,
        "ffe3a7",
        spark(x, z - 0.38, 0.18, 0.23)
        + spark(x + 0.25, z - 0.20, 0.048, 0.07)
        + spark(x - 0.24, z - 0.21, 0.048, 0.07),
    )
    back = wash(back, "f3b59b", gauss((r - 0.78) / 0.09) * 0.4)
    return np.where((u < 0.6)[..., None], c, back)


def ear(s, side, mat):
    # The rounded triangular outline is lofted around a dished concha.
    rim = [
        (210, 536),
        (212, 572),
        (211, 596),
        (209, 611),
        (205, 618),
        (199, 619),
        (189, 615),
        (171, 605),
        (146, 589),
        (116, 565),
        (89, 532),
        (77, 497),
        (74, 466),
        (83, 443),
        (108, 429),
        (137, 424),
        (164, 431),
        (184, 451),
        (197, 480),
        (205, 505),
    ]
    cx, cz = 150, 517
    n = len(rim)

    def pt(f, x, z, d):
        x = cx + (x - cx) * f
        z = cz + (z - cz) * f
        return (s * x, -83 + 0.33 * (x - cx) + 0.10 * (z - cz) + d + max(0, 490 - z) * 0.33, z)

    sections = [
        (0.24, 17),
        (0.40, 9),
        (0.535, 2),
        (0.67, -12),
        (0.80, -23),
        (0.92, -20),
        (1, -9),
        (0.98, 4),
        (0.8, 17),
        (0.54, 25),
        (0.28, 29),
    ]
    rings = []
    for k, (f, d) in enumerate(sections):
        row = []
        for j, (x, z) in enumerate(rim):
            a = j * tau / n
            fold = sin(a) < 0
            D = d - ((15 + 3 * sin(3 * a)) if k == 1 and fold else 0)
            if k == 2 and fold:
                D += 5
            row.append(pt(f, x, z, D))
        rings.append(row)

    def uv(u, v, a, i, p):
        f = 0 if a in (-1, len(sections)) else sections[a][0]
        if i >= 6:
            return 0.8 + 0.19 * f * cos(tau * u), 0.5 + 0.49 * f * sin(tau * u)
        return 0.3 + 0.29 * f * cos(tau * u), 0.5 + 0.49 * f * sin(tau * u)

    sculpt("ear_" + side, rings, mat, "ear." + side, ends=(pt(0, 0, 0, 19), pt(0, 0, 0, 31)), uv=uv)


def nose(mat):
    def pt(f, a, y):
        x = 16 * f * cos(a)
        z = 381 + f * sin(a) * 9.6 + 4 * (x / 16) ** 2 - (1.8 * f * exp(-((x / 4) ** 2)) if sin(a) > 0 else 0)
        return x, y, z

    rings = [
        [pt(f, tau * j / 16, y) for j in range(16)]
        for f, y in [(0.47, -253), (0.90, -250), (1, -245), (0.93, -235), (0.65, -224)]
    ]
    sculpt("nose", rings, mat, "head", ends=((0, -254, 381), (0, -218, 381)))


def nose_paint():
    u, v = grid(384, 200)
    c = wash(0, "aa5257", u * 0 + 1)
    c = wash(c, "e78777", gauss((u - 0.25) / 0.24) * 0.94)
    c = wash(
        c,
        "572d3c",
        ellipse((u + 0.055) % 1 - 0.043, v - 0.284, 0.073, 0.082, 0.28)
        + ellipse(u - 0.51, v - 0.28, 0.064, 0.082, 0.23),
    )
    return c


def clay_paint(kind):
    u, v = grid(768, 512)
    a = tau * (u - 0.5)
    c = wash(0, "e5a18b", u * 0 + 1)
    c = wash(c, "824f68", 0.94 * soft((abs(a) - 0.89) / 2.04) + 0.13 * gauss((v - 0.25) / 0.26))
    c = wash(c, "ffe9cd", 0.67 * gauss(a / 1.18) * gauss((v - 0.58) / 0.54))
    if kind == "pedal":
        c = wash(c, "986078", gauss((v - 0.74) / 0.38) * 0.9)
        c = wash(c, "fdd2b3", gauss((v - 0.285) / 0.18) * 0.8)
        for d in [-0.41, 0.41]:
            c = wash(c, "8d5157", gauss((a - d) / 0.065) * gauss((v - 0.40) / 0.24) * 0.82)
    if kind == "tail":
        c = wash(c, "b37577", soft((v - 0.05) / 0.55))
        c = wash(c, "7c536d", soft((v - 0.48) / 0.26))
        for y in [0.71, 0.755, 0.80]:
            c = wash(c, "ffcc89", soft((0.012 - abs(v - y)) * 248))
        c = wash(c, "f8d1a9", soft((v - 0.83) / 0.06))
    return c


def torso(profile, mat):
    """A single quilt of quads. Open four slots and grow limbs from their rims.

    Work in a half-frame on each side so that rings can be matched by angle
    rather than proximity. Keep a separate strip for each limb in the slip UV.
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

    profile = profile[:-2] + [(312, -79, 66, 65), (318, -79, 0, 0)]
    core = [
        row(
            [
                (w * sin(tau * (j / 24 - 0.5)), y - d * cos(tau * (j / 24 - 0.5)), z)
                for j in range(24 if w else 1)
            ]
        )
        for z, y, w, d in profile
    ]

    def slot(i, j):
        k = j - 12 if j >= 12 else 11 - j
        return (1 <= k < 5 and 5 <= i < 10) or (6 <= k < 11 and 1 <= i < 7)

    patch(core, 0, slot)

    def hole(sign, a, b, h, k):
        path = (
            [(j, h) for j in range(a, b)]
            + [(b, i) for i in range(h, k)]
            + [(j, k) for j in range(b, a, -1)]
            + [(a, i) for i in range(k, h, -1)]
        )
        return [core[i][12 + sign * j] for j, i in path]

    relax = {}
    for side, s in enumerate([1, -1]):
        rim = hole(s, 1, 5, 5, 10)
        band = [rim]
        relax.update({p: 0.64 for p in rim})
        n = len(rim)
        # Lower edge turns under the elbow, upper edge over the shoulder.
        for k, (z, x, y, w, d, tilt, bank) in enumerate(
            [
                (175, 54, -92, 38, 34, 43, 16),
                (149, 53, -97, 33, 31, 25, 12),
                (120, 51, -100, 30, 28, 13, 8),
                (95, 48, -101, 26, 26, 6, 3),
                (71, 45, -96, 22, 23, 0, 0),
                (51, 42, -100, 22, 22, 0, 0),
                (40, 41, -101, 24, 24, 0, 0),
                (27, 40, -103, 22, 22, 0, 0),
            ]
        ):
            loop = []
            for j in range(n):
                a = tau * (j - 2) / n
                loop.append((s * (x + w * sin(a)), y + d * cos(a), z - tilt * cos(a) + bank * sin(a)))
            band.append(row(loop))
            if k < 3:
                relax.update({p: [0.64, 0.40, 0.18][k] for p in band[-1]})
        band.append(row([(s * 40, -103, 18)]))
        patch(band, 1 + side)
        rim = hole(s, 6, 11, 1, 7)
        band = [rim]
        relax.update({p: 0.53 for p in rim})
        n = len(rim)
        for k, (x, y, z, d, h) in enumerate(
            [
                (94, 69, 98, 86, 90),
                (107, 68, 96, 98, 95),
                (124, 66, 93, 94, 91),
                (141, 65, 90, 82, 80),
                (153, 65, 87, 65, 64),
                (161, 65, 84, 46, 44),
                (165, 65, 83, 23, 22),
            ]
        ):
            loop = []
            for j in range(n):
                a = tau * (j - 2.5) / n
                loop.append((s * (x + 6 * cos(a)), y + d * sin(a), z - h * cos(a)))
            band.append(row(loop))
            if k < 2:
                relax.update({p: [0.64, 0.35][k] for p in band[-1]})
        band.append(row([(s * 166, 65, 82)]))
        patch(band, 3 + side)
    for i in range(1, 10):
        for j in range(24):
            relax.setdefault(core[i][j], 0.48 if i < 5 else 0.235)
    adjacent = {i: set() for i in relax}
    for f in faces:
        for i, j in zip(f, f[1:] + f[:1]):
            if i in relax:
                adjacent[i].add(j)
            if j in relax:
                adjacent[j].add(i)
    for _ in range(5):
        new = verts.copy()
        for i, w in relax.items():
            near = adjacent[i]
            if not near:
                continue
            mean = sum((verts[j] for j in near), Vector()) / len(near)
            new[i] = verts[i].lerp(mean, w)
        verts = new
    mesh = bpy.data.meshes.new("Slab • breast, shoulders and folded legs")
    mesh.from_pydata([vec(v) for v in verts], [], faces)
    mesh.materials.append(mat)
    layer = mesh.uv_layers.new(name="Slip")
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
        f.use_smooth = True
    obj = link(parts, ROOT + "__body", mesh)
    obj.parent = root
    obj["driver_joint"] = "spine"


def slip_map(obj):
    """Rasterize the continuous body glaze across all five UV islands."""
    mesh = obj.data
    layer = mesh.uv_layers.active
    w, h = 768, 2048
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
    c = wash(0, "e7a38c", x * 0 + 1)
    c = wash(c, "8a5c70", 0.88 * soft((y + 57) / 235))
    c = wash(c, "ffe1bc", 0.84 * gauss(x / 65) * gauss((z - 192) / 114) * soft((-y - 20) / 66))
    c = wash(c, "995772", 0.67 * soft((106 - z) / 78))
    front = soft((-y - 70) / 48)
    for i in range(3):
        t = z - (253 + 13 * i + 0.0094 * x * x)
        c = wash(c, "ac5e52", gauss(t / 2.1) * gauss(x / 60) * front * 0.48)
        c = wash(c, "ffe2bd", gauss((t - 4) / 3.4) * gauss(x / 60) * front * 0.53)
    for X, Z, r in [(0, 224, 10), (19, 238, 3.5)]:
        c = wash(c, "fff8dc", spark(abs(x) - X, z - Z, r, 1.5 * r) * front)
    return c


def paw(s, side, front, mat):
    x = s * (40 if front else 108)
    y = -118 if front else -13
    profile = [
        (0, y, 0, 0),
        (0, y, 25, 32),
        (5, y, 32, 41),
        (16, y, 34, 44),
        (27, y + 2, 32, 40),
        (37, y + 7, 26, 31),
        (42, y + 12, 18, 20),
        (45, y + 15, 0, 0),
    ]

    def warp(x, y, z, a):
        furrow = exp(-(((abs(a) - pi / 8) / 0.18) ** 2)) * exp(-(((z - 20) / 16) ** 2))
        return x, y + furrow * 6, z - furrow * min(4, z * 0.1)

    lathe(
        "paw_" + ("f" if front else "b") + side,
        profile,
        16,
        mat,
        ("hand." if front else "foot.") + side,
        warp,
        x,
    )


TAIL = [
    (-5, 132, 79, 16),
    (0, 164, 65, 21),
    (14, 199, 48, 22),
    (42, 221, 42, 22),
    (75, 228, 33, 21),
    (113, 223, 27, 21),
    (147, 206, 24, 20),
    (175, 179, 22, 19),
    (191, 145, 21, 19),
    (197, 107, 20, 19),
    (197, 70, 20, 18),
    (192, 37, 20, 18),
    (184, 4, 19, 17),
    (177, -25, 19, 17),
    (174, -53, 20, 17),
    (177, -81, 23, 17),
    (188, -105, 28, 17),
    (204, -124, 37, 17),
    (219, -135, 52, 17),
    (228, -141, 71, 17),
    (228, -146, 91, 17),
    (219, -150, 108, 17),
    (204, -153, 117, 16),
    (187, -155, 118, 15),
    (172, -157, 112, 14),
    (163, -158, 102, 12),
    (159, -158, 93, 8),
    (158, -158, 89, 0),
]


def tail(mat):
    rings = []
    axis = Vector((0, 0, 1))
    for k, (*point, r) in enumerate(TAIL[1:-1], 1):
        tangent = (Vector(TAIL[k + 1][:3]) - Vector(TAIL[k - 1][:3])).normalized()
        other = tangent.cross(axis).normalized()
        axis = other.cross(tangent).normalized()
        rings.append(
            [Vector(point) + r * (axis * cos(tau * j / 12) + other * sin(tau * j / 12)) for j in range(12)]
        )
    sculpt("tail", rings, mat, "tail", ends=(TAIL[0][:3], TAIL[-1][:3]))


def anatomy():
    global parts, root
    parts = collection("01 • Nacre")
    root = link(parts, ROOT)
    root.empty_display_size = 0.03
    clay = pigment("Porcelain • bisque", "ffeed9", clay=True)
    chest = skin = ear_mat = toes = brush = clay
    profile = [
        (7, 86, 0, 0),
        (11, 83, 57, 68),
        (22, 82, 78, 96),
        (49, 74, 83, 98),
        (81, 59, 88, 108),
        (114, 43, 91, 116),
        (144, 22, 92, 128),
        (174, 4, 94, 137),
        (203, -18, 88, 124),
        (228, -36, 84, 109),
        (246, -52, 80, 94),
        (258, -62, 76, 83),
        (268, -69, 75, 73),
        (276, -74, 71, 70),
        (286, -77, 69, 66),
        (298, -79, 64, 63),
        (313, -79, 56, 53),
        (318, -79, 0, 0),
    ]
    torso(profile, chest)
    lathe(
        "neck",
        [(305, -79, 0, 0), (311, -79, 65, 64), (326, -79, 65, 64), (347, -81, 65, 63), (366, -91, 0, 0)],
        16,
        clay,
        "neck",
    )
    lathe("head", SKULL, 36, skin, "head", face)
    for s, side in [(1, "l"), (-1, "r")]:
        ear(s, side, ear_mat)
        paw(s, side, True, toes)
        paw(s, side, False, toes)
    tail(brush)


def refine():
    global parts, root
    root = bpy.data.objects[ROOT]
    parts = root.users_collection[0]

    def replace(role, mat):
        bpy.data.objects[ROOT + "__" + role].data.materials[0] = mat

    replace("body", pigment("01 Rosewater", "e5a18b", clay=True))
    replace("head", pigment("02 Crème", "ebaa91", clay=True))
    replace("neck", pigment("Biscuit neck", "e5a18b", clay=True))
    replace("tail", pigment("09 Comet", "b0727c", clay=True))
    ear_mat = pigment("03 Peony", "dd9883", clay=True)
    toes = pigment("08 Mittens", "bb827b", clay=True)
    for s, side in [(1, "l"), (-1, "r")]:
        replace("ear_" + side, ear_mat)
        replace("paw_f" + side, toes)
        replace("paw_b" + side, toes)
        eye(s, side, pigment("05 Lagoon L" if s == 1 else "06 Lagoon R", "197375", 0.22))
    nose(pigment("04 Mulberry", "ac5659", 0.39))
    jewelry()


def jewelry():
    metal = pigment("Atelier copper", "c68256", 0.275, 0.83)
    enamel = pigment("10 Champlevé", "15545d", 0.265, 0.68)
    chime = pigment("11 Cast bell", "ebb36e", 0.245, 0.81)
    band = [(68, 305), (69.3, 302), (74, 302), (76, 304), (76, 324), (74, 326), (69.3, 326), (68, 324)]
    n = 36
    rings = [
        [(r * sin(tau * (j / n - 0.5)), -79 - r * cos(tau * (j / n - 0.5)), z) for j in range(n)]
        for r, z in band
    ]
    ribbon = sculpt("collar", rings, metal, "neck", cycle=True)
    ribbon.data.materials.append(enamel)
    for face in ribbon.data.polygons:
        if 3 * n <= face.index < 4 * n:
            face.material_index = 1
    # Two interlocked bails. The first is soldered to the front of the ribbon.
    for name, center, R, r in [("loop", (0, -158, 301), 9, 2.15), ("eyelet", (0, -161, 291), 9, 2.1)]:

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
            [[point(tau * j / 14, tau * i / 6) for j in range(14)] for i in range(6)],
            metal,
            "neck",
            cycle=True,
        )
    profile = [
        (249, 0),
        (251, 9),
        (254, 14),
        (259, 18),
        (266, 21),
        (267, 22.5),
        (270, 22.5),
        (271, 21),
        (278, 20),
        (284, 17),
        (289, 11),
        (291, 6),
        (292, 0),
    ]
    lathe("bell", [(z - 5, -171 + max(0, z - 276) * 0.36, r, r) for z, r in profile], 20, chime, "neck")


def goldleaf(bell=False):
    u, v = grid(1536, 384)
    c = wash(0, "ce855c", u * 0 + 1)
    if bell:
        c = wash(c, "ffca75", v * 0 + 1)
        c = wash(c, "ba6744", gauss((v - 0.32) / 0.13))
        c = wash(c, "ffe0a1", gauss((v - 0.455) / 0.06))
        x = (u + 0.25) % 0.5 - 0.25
        c = wash(
            c,
            "381f29",
            soft((0.195 - v) * 110) * soft((0.018 - abs(x)) * 320) + ellipse(x, v - 0.182, 0.045, 0.064, 0.07),
        )
        c = wash(c, "694039", spark(x, v - 0.71, 0.11, 0.162))
        c = wash(c, "1a5856", spark(x, v - 0.71, 0.088, 0.13))
    else:
        a = ((u * 16 + 0.5) % 1) - 0.5
        b = (v - 0.4375) * 16
        c = wash(c, "ffce8c", soft((1.02 - abs(b)) * 12))
        c = wash(c, "15545d", soft((0.68 - abs(b)) * 19))
        c = wash(c, "1f7881", gauss(b / 0.49) * 0.8)
        c = wash(c, "ffd38e", spark(a, b, 0.23, 0.62) + ellipse(abs(a) - 0.49, b, 0.054, 0.113, 0.29))
        c = wash(c, "935248", ellipse(a, b, 0.038, 0.085, 0.25))
    return c


def glaze():
    mats = bpy.data.materials
    for m in list(mats):
        tag = m.name[:2]
        if tag == "01":
            pack(m, slip_map(bpy.data.objects[ROOT + "__body"]))
        elif tag == "02":
            pack(m, face_paint())
        elif tag == "03":
            pack(m, ear_paint())
        elif tag == "04":
            pack(m, nose_paint())
        elif tag in ("05", "06"):
            pack(m, jewel(1 if tag == "05" else -1))
        elif tag in ("08", "09"):
            pack(m, clay_paint({"08": "pedal", "09": "tail"}[tag]))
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
    gallery = bpy.data.collections["02 • Gallery"]

    def finish(obj, mat, name):
        obj.name = name
        obj.data.materials.append(mat)
        obj.users_collection[0].objects.unlink(obj)
        gallery.objects.link(obj)

    def disk(radius, z, height, bevel, mat, name):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=192, radius=radius * 0.001, depth=height * 0.001, location=(0, 0, z * 0.001)
        )
        obj = bpy.context.object
        for f in obj.data.polygons:
            f.use_smooth = len(f.vertices) == 4
        mod = obj.modifiers.new("Soft lip", "BEVEL")
        mod.width = bevel * 0.001
        mod.segments = 4
        obj.modifiers.new("Plinth normals", "WEIGHTED_NORMAL")
        finish(obj, mat, name)

    glaze = pigment("Peacock | satin", "204655", 0.33, 0.35)
    brass = pigment("Vermeil | brushed", "d2945a", 0.285, 0.84)
    stone = pigment("Celadon | fired clay", "a1bab5", 0.54)
    disk(308, -30, 18, 5, glaze, "Foot")
    disk(315, -23, 4, 1.1, brass, "Brass footing")
    disk(321, -15, 13, 3, glaze, "Drum")
    disk(322, -8.75, 2.3, 0.7, brass, "Wire")
    disk(321, -4, 8, 2.8, stone, "Celadon")
    for i, r in enumerate((263, 270, 308)):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=r * 0.001,
            minor_radius=(0.001 if i else 0.00054),
            major_segments=180,
            minor_segments=8,
            location=(0, 0, -0.00022),
        )
        finish(bpy.context.object, brass, "Orbit " + str(i + 1))
    mat = pigment("Atelier | river stone", "1a3545", 0.79)
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -0.03901))
    finish(bpy.context.object, mat, "Infinite sweep")


def view(number):
    camera = bpy.context.scene.camera
    a = number * pi / 4
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 0.787
    at = Vector((5, -4, 296))
    aim(camera, at + Vector((sin(a) * 2000, -cos(a) * 2000, 325)), at)


def render(path):
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def save():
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
    arm = bpy.data.armatures.new("Nacre • articulation")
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
        bone("ear." + side, (s * 112, -82, 459), (s * 196, -60, 599), "head")
        bone("upper_arm." + side, (s * 49, -85, 225), (s * 54, -85, 142), "chest")
        bone("forearm." + side, (s * 54, -85, 142), (s * 40, -103, 33), "upper_arm." + side)
        bone("hand." + side, (s * 40, -103, 33), (s * 40, -149, 15), "forearm." + side)
        bone("thigh." + side, (s * 67, 83, 138), (s * 108, 22, 102), "pelvis")
        bone("shin." + side, (s * 108, 22, 102), (s * 108, 48, 34), "thigh." + side)
        bone("foot." + side, (s * 108, 48, 34), (s * 108, -48, 16), "shin." + side)
    links = [0, 3, 6, 9, 13, 16, 19, 22, 27]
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
            t = v.index // 12 + 1 if v.index < count - 2 else (0 if v.index == count - 2 else 27)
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
            return split("head", joint, ramp((z - 450) / 73))
        if role == "neck":
            return split("neck", "head", ramp((z - 326) / 40))
        return {joint: 1}

    for obj in list(cat.children):
        if obj.type != "MESH":
            continue
        role = obj.name.removeprefix(ROOT + "__")
        obj.parent = rig
        mod = obj.modifiers.new("Pose • Nacre", "ARMATURE")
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
        "head": (17, 8, 4),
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
    rig.animation_data.action.name = "Listening • pose study"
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
        rig.animation_data_create().action = bpy.data.actions["Listening • pose study"]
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
    for pose in ["neutral", "listening"]:
        if pose == "listening":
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
    assert output["neutral"]["joints"] == output["listening"]["joints"]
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


SET = "05 • Nocturne"
CAMERAS = "03 • Lenses"
SHOTS = ("nocturne", "listen", "cameo", "filigree", "backlight", "daybreak")


def build_set():
    """A portable miniature stage. Every reflector sits outside the export root."""
    stage = collection(SET)
    parent = link(stage, "Orrery")
    parent.empty_display_size = 0.05
    parent.scale = (1.13, 1, 1.13)
    matte = pigment("Lacquer | petrol", "063847", 0.6)
    gold = pigment("Lacquer | gold", "ffb563", 0.28, 0.88)
    milk = pigment("Lacquer | pearl", "ffe4af", 0.26, 0.3)
    ink = pigment("Lacquer | abyss", "0e192e", 0.46)
    star = pigment("Lacquer | stardust", "ffdd96", 0.27, 0.37)
    bsdf = star.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Emission Color"].default_value = linear("ffbb54")
    bsdf.inputs["Emission Strength"].default_value = 2.25

    def install(obj, label, mat):
        obj.name = label
        obj.parent = parent
        obj.users_collection[0].objects.unlink(obj)
        stage.objects.link(obj)
        obj.data.materials.append(mat)

    def ring(r, minor, y, z, mat):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=r * 0.001,
            minor_radius=minor * 0.001,
            major_segments=176,
            minor_segments=10,
            location=vec((0, y, z)),
            rotation=(pi / 2, 0, 0),
        )
        install(bpy.context.object, "Orrery • ring", mat)

    def ball(x, y, z, r, mat):
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=20, ring_count=12, radius=r * 0.001, location=vec((x, y, z))
        )
        obj = bpy.context.object
        for p in obj.data.polygons:
            p.use_smooth = True
        install(obj, "Orrery • pearl", mat)

    def board(y, r, z, mat):
        bpy.ops.mesh.primitive_cylinder_add(
            radius=r * 0.001, depth=0.012, vertices=192, location=vec((0, y, z)), rotation=(pi / 2, 0, 0)
        )
        install(bpy.context.object, "Orrery • sky", mat)

    def line(x, y, z, h, r, mat):
        bpy.ops.mesh.primitive_cylinder_add(
            radius=0.001 * r, depth=h * 0.001, vertices=16, location=vec((x, y, z + h / 2))
        )
        install(bpy.context.object, "Orrery • thread", mat)

    def glint(x, y, z, size, mat):
        sections = 8
        points = [(x, y - size * 0.22, z), (x, y + size * 0.22, z)]
        faces = []
        for j in range(sections):
            a = j * tau / sections
            r = size * (0.26 if j % 2 else 1)
            points.append((x + r * cos(a) * 0.71, y, z + r * sin(a)))
            b = 2 + (j + 1) % sections
            faces.extend([(0, j + 2, b), (1, b, j + 2)])
        data = bpy.data.meshes.new("Hand cut star")
        data.from_pydata([vec(p) for p in points], [], faces)
        data.materials.append(mat)
        link(stage, "Orrery • sparkle", data).parent = parent

    board(800, 2200, 560, ink)
    board(565, 436, 382, matte)
    ring(436, 6, 554, 382, gold)
    ring(419, 1.2, 554, 382, gold)
    ring(385, 0.75, 550, 382, star)
    ring(364, 2.8, 550, 382, gold)
    ring(252, 0.9, 550, 382, gold)
    for j in range(48):
        a = tau * j / 48
        if j % 4 == 0:
            glint(400 * cos(a), 550, 382 + 400 * sin(a), 12, star)
        else:
            ball(400 * cos(a), 550, 382 + 400 * sin(a), 2.1, milk)
    rng = np.random.default_rng(23)
    for _ in range(89):
        x = rng.uniform(-520, 520)
        z = rng.uniform(45, 910)
        if abs(x) > 135 or z > 689:
            ball(x, 536, z, rng.uniform(0.6, 1.95), star)
    for j, (x, z, size) in enumerate(
        [(-460, 250, 26), (-407, 493, 44), (-321, 726, 23), (389, 517, 32), (478, 303, 23), (473, 687, 45)]
    ):
        y = 302 + 40 * (j % 3)
        line(x, y, z + size * 0.58, 1080 - z, 0.7, gold)
        glint(x, y, z, size, star if j in [1, 3, 4] else gold)
        for offset, r, material in [(16, 5, gold), (36, 8, milk), (55, 4, gold), (96, 3.5, star)]:
            ball(x, y, z + size + offset, r, material)
    # A bright patch on the wall falls off toward the darker cool edge.
    lamp = bpy.data.lights.new("Peacock bounce", "POINT")
    lamp.energy = 7
    lamp.color = linear("6dfcff")[:3]
    lamp.shadow_soft_size = 0.21
    light = link(stage, lamp.name, lamp)
    light.parent = parent
    light.location = vec((-35, 384, 330))
    stage.hide_render = stage.hide_viewport = True


def portrait(name, configure_only=False):
    scene = bpy.context.scene
    stage = bpy.data.collections[SET]
    stage.hide_render = stage.hide_viewport = name in ("daybreak", "filigree")
    setup = {
        # azimuth, elevation, focus, distance, lens, f-number, focus trim, pose
        "nocturne": (-18, 8, (7, -14, 273), 1660, 66, 4.2, -158, False),
        "listen": (29, 9, (14, -7, 284), 1680, 65, 4.6, -160, True),
        "cameo": (-9, 6, (0, -136, 432), 1200, 78, 4.0, -81, False),
        "filigree": (16, 1, (0, -156, 302), 920, 151, 10, -23, False),
        "backlight": (154, 9, (3, 4, 270), 1660, 64, 4.3, -35, False),
        "daybreak": (-24, 18, (4, -12, 260), 1820, 70, 7.1, -128, True),
    }
    a, e, at, d, f, stop, trim, pose = setup[name]
    if pose and not configure_only:
        turn_study(True)
    if name == "backlight" and not configure_only:
        bpy.data.lights["Halo"].energy = 7
        bpy.data.lights["Silk"].energy = 3
        bpy.data.lights["Apricot key"].energy = 58
        bpy.data.lights["Edge"].energy = 3.2
    a, e = radians(a), radians(e)
    bpy.data.objects["Orrery"].rotation_euler.z = a
    lens = bpy.data.cameras.get(name.title()) or bpy.data.cameras.new(name.title())
    lens.lens = f
    lens.dof.use_dof = True
    lens.dof.focus_distance = (d + trim) * 0.001
    lens.dof.aperture_fstop = stop
    lens.dof.aperture_blades = 9
    camera = bpy.data.objects.get("Plate • " + name) or link(
        bpy.data.collections[CAMERAS], "Plate • " + name, lens
    )
    scene.camera = camera
    aim(camera, Vector(at) + d * Vector((sin(a) * cos(e), -cos(a) * cos(e), sin(e))), at)
    if name == "daybreak" and not configure_only:
        shader = bpy.data.materials["Atelier | river stone"].node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = linear("e6b795")
        shader.inputs["Emission Color"].default_value = linear("f3ceb1")
        shader.inputs["Emission Strength"].default_value = 0.51
    return pose


def photos(args):
    mode, size, samples, *numbers = args
    sc = bpy.context.scene
    sc.render.resolution_x = sc.render.resolution_y = int(size)
    sc.cycles.samples = int(samples)
    sc.cycles.adaptive_threshold = 0.013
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
            if name == "backlight":
                bpy.data.lights["Halo"].energy = 24
                bpy.data.lights["Silk"].energy = 6.2
                bpy.data.lights["Apricot key"].energy = 23
                bpy.data.lights["Edge"].energy = 10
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
    bpy.data.objects["Orrery"].rotation_euler.z = radians(-18)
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
    if OP == "photos":
        photos(ARGS)
        return
    if W == 1 or PROOF:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        anatomy()
    if W == 2 or PROOF:
        refine()
        assert measure() <= 8000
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
