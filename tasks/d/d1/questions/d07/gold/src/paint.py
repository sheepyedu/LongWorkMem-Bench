# All animal maps are generated in material UV space. RGB tuples here are sRGB.
import struct
import zlib
import bpy
import numpy as np
from math import pi, tau

if __name__ != "__main__":
    from .sculpt import OUT, SKULL, material


def mix(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


def png(name, pixels):
    # Store the same 8-bit sRGB texels in Blender and in the GLB.
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    h, w = pixels.shape[:2]
    raw = np.clip(pixels[::-1] + 0.5, 0, 255).astype("uint8")
    body = b"".join(b"\0" + row.tobytes() for row in raw)
    header = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(body, 8))
        + chunk(b"IEND", b"")
    )
    (OUT / "assets" / (name + ".png")).write_bytes(data)


def uv(w, h):
    return np.meshgrid((np.arange(w, dtype="f") + 0.5) / w, (np.arange(h, dtype="f") + 0.5) / h)


def wisps(x, y, seed=42):
    """Directional broken strokes from two correlated noise fields."""
    rng = np.random.default_rng(seed)
    bank = rng.normal(size=(512, 512)).astype("f")

    def sample(u, v):
        i, j = np.floor(u).astype(int), np.floor(v).astype(int)
        a, b = u - i, v - j

        def lookup(dx, dy):
            return bank[(j + dy) % 512, (i + dx) % 512]

        return (1 - b) * ((1 - a) * lookup(0, 0) + a * lookup(1, 0)) + b * (
            (1 - a) * lookup(0, 1) + a * lookup(1, 1)
        )

    return sample(x, y) + 0.43 * sample(x * 1.7 + 10, y * 1.9)


def paint_face():
    u, v = uv(1536, 768)
    theta = (u - 0.5) * tau

    def rule(col):
        return np.interp(
            v,
            np.linspace(0, 1, len(SKULL) + 2),
            [SKULL[0][col]] + [row[col] for row in SKULL] + [SKULL[-1][col]],
        )

    z = rule(0)
    xx = rule(3) * np.sin(theta)
    x = np.abs(xx)
    a = np.abs(theta)

    def blob(cx, cz, rx, rz):
        return np.exp(-(((x - cx) / rx) ** 2) - ((z - cz) / rz) ** 2)

    # Comb hair away from the nose in a fan, then bend the temple strokes to the ears.
    angle = np.arctan2(z - 349, xx)
    length = np.hypot(z - 349, xx)
    hair = wisps(angle * 142 + 3 * np.sin(length / 13 + angle * 4), length * 0.28)
    strokes = wisps(theta * 105 + (z - 420) * 0.11, z * 0.23)
    hair = np.where(a > 1.5, strokes, hair)
    front = np.clip((1.75 - a) * 2, 0, 1)
    edge = 1.24 - 0.28 * np.clip((z - 385) / 45, 0, 1) + 0.09 * np.cos(z / 7) + 0.035 * hair
    glaze = blob(59, 407, 34, 31) * 0.9 + blob(0, 392, 30, 42) * 0.57
    mask = np.clip((edge - a + 0.5) * 0.9, 0, 1) * np.clip((425 - z + hair * 3) / 37 + glaze, 0, 1)
    mask = np.maximum(mask, blob(40, 382, 52, 48) * front)
    base = mix(
        (228, 196, 151),
        (165, 121, 87),
        0.1 + 0.68 * blob(69, 436, 46, 33) + 0.46 * blob(70, 350, 47, 28),
    )
    base = mix(base, (250, 234, 205), np.clip((345 - z) / 32, 0, 1))
    col = mix(base, (54, 32, 27), mask * 1.46)
    col = mix(col, (23, 14, 15), front * (0.82 * blob(35, 381, 49, 34) + 0.48 * blob(0, 354, 44, 29)))
    col = mix(col, (140, 94, 69), front * (0.52 * blob(48, 412, 24, 8) + 0.26 * blob(0, 377, 6, 22)))
    col = mix(col, (25, 16, 21), front * (0.82 * blob(44, 386, 34, 17)))
    col = mix(col, (209, 163, 119), front * (0.43 * blob(46, 362, 23, 4) + 0.4 * blob(26, 401, 11, 5)))
    col = mix(col, (194, 152, 119), front * (0.63 * blob(23, 334, 24, 15)))
    col = mix(col, (255, 225, 193), front * 0.9 * blob(0, 309, 45, 13))
    for i in range(3):
        for j in range(4):
            col = mix(
                col, (35, 21, 22), front * blob(14 + 6 * j + 3 * i, 341 - i * 4.5 + 0.6 * j, 1.6, 1.35)
            )
    crest = blob(75, 433, 28, 26) * np.clip((a - 0.55) * 2, 0, 1)
    col = mix(col, (65, 43, 38), crest * 0.84)
    png("Mask", col + hair[..., None] * (6.6 + 0.031 * col))


def paint_iris():
    u, v = uv(512, 384)
    x = (u - 0.5) * 68 + 1.9
    y = (v - 0.5) * 54 + 0.6
    a = np.arctan2(y, x)
    r = np.hypot(x, y)
    fiber = wisps(a * 51 + np.sin(0.85 * r + a * 8) * 0.27, r * 0.19)
    fleck = (
        np.cos(a * 76 + np.sin(a * 21) * 3 + r * 0.65) * 0.5 + np.cos(131 * a + r * 0.33) * 0.3 + fiber
    )
    col = mix((31, 88, 148), (84, 201, 242), 0.48 - 0.025 * y + 0.12 * fleck)
    col = mix(col, (181, 243, 252), 0.45 * np.exp(-(((r - 12 + fiber * 0.5) / 2.1) ** 2)))
    col = mix(col, (18, 67, 124), np.clip((r - 14.4 + fiber * 0.54) / 5, 0, 0.8))
    col = mix(col, (9, 21, 39), np.clip((r - 17.7) / 1.9, 0, 1))
    col = mix(col, (83, 124, 143), np.clip((r - 21) / 6, 0, 0.6))
    pupil = (x / 10.5) ** 2 + np.abs(y / 17.8) ** 1.65
    col = mix(col, (4, 7, 17), (1.09 - pupil) * 9)
    col = mix(col, (4, 13, 30), np.clip((y - 3) / 12, 0, 0.78))
    col = mix(col, (139, 200, 244), np.exp(-(((x + 1) / 10) ** 2) - ((y - 7) / 5) ** 2) * 0.18)
    png("Glacier", col)


def paint_coat():
    for name, start, end, bias, scale in [
        ("Cashmere", (248, 229, 195), (164, 116, 84), 0.12, 0.76),
        ("Ivory bib", (248, 229, 195), (164, 116, 84), 0.12, 0.76),
        ("Stockings", (237, 211, 179), (66, 45, 41), 0.0, 0.22),
        ("Fawn", (241, 216, 184), (172, 128, 93), 0.03, 0.54),
        ("Mittens", (105, 72, 58), (48, 32, 34), 0.22, 0.35),
        ("Sable", (99, 70, 57), (45, 30, 33), 0.12, 0.17),
    ]:
        u, v = uv(256, 256)
        side = 0.5 + 0.5 * np.cos(u * tau)
        f = wisps(u * 93 + 2 * np.cos(v * 5 + u * tau), v * 15)
        weight = bias + scale * side
        if name in ("Cashmere", "Ivory bib"):
            weight += 0.1 * np.cos(u * 4 * pi) ** 2 * np.clip(1 - v * 1.9, 0, 1)
            bib = np.clip((v - 0.29) * 3.2, 0, 1) * np.clip((0.29 - side + 0.03 * f) * 5, 0, 1)
            weight -= 0.18 * bib
            if name == "Ivory bib":
                weight -= 0.04 * (v - 0.56)
        if name == "Stockings":
            weight += np.clip((0.62 - v + 0.028 * f) * 2.2, 0, 0.91)
            weight += 0.14 * np.clip((v - 0.52) * 5, 0, 1)
            weight -= 0.13 * np.clip((v - 0.56) * 6, 0, 1) * side
        if name == "Fawn":
            weight += 0.45 * np.clip((0.39 - v) * 3, 0, 1)
        if name == "Sable":
            weight += 0.78 * v
        if name == "Mittens":
            weight += 0.45 * (1 - v)
            for fold in (-0.095, 0, 0.095):
                weight += 0.7 * np.exp(-(((u - 0.5 - fold) / 0.012) ** 2) - ((v - 0.49) / 0.21) ** 2)
        png(name, mix(start, end, weight) + f[..., None] * 4.9)
    u, v = uv(384, 448)
    x, z = u * 125 + 20, v * 145 + 390
    grain = wisps((x - z * 0.43) * 1.5, z * 0.26)
    core = ((x - 82 - (z - 451) * 0.58) / 34) ** 2 + ((z - 451) / 65) ** 2
    pink = mix((184, 106, 89), (66, 39, 39), 0.15 + core * 0.87 + grain * 0.049)
    pink = mix(
        pink,
        (231, 192, 154),
        np.exp(-(((x - 66 - 0.63 * (z - 436)) / 11) ** 2) - ((z - 434) / 23) ** 2)
        * (0.72 + grain * 0.14),
    )
    png("Velvet", pink + grain[..., None] * 7)
    png("Seal", mix((93, 59, 47), (41, 26, 30), v + 0.16) + grain[..., None] * 5)
    u, v = uv(256, 128)
    base = mix((159, 67, 30), (243, 151, 80), v * 0.65)
    hole = ((np.abs(u - 0.5) - 0.087) / 0.033) ** 2 + ((v - 0.24) / 0.077) ** 2
    cut = (
        np.clip((0.266 - v) * 90, 0, 1)
        * np.clip((v - 0.214) * 90, 0, 1)
        * np.clip((0.087 - np.abs(u - 0.5)) * 140, 0, 1)
    )
    png("Chime", mix(base, (27, 12, 10), np.maximum(cut, (1 - hole) * 12)))


def enamel():
    # Eight small engraved compass stars on the patinated front of the collar.
    u, v = uv(1024, 256)
    x = ((u * 16 + 0.5) % 1 - 0.5) * 26
    y = (v - 0.41667) * 96
    radius = np.sqrt(np.abs(x) / 4.35) + np.sqrt(np.abs(y) / 6.1)
    dot = np.hypot(13 - np.abs(x), y)
    gold = np.maximum((1.14 - radius) * 9, (1.18 - dot) * 5)
    edge = np.clip((np.abs(y) - 6.1) * 4, 0, 1)
    png("Patina", mix((17, 77, 79), (242, 160, 79), np.maximum(gold, edge)))


def shader(name, rgb, rough, metal=0, map_name=None, grain=0, sheen=0):
    m = material(name)
    nodes = m.node_tree.nodes
    link = m.node_tree.links.new
    p = nodes.get("Principled BSDF")
    if not map_name:
        p.inputs["Base Color"].default_value = (*rgb, 1)
    m.diffuse_color = (*rgb, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    p.inputs["Sheen Weight"].default_value = sheen
    if map_name:
        tex = nodes.new("ShaderNodeTexImage")
        tex.location = (-570, 350)
        tex.image = bpy.data.images.load(str(OUT / "assets" / (map_name + ".png")), check_existing=True)
        tex.image.pack()
        tex.image.filepath = "//maps/" + map_name + ".png"
        link(tex.outputs[0], p.inputs["Base Color"])
    if grain:
        coords = nodes.new("ShaderNodeTexCoord")
        coords.location = (-980, -160)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-740, -160)
        noise.inputs["Scale"].default_value = grain
        noise.inputs["Detail"].default_value = 2.6
        link(coords.outputs["Object"], noise.inputs["Vector"])
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-440, -120)
        bump.inputs["Strength"].default_value = 0.36
        bump.inputs["Distance"].default_value = 0.00034
        link(noise.outputs[0], bump.inputs["Height"])
        link(bump.outputs[0], p.inputs["Normal"])
        if name.startswith("Mail ") or name in ("Kraft", "Liner", "Flute"):
            fibers = nodes.new("ShaderNodeMixRGB")
            fibers.blend_type = "MULTIPLY"
            fibers.location = (-295, 385)
            fibers.inputs[0].default_value = 0.38
            if map_name:
                link(tex.outputs[0], fibers.inputs[1])
            else:
                fibers.inputs[1].default_value = (*rgb, 1)
            paper = nodes.new("ShaderNodeMath")
            paper.operation = "MULTIPLY"
            paper.inputs[1].default_value = 1.83
            paper.location = (-550, 100)
            link(noise.outputs[0], paper.inputs[0])
            link(paper.outputs[0], fibers.inputs[2])
            link(fibers.outputs[0], p.inputs["Base Color"])
    return p


def paint():
    paint_face()
    paint_iris()
    paint_coat()
    for name in [
        "Cashmere",
        "Ivory bib",
        "Stockings",
        "Sable",
        "Fawn",
        "Mittens",
        "Mask",
        "Velvet",
        "Seal",
    ]:
        shader(name, (1, 1, 1), 0.64, map_name=name, grain=960, sheen=0.065)
    p = shader("Glacier", (1, 1, 1), 0.165, map_name="Glacier")
    p.inputs["Specular IOR Level"].default_value = 0.29
    p.inputs["Coat Weight"].default_value = 0.12
    p.inputs["Coat Roughness"].default_value = 0.105
    shader("Truffle", (0.067, 0.023, 0.026), 0.34, grain=1480)
    shader("Lash", (0.014, 0.007, 0.008), 0.53)
    shader("Umber", (0.012, 0.004, 0.005), 0.54)
    shader("Porcelain", (0.82, 0.69, 0.51), 0.39)
    shader("Spun copper", (0.62, 0.244, 0.092), 0.218, 0.84)
    shader("Chime", (1, 1, 1), 0.245, 0.71, "Chime")
    enamel()
    shader("Patina", (1, 1, 1), 0.27, 0.48, "Patina")
    shader("Kraft", (0.53, 0.295, 0.133), 0.82, grain=490)
    shader("Flute", (0.36, 0.181, 0.056), 0.77, grain=270)
    shader("Liner", (0.64, 0.40, 0.191), 0.82, grain=510)
    for suffix in ["front", "back", "left", "right"]:
        shader("Mail " + suffix, (1, 1, 1), 0.83, map_name=suffix, grain=480)
