# All animal maps are generated in material UV space. RGB tuples here are sRGB.
import struct
import zlib
import bpy
import numpy as np
from math import tau

if __name__ != "__main__":
    from .sculpt import OUT, material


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


CYAN = (0.004, 0.77, 1)
AMBER = (1, 0.22, 0.034)
INK = (9, 15, 22)
ICE = (220, 243, 240)
MINT = (21, 237, 245)
GOLD = (220, 129, 67)
STEEL = (71, 91, 107)


def line(x, y, a, b, c, d, width):
    t = np.clip(((x - a) * (c - a) + (y - b) * (d - b)) / ((a - c) ** 2 + (b - d) ** 2), 0, 1)
    return np.hypot(x - a - t * (c - a), y - b - t * (d - b)) < width


def serial(x, y):
    # Stencil 09. The cuts line up with the plate index marks.
    result = False
    for dx, zero in [(-0.22, True), (0.22, False)]:
        u = x - dx
        for a, b, c, d in [
            (-0.126, -0.218, -0.126, 0.22),
            (0.126, -0.218, 0.126, 0.22),
            (-0.09, 0.254, 0.09, 0.254),
            (-0.09, -0.252, 0.09, -0.252),
            (0.094, 0.253, 0.126, 0.22),
            (0.094, -0.253, 0.126, -0.22),
            (-0.094, 0.253, -0.126, 0.22),
            (-0.094, -0.253, -0.126, -0.22),
        ]:
            mark = line(u, y, a, b, c, d, 0.043)
            result |= mark if zero else mark & ((u > 0) | (y > 0) | (y < -0.212))
        if not zero:
            result |= line(u, y, -0.119, 0, 0.119, 0, 0.043)
    return result


def iris():
    u, v = uv(640, 544)
    x, y = 80 * (u - 0.5) + 1, 68 * (v - 0.5)
    r, a = np.hypot(x, y), np.arctan2(y, x)
    fiber = np.cos(a * 93 + np.sin(6 * a) + np.sin(r * 0.65) * 0.24) * 0.11 + 0.12 * np.sin(
        183 * a + 0.06 * r
    )
    base = mix((5, 39, 67), (24, 210, 235), 0.86 - 0.023 * y + fiber)
    base = mix(base, (3, 27, 44), np.clip((r - 16) / 6, 0, 1))
    base = mix(base, MINT, (abs(r - 18) < 0.51) & (np.cos(7 * a + 0.7) > 0.05))
    base = mix(base, (108, 248, 255), (r > 14) & (r < 16.3) & (np.cos(50 * a) > 0.42))
    base = mix(base, (12, 84, 102), abs(r - 12.1) < 0.48)
    pupil = (x / 6.95) ** 2 + abs(y / 18.8) ** 1.48
    base = mix(base, (2, 7, 13), (1.1 - pupil) * 19)
    base = mix(base, (0, 4, 9), np.clip((r - 19.8) / 3, 0, 1))
    png("Iris", base)


def dial(name):
    u, v = uv(512, 512)
    x, y = u * 2 - 1, v * 2 - 1
    a, r = np.arctan2(y, x), np.hypot(x, y)
    scale = {"Nine": 0.66, "Antenna": 0.56, "Rotor": 0.58}[name]
    r = r / scale
    x, y = x / scale, y / scale
    base = mix((20, 27, 40), (49, 62, 75), y * 0.4 + 0.5)
    base = mix(base, STEEL, abs(r - 0.82) < 0.05)
    base = mix(base, GOLD, (abs(r - 0.83) < 0.062) & (np.sin(a * 4) > 0.8))
    base = mix(base, ICE, (abs(r - 0.7) < 0.036) & (np.cos(a * 52) > 0.58))
    if name == "Nine":
        base = mix(base, ICE, serial(x * 1.05, y * 1.05))
        base = mix(base, GOLD, (np.abs(y + 0.42) < 0.023) & (abs(x) < 0.3))
        base = mix(base, MINT, (np.abs(y - 0.40) < 0.025) & (abs(x) < 0.205) & (np.cos(x * 41) > -0.42))
    else:
        base = mix(base, (7, 14, 22), r < 0.61)
        base = mix(base, GOLD, abs(r - 0.56) < 0.031)
        base = mix(base, MINT, (abs(r - 0.4) < 0.08) & (np.cos(a * 3 + 0.3) < 0.86))
        base = mix(base, ICE, (r < 0.20))
    png(name, base)


def panels():
    iris()
    u, v = uv(256, 256)
    base = mix((246, 245, 241), (218, 226, 237), v)
    for k in [3, 7]:
        base = mix(base, (64, 75, 84), (abs(u - k / 14) < 0.009) & (v > 0.23) & (v < 0.75))
    png("Porcelain", base)
    u, v = uv(320, 640)
    x = u - 0.5
    base = mix((14, 22, 35), (51, 73, 97), abs(x) * 1.8)
    base = mix(base, GOLD, (abs(x) > 0.28) & (abs(x) < 0.31))
    for h in (0.30, 0.45, 0.60, 0.75, 0.90):
        base = mix(base, (3, 8, 15), abs(v - h + 0.19 * abs(x)) < 0.041)
        base = mix(base, STEEL, abs(v - h + 0.19 * abs(x) + 0.029) < 0.01)
        base = mix(base, MINT, (abs(x) < 0.064) & (abs(v - h) < 0.015))
    base = mix(base, ICE, serial(x * 1.55, (v - 0.155) * 3.25))
    png("Service panel", base)
    base = mix((18, 25, 37), STEEL, abs(x) * 1.5)
    for h in [0.34, 0.43, 0.52, 0.61]:
        base = mix(base, INK, abs(v - h - 0.29 * abs(x)) < 0.027)
        base = mix(base, MINT if h == 0.61 else STEEL, abs(v - h - 0.29 * abs(x)) < 0.014)
    base = mix(base, GOLD, serial(x * 1.96, (v - 0.769) * 4.5))
    png("Strut", base)
    u, v = uv(512, 512)
    x, y = u - 0.5, v - 0.5
    r = np.hypot(x * 1.13, y)
    a = np.arctan2(y, 1.13 * x)
    base = mix((13, 21, 30), (37, 53, 69), r * 2)
    base = mix(base, STEEL, (abs(r - 0.275) < 0.008))
    base = mix(base, GOLD, (abs(r - 0.232) < 0.015) & (np.cos(3 * a) > 0.07))
    base = mix(base, MINT, (abs(r - 0.184) < 0.015) & (np.sin(24 * a) > -0.15))
    base = mix(base, ICE, (1.42 * abs(x) + abs(y) < 0.135))
    base = mix(base, INK, (1.42 * abs(x) + abs(y) < 0.076))
    png("Receiver", base)
    for name in ("Nine", "Rotor", "Antenna"):
        dial(name)
    u, v = uv(512, 512)
    x, y = u - 0.5, v - 0.5
    # Helmet insignia and two inset registration pins.
    base = mix((14, 23, 33), (47, 61, 80), abs(x) * 1.8 + 0.12)
    base = mix(base, (7, 12, 20), abs(x) + 0.4 * (0.5 - y) < 0.31)
    base = mix(base, GOLD, abs(abs(x) - 0.113 - 0.40 * y) < 0.009)
    base = mix(base, MINT, (abs(x) * 4 + abs(y - 0.1) < 0.16))
    base = mix(base, ICE, (abs(x) * 4 + abs(y - 0.1) < 0.07))
    base = mix(base, (184, 197, 202), serial(x * 4.5, (y - 0.337) * 4.5))
    png("Compass", base)
    base = mix((10, 15, 27), STEEL, abs(y) * 0.5)
    for i in range(4):
        yy = 0.27 - i * 0.115
        base = mix(base, INK, line(x, y, -0.32, yy - 0.14, 0.25, yy + 0.035, 0.043))
        base = mix(
            base, MINT if i < 2 else STEEL, line(x, y, -0.30, yy - 0.135, 0.21, yy + 0.027, 0.017)
        )
    png("Louvers", base)
    base = mix((15, 20, 32), STEEL, abs(y) + 0.11)
    base = mix(base, GOLD, (abs(y - 0.21 + 0.36 * x) < 0.032) & (x > 0.05))
    base = mix(base, (4, 12, 18), (abs(y + 0.22 + 0.24 * x) < 0.06) & (x > 0.01))
    base = mix(base, MINT, (abs(y + 0.22 + 0.24 * x) < 0.027) & (x > 0.01) & (np.sin(x * 65) > -0.45))
    png("Intake", base)
    base = mix((12, 18, 29), (55, 73, 80), np.cos((x - 0.52 * y) * 121) ** 2 * 0.75)
    base = mix(base, (17, 170, 185), abs(np.sin(39 * (y + 0.48 * x))) < 0.15)
    png("Sonar", base)
    base = mix((220, 222, 217), (163, 187, 192), abs(x) * 1.6)
    base = mix(base, STEEL, abs((abs(x) - 0.21 * y) - 0.214) < 0.007)
    base = mix(base, INK, abs(x) + abs(y - 0.06) * 0.78 < 0.158)
    base = mix(base, GOLD, abs(abs(x) + abs(y - 0.06) * 0.78 - 0.101) < 0.015)
    base = mix(base, MINT, abs(x) + abs(y - 0.06) * 0.78 < 0.047)
    png("Escutcheon", base)
    base = mix((178, 72, 21), (239, 142, 60), v)
    base = mix(base, INK, (abs(x) < 0.111) & (abs(y + 0.277) < 0.024))
    base = mix(base, INK, ((abs(x) - 0.11) / 0.038) ** 2 + ((y + 0.277) / 0.075) ** 2 < 1)
    png("Jingle", base)
    u, v = uv(1024, 192)
    x, y = u - 0.5, (v - 0.4167) * 6
    trim = mix((16, 21, 25), (56, 42, 39), abs(y) * 1.2)
    trim = mix(trim, GOLD, (abs(y) > 0.35) | (abs(np.sin(u * tau * 12)) < 0.086))
    trim = mix(trim, ICE, serial(x * 8, (y + 0.008) * 1.16))
    trim = mix(trim, GOLD, (np.abs(y) < 0.2) & (np.abs(x) > 0.06) & (np.cos(196 * x + y * 2) > 0.38))
    png("Code", trim)


def shader(name, color, rough=0.28, metal=0, emission=None, power=0, texture=False):
    m = material(name)
    tree = m.node_tree
    p = tree.nodes["Principled BSDF"]
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*color, 1)
    if not texture:
        p.inputs["Base Color"].default_value = (*color, 1)
    else:
        node = tree.nodes.new("ShaderNodeTexImage")
        node.location = (-510, 280)
        node.image = bpy.data.images.load(str(OUT / "assets" / (name + ".png")))
        node.image.pack()
        node.image.filepath = "//maps/" + name + ".png"
        tree.links.new(node.outputs[0], p.inputs["Base Color"])
        if emission == "map":
            tree.links.new(node.outputs[0], p.inputs["Emission Color"])
    if emission and emission != "map":
        p.inputs["Emission Color"].default_value = (*emission, 1)
    p.inputs["Emission Strength"].default_value = power
    return p


def paint():
    panels()
    black = (0.017, 0.026, 0.042)
    graphite = (0.040, 0.061, 0.087)
    ivory = (0.76, 0.81, 0.82)
    copper = (0.69, 0.255, 0.085)
    shader("Basalt", graphite, 0.31, 0.94)
    shader("Plastron", ivory, 0.28, 0.18)
    shader("Pulse", (0.008, 0.14, 0.18), 0.24, 0.35, CYAN, 2.1)
    shader("Signal", (0.01, 0.15, 0.18), 0.26, 0.25, CYAN, 2.8)
    shader("Tip", (0.18, 0.052, 0.012), 0.29, 0.4, AMBER, 2.7)
    shader("Gasket", (0.007, 0.010, 0.016), 0.54, 0.11)
    shader("Undercoat", (0.014, 0.019, 0.031), 0.47, 0.16)
    shader("Edge", (0.20, 0.27, 0.335), 0.27, 0.89)
    shader("Graphite", graphite, 0.27, 0.84)
    shader("Armour", (0.030, 0.043, 0.068), 0.275, 0.91)
    shader("Dome", (0.017, 0.033, 0.058), 0.245, 0.91)
    shader("Obsidian", black, 0.27, 0.52)
    shader("Coupler", (0.007, 0.008, 0.016), 0.40, 0.34)
    shader("Titanium", (0.4, 0.56, 0.65), 0.31, 0.74)
    shader("Bronze", copper, 0.28, 0.88)
    shader("Collar copper", copper, 0.215, 0.86)
    shader("Bell band", (0.045, 0.015, 0.008), 0.3, 0.68)
    shader("Porcelain", ivory, 0.28, 0.15, texture=True)
    shader("Chin", (0.61, 0.69, 0.72), 0.32, 0.2)
    shader("Sole", (0.021, 0.028, 0.033), 0.55, 0.1)
    shader("Toe trim", (0.25, 0.33, 0.39), 0.25, 0.77)
    shader("Ivory rim", (0.40, 0.50, 0.53), 0.23, 0.52)
    shader("Nose ceramic", (0.018, 0.016, 0.022), 0.24, 0.4)
    shader("Nose edge", (0.32, 0.095, 0.044), 0.29, 0.85)
    shader("Lip", (0.008, 0.010, 0.017), 0.46)
    shader("Eye well", (0.009, 0.016, 0.024), 0.31, 0.65)
    shader("Eye black", (0.004, 0.007, 0.012), 0.29, 0.43)
    shader("Eye edge", (0.19, 0.265, 0.298), 0.23, 0.82)
    shader("Limbus", (0.015, 0.12, 0.15), 0.24, 0.3, CYAN, 1.15)
    shader("Iris", (0.09, 0.53, 0.59), 0.21, 0.13, "map", 1.15, True)
    for name, metal, glow in [
        ("Nine", 0.58, 0.15),
        ("Rotor", 0.5, 0.38),
        ("Antenna", 0.49, 0.42),
        ("Strut", 0.72, 0.36),
        ("Service panel", 0.76, 0.35),
        ("Receiver", 0.73, 0.32),
        ("Louvers", 0.43, 0.84),
        ("Sonar", 0.53, 0.39),
        ("Intake", 0.74, 0.16),
        ("Compass", 0.73, 0.4),
        ("Code", 0.55, 0.06),
        ("Jingle", 0.82, 0),
        ("Escutcheon", 0.21, 0),
    ]:
        shader(name, (0.16, 0.21, 0.23), 0.28, metal, "map" if glow else None, glow, True)
