"""UV artwork for the night patrol unit. All maps are built inside the offline Blender process."""

import struct
import zlib

# sRGB chip, metalness, roughness
SURFACES = {
    "Obsidian": ("293347", 0.94, 0.28),
    "Gasket": ("0c121c", 0.13, 0.46),
    "Edge": ("8997a7", 0.9, 0.27),
    "Carbide": ("384153", 0.89, 0.29),
    "Porcelain": ("ebece8", 0.24, 0.25),
    "Wire": ("161e2a", 0.81, 0.29),
    "Brass": ("f1ad5a", 0.92, 0.24),
    "Copper": ("c57d45", 0.84, 0.28),
    "Filament": ("9baaba", 0.65, 0.28),
    "Ice rim": ("b1c5cd", 0.82, 0.29),
    "Carbon": ("202738", 0.63, 0.41),
    "Jaw": ("242e42", 0.82, 0.25),
    "Blue steel": ("354459", 0.93, 0.23),
    "Chrome": ("858d9a", 0.95, 0.22),
    "Lens seal": ("091320", 0.08, 0.40),
    "Nasal seal": ("18131b", 0.18, 0.48),
    "Nasal rim": ("de9751", 0.89, 0.26),
    "Collar braid": ("17161c", 0.74, 0.38),
    "Rolled brass": ("f0b266", 0.95, 0.21),
    "Nose": ("583f39", 0.81, 0.33),
}
# sRGB housing, emitted linear RGB, strength
LIGHTS = {
    "Ion": ("0897b0", (0.003, 0.65, 1), 3.8),
    "Lumen": ("096389", (0.01, 0.68, 1), 1.85),
    "Reticle": ("156879", (0.012, 0.68, 1), 2.25),
    "Signal": ("196077", (0.012, 0.69, 1), 2.25),
    "Amber": ("ff8f31", (1, 0.20, 0.018), 5.6),
    "Collar light": ("ff8d31", (1, 0.27, 0.025), 3.0),
}
PRINTS = {
    "Concha": (768, 512, 0.74, 0.32),
    "Tail panels": (256, 1536, 0.83, 0.28),
    "Scanner": (768, 768, 0.08, 0.16),
    "Bearing": (512, 512, 0.79, 0.28),
    "Chime": (384, 256, 0.85, 0.25),
    "Rump": (1024, 512, 0.92, 0.33),
    "Thigh": (1024, 512, 0.83, 0.31),
    "Cowl": (1024, 512, 0.88, 0.32),
    "Dorsal": (1536, 1024, 0.93, 0.27),
    "Shoulder": (768, 768, 0.91, 0.27),
    "Shin": (768, 768, 0.81, 0.27),
    "Helmet": (1536, 768, 0.89, 0.26),
    "Visor": (1536, 768, 0.53, 0.20),
    "Muzzle": (384, 256, 0.61, 0.31),
}


def srgb(hexcolor):
    def linear(c):
        a = int(c, 16) / 255
        return a / 12.92 if a <= 0.04045 else ((a + 0.055) / 1.055) ** 2.4

    return tuple(linear(hexcolor[i : i + 2]) for i in (0, 2, 4)) + (1,)


def smooth(a, lo, hi):
    t = np.clip((a - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def tint(c, d, t):
    t = t[..., None]
    return np.asarray(c, dtype="f") * (1 - t) + np.asarray(d, dtype="f") * t


def iris(u, v):
    x, y = u - 0.5, v - 0.5
    r = np.hypot(x, y)
    a = np.arctan2(y, x)
    # Multiple rings of radial fibre optics around a vertical, lens-shaped aperture.
    fibres = 0.34 * np.sin(157 * a + 72 * r) + 0.19 * np.sin(93 * a - 24 * r) + 0.16 * np.cos(53 * a)
    strength = 0.77 + fibres * 0.36 + 0.08 * np.sin(200 * r)
    c = tint([102, 230, 189], [2, 116, 163], smooth(r, 0.065, 0.28)) * strength[..., None]
    c = tint(c, [10, 255, 249], smooth(abs(r - 0.249), 0.018, 0.004))
    c = tint(c, [5, 25, 40], smooth(r, 0.255, 0.285))
    c = tint(c, [3, 9, 18], smooth(r, 0.28, 0.42))
    for radius, size in [(0.207, 0.0025), (0.286, 0.0045), (0.305, 0.002)]:
        c = tint(c, [39, 217, 227], smooth(abs(r - radius), size * 1.5, size))
    c = tint(c, [120, 255, 234], (abs(r - 0.227) < 0.011) & (np.cos(64 * a) > 0.3))
    c = tint(c, [252, 167, 62], (abs(r - 0.348) < 0.014) & (abs(y) < 0.035))
    pupil = abs(x) * 9.7 + (y / 0.207) ** 2
    c = tint(c, [226, 245, 182], smooth(pupil, 1.17, 1.00))
    c = tint(c, [1, 4, 10], smooth(pupil, 1, 0.94))
    for cx, cy, rad in [(-0.09, 0.116, 0.028), (-0.053, 0.155, 0.011), (0.12, -0.12, 0.009)]:
        c = tint(c, [224, 255, 255], smooth(np.hypot(x - cx, y - cy), rad, rad - 0.003))
    return c


def bearing(u, v):
    x, y = u - 0.5, v - 0.5
    r = np.hypot(x, y)
    a = np.arctan2(x, y)
    c = tint([27, 35, 49], [68, 80, 94], 0.35 + 0.27 * np.sin(3 * a + 2 * r) + 0.14 * np.cos(312 * r))
    for radius, width, color in [
        (0.375, 0.044, [18, 23, 33]),
        (0.347, 0.007, [210, 146, 66]),
        (0.275, 0.004, [123, 140, 161]),
        (0.434, 0.024, [90, 111, 129]),
    ]:
        c = tint(c, color, abs(r - radius) < width)
    c = tint(c, [212, 225, 230], (abs(r - 0.38) < 0.023) & (np.cos(60 * a) > 0.4))
    c = tint(c, [225, 150, 50], (abs(r - 0.37) < 0.049) & (np.cos(3 * a) > 0.962))
    # Stencilled unit number on the rotating cover.
    for centre, digit in [(-0.092, 0), (0.095, 9)]:
        x0 = x - centre
        f = (np.abs(x0) < 0.069) & (np.abs(y) < 0.14) & (np.abs(x0) + np.abs(y) < 0.174)
        q = (np.abs(x0) < 0.031) & (np.abs(y) < 0.104)
        if digit == 9:
            q = (q & (y > 0.02)) | ((x0 < 0.032) & (y < -0.019) & (y > -0.104))
        c = tint(c, [241, 183, 81], f & ~q)
    return c


def livery(name, u, v):
    if name == "Scanner":
        return iris(u, v)
    if name == "Bearing":
        return bearing(u, v)
    if name == "Concha":
        x = (u - 0.001) / 0.998 * 11 - 2
        z = (v - 0.001) / 0.998 * 6 - 1
        r = abs(x - 0.5)
        c = tint([102, 47, 25], [230, 140, 57], (0.5 + 0.4 * np.cos(6.28 * x) + 0.1 * np.sin(60 * z)))
        inside = (r < 0.37) & (z > 0.28) & (z < 3.43) & (z > r * 1.8 - 0.03)
        vent = ((z - r * 0.39) * 5) % 1
        c = tint(c, [25, 24, 32], inside & (vent < 0.7))
        c = tint(c, [55, 64, 73], inside & (vent < 0.24))
        return tint(c, [236, 159, 84], (r > 0.456) & (r < 0.485))
    if name == "Tail panels":
        w = abs(u * 8 % 1 - 0.5)
        z = ((v - 0.001) / 0.998 * 10) % 1
        c = tint([26, 33, 45], [60, 75, 86], 0.2 + 0.35 * w + 0.13 * np.cos(20 * z))
        c = tint(c, [11, 18, 24], (w > 0.449) | (abs(z - 0.75) < 0.014))
        return tint(c, [152, 164, 170], (abs(w - 0.35) < 0.02) & (abs(z - 0.6) < 0.073))
    if name == "Chime":
        x = (u - 0.5) * tau
        slot = (np.abs(x) < 0.049) & (v < 0.36) | (((x / 0.12) ** 2 + ((v - 0.31) / 0.064) ** 2) < 1)
        return tint([221, 139, 64], [20, 12, 15], slot)
    if name == "Muzzle":
        holes = np.hypot(((u + 0.07) * 14) % 1 - 0.5, (v * 7) % 1 - 0.5)
        return tint([83, 97, 113], [13, 22, 30], (holes < 0.13) & (abs(v - 0.52) < 0.22))
    x = abs(u - 0.5)
    carbon = [18, 26, 40]
    blue = [53, 68, 89]
    metal = [130, 148, 167]
    gold = [230, 151, 50]
    black = [7, 12, 22]
    wash = 0.27 + 0.10 * np.cos(4 * pi * u) + 0.07 * np.sin(8 * pi * v)
    c = tint(carbon, blue, wash)

    def ink(test, col):
        nonlocal c
        c = tint(c, col, test)

    def line(d, width, paint=metal):
        ink(abs(d) < width, paint)

    def channel(d, width=0.003):
        line(d, width * 1.8, black)
        line(d - width * 1.7, width * 0.31, metal)

    def screws(cx, cy, rx=0.005):
        r = np.hypot(x - cx, (v - cy) * 0.52)
        ink(r < rx * 1.2, black)
        ink((r < rx) & (r > rx * 0.74), metal)
        ink(r < rx * 0.4, blue)

    if name == "Visor":
        c = tint([9, 15, 25], [42, 56, 75], (np.cos(5 * pi * v) + 1) * 0.26)
        line(x - 0.255 - 0.12 * (v - 0.5), 0.007, black)
        line(x - 0.28 - 0.12 * (v - 0.5), 0.0025, gold)
        ink((abs(v - 0.505) < 0.038) & (x > 0.31) & (x < 0.455) & ((x * 47 + 3 * v) % 1 < 0.42), metal)
    elif name == "Helmet":
        # Cut lines radiate from the convergence of the brow.
        edge = 0.07 + 0.32 * (v - 0.69)
        ink(x < edge, [41, 55, 77])
        channel(x - edge)
        channel(x - 0.16 + 0.12 * (v - 0.71))
        line(x - edge + 0.009, 0.002, gold)
        ink((v > 0.73) & (v < 0.78) & (x < 0.041) & (abs(v - 0.737 - 1.1 * x) < 0.009), [220, 226, 219])
        ink((v > 0.78) & (v < 0.818) & (x < 0.021) & (abs(v - 0.786 - 1.1 * x) < 0.009), gold)
        ink((x > 0.24) & (x < 0.295) & (v > 0.715) & (v < 0.82) & ((x * 90 + v * 9) % 1 < 0.5), black)
        screws(0.132, 0.749)
        screws(0.037, 0.85)
        channel(x - 0.405 - 0.15 * (v - 0.82))
        line(x - 0.475, 0.005, gold)
    elif name in ("Rump", "Dorsal"):
        inner = 0.46 - 0.19 * abs(v - 0.44)
        ink(x > inner, blue)
        channel(x - inner)
        line(x - inner - 0.007, 0.0017, gold)
        channel(x - 0.306 - 0.065 * np.sin(14 * v))
        channel(x - 0.195 + 0.056 * np.sin(14 * v))
        line(x - 0.487, 0.003, metal)
        rake = abs(x - 0.455) + 0.02 * abs(v - 0.38)
        ink((rake < 0.021) & (((v * 39 + x * 5) % 1) < 0.58), black)
        ink((v > 0.465) & (v < 0.50) & (x > 0.22) & (x < 0.29) & ((x * 87 + v * 7) % 1 < 0.47), gold)
        for cx, cy in [(0.283, 0.439), (0.356, 0.564), (0.358, 0.347), (0.175, 0.634)]:
            screws(cx, cy)
    else:
        # Ceramic-to-metal breaks on the lower limbs and on the folded hind chassis.
        edge = 0.108 + 0.082 * np.sin(10 * v)
        channel(x - edge, 0.004)
        line(x - edge + 0.014, 0.0029, gold)
        ink((x < edge - 0.016), blue)
        channel(x - 0.322 - 0.05 * np.sin(11 * v))
        line(x - 0.472, 0.004, metal)
        ink((x > 0.383) & (x < 0.451) & ((v * 22 + 1.8 * x) % 1 < 0.55), black)
        for y in (0.28, 0.48, 0.56, 0.79, 0.875):
            screws(0.234, y, 0.008)
            screws(0.358, y, 0.007)
        if name == "Shin":
            channel(v - 0.604 + 0.14 * x)
            ink((abs(v - 0.56) < 0.024) & (x < 0.086) & ((x * 57 - v * 9) % 1 < 0.53), gold)
        elif name == "Cowl":
            ink((v < 0.69) & (x < 0.092) & ((x * 63 - 3 * v) % 1 < 0.42), gold)
    return c + 1.4 * np.sin(4200 * v + np.cos(46 * u))[..., None]


def paint_map(name, w, h):
    # Generate the map in scanline strips to bound working memory on the desk.

    def chunk(tag, raw):
        return struct.pack(">I", len(raw)) + tag + raw + struct.pack(">I", zlib.crc32(tag + raw))

    blocks = []
    for y in range(0, h, 96):
        u, v = np.meshgrid(
            (np.arange(w, dtype="f") + 0.5) / w, 1 - (np.arange(y, min(y + 96, h), dtype="f") + 0.5) / h
        )
        rgb = livery(name, u, v)
        blocks.extend(b"\x00" + row.tobytes() for row in np.clip(rgb, 1, 255).astype("uint8"))
    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(blocks), 6))
        + chunk(b"IEND", b"")
    )
    path = Path("/tmp") / ("d09-" + name.replace(" ", "-") + ".png")
    path.write_bytes(data)
    img = bpy.data.images.load(str(path), check_existing=False)
    img.pack()
    img.filepath_raw = "//maps/" + path.name
    path.unlink()
    return img


def paint():
    for m in list(bpy.data.materials):
        if not m.users:
            continue
        name = m.name
        bs = m.node_tree.nodes["Principled BSDF"]
        plugs = bs.inputs
        if name in PRINTS:
            w, h, metal, rough = PRINTS[name]
            tex = m.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = paint_map(name, w, h)
            tex.location = (-465, 340)
            m.node_tree.links.new(tex.outputs["Color"], plugs["Base Color"])
            if name == "Scanner":
                m.node_tree.links.new(tex.outputs["Color"], plugs["Emission Color"])
                plugs["Emission Strength"].default_value = 1.28
                plugs["Coat Weight"].default_value = 0.62
                plugs["Coat Roughness"].default_value = 0.10
        elif name in LIGHTS:
            chip, rgb, power = LIGHTS[name]
            plugs["Base Color"].default_value = srgb(chip)
            plugs["Emission Color"].default_value = (*rgb, 1)
            plugs["Emission Strength"].default_value = power
            metal, rough = 0.11, 0.23
        else:
            chip, metal, rough = SURFACES[name]
            plugs["Base Color"].default_value = srgb(chip)
        if name in ("Helmet", "Porcelain", "Nose", "Shoulder", "Jaw", "Visor", "Dorsal"):
            plugs["Coat Weight"].default_value = 0.32
            plugs["Coat Roughness"].default_value = 0.19
        plugs["Metallic"].default_value = metal
        plugs["Roughness"].default_value = rough
        m.metallic = metal
        m.roughness = rough
        m.diffuse_color = plugs["Base Color"].default_value
    # Accessories should stay independently paintable, including seals and trim.
    groups = {}
    for obj in bpy.data.objects[ROOT].children_recursive:
        if obj.type != "MESH":
            continue
        key = obj.name.removeprefix(N)
        group = "eyes" if key in ("eye_l", "eye_r") else key if key in ("nose", "collar") else "coat"
        slots = groups.setdefault(group, set())
        slots.update(obj.data.materials[p.material_index].as_pointer() for p in obj.data.polygons)
    assert set(groups) == {"eyes", "nose", "collar", "coat"}
    assert len(set.union(*groups.values())) == sum(map(len, groups.values()))
    bpy.ops.file.pack_all()
    print("D09 PRINTS", len(bpy.data.images), len(bpy.data.materials))
