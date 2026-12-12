"""Original parametric paint. Values are sRGB in the paint functions.
All maps are embedded PNGs, used directly by Blender and the glTF exporter.
"""

import struct
import zlib

LUT = np.random.default_rng(71831).normal(0, 1, (512, 512)).astype("f")


def noise(x, y):
    i, j = np.floor(x).astype("i"), np.floor(y).astype("i")
    s, t = x - i, y - j
    t = t * t * (3 - 2 * t)
    a = LUT[j % 512, i % 512] * (1 - s) + LUT[j % 512, (i + 1) % 512] * s
    b = LUT[(j + 1) % 512, i % 512] * (1 - s) + LUT[(j + 1) % 512, (i + 1) % 512] * s
    return a + (b - a) * t


def sat(x):
    return np.clip(x, 0, 1)


def fade(x, a, b):
    w = sat((x - a) / (b - a))
    return w * w * (3 - 2 * w)


def blend(p, q, f):
    c = np.asarray(p, dtype="f")
    return c + (np.asarray(q, dtype="f") - c) * np.asarray(f, dtype="f")[..., None]


def light(p, v):
    return np.asarray(p) + v[..., None]


def spot(x, y, cx, cy, rx, ry):
    return np.exp(-(((x - cx) / rx) ** 2) - ((y - cy) / ry) ** 2)


def mask(u, v, hair):
    # Reconstruct skull coordinates from the UV rings. Gradients flow from
    # the bridge over the forehead and outward toward the zygomatic arches.
    z = 291 + 232 * v
    a = tau * (u - 0.5)
    w = np.interp(z, [q[0] for q in SKULL], [q[1] for q in SKULL])
    x = np.abs(w * np.sin(a))
    face = fade(np.cos(a), -0.12, 0.36)

    x = x + hair * 2.3
    z = z + (hair * 0.88 + 1.1 * noise(u * 29, v * 15))
    # Cream eye cups and swept silver cheeks over a shaded smoke ground.
    p = blend([103, 84, 67], [168, 149, 116], fade(z, 516, 345))
    p = blend(p, [210, 194, 165], fade(z, 416, 332) * face)
    p = blend(p, [240, 223, 195], face * spot(x, z, 70, 405, 52, 27))
    p = blend(p, [192, 131, 76], face * spot(x, z, 6, 391, 25, 41))
    p = blend(p, [243, 216, 171], face * 0.80 * spot(x, z, 50, 443, 40, 11))
    # Forehead M, central spear and the narrow pencil lines of the tabby mask.
    for k, width, bottom, skew in [
        (0, 5, 438, 0.08),
        (16, 5, 453, 0.11),
        (31, 6, 448, 0.31),
        (49, 8, 460, 0.39),
        (74, 6, 450, 0.42),
        (99, 9, 437, 0.52),
    ]:
        line = k + skew * (z - 455) + 4 * np.sin((z + k * 3) / 17)
        if k == 0:
            line = 0
        taper = fade(z, bottom, bottom + 22)
        d = np.abs(x - line)
        p = blend(p, [52, 42, 39], face * taper * fade(d, width * 1.85, 0))
    p = blend(
        p, [42, 31, 27], face * 0.88 * fade(abs(z - 454 + abs(x - 20) * 0.87), 7, 2) * fade(x, 35, 25)
    )
    # Eye liner and the two sweeping charcoal cheek marks.
    d = np.sqrt(((x - 55) / 36) ** 2 + ((z - 419 - (x - 55) * 0.10) / 25) ** 2)
    p = blend(p, [40, 29, 24], face * fade(d, 1.22, 0.95))
    for start, low, up, width in [(73, 424, 0.45, 7), (84, 398, 0.28, 6), (81, 373, 0.15, 4)]:
        h = low + up * (x - start) - 6 * np.sin((x - start) * 0.069)
        p = blend(
            p,
            [56, 41, 32],
            face * fade(x, start - 14, start + 18) * fade(abs(z - h), width * 1.6, width * 0.16),
        )
    # Twin reverse stripes continue behind the ears.
    return blend(p, [53, 47, 45], (1 - face) * fade(np.cos(12 * a + 2 * v + hair * 0.6), 0.12, 0.98) * 0.78)


def fur(name, u, v):
    a = (u - 0.5) * tau
    flow = u + 0.013 * np.sin(a * 3 + v * 2) + 0.0025 * np.sin(a * 6 + v * 6) + noise(14 * u, 4 * v) * 0.002
    if name == "Lynx mask":
        flow = u - 0.07 * np.sin(a * 2) * np.tanh((0.54 - v) * 2)
    hair = (
        0.50 * noise(flow * 457, v * 21)
        + 0.65 * noise(flow * 953 + 32, v * 34)
        + 0.38 * noise(flow * 228, v * 11)
        + 0.23 * noise(flow * 1133, v * 74)
    )
    x = u + 0.0023 * hair
    f = v + 0.012 * hair
    if name == "Lynx mask":
        p = mask(u, v, hair)
    elif name == "Smoke mantle":
        theta = abs(a)
        h = (np.cos(a) + 1) * 0.5
        p = blend([203, 186, 155], [113, 102, 95], h)
        p = blend(p, [67, 57, 55], fade(theta, 0.63, 0.10))
        p = blend(p, [226, 208, 173], fade(f, 0.26, 0.06))
        z = f - 0.055 * np.cos(2 * a) + 0.017 * np.cos(5 * a) + 0.018 * noise(u * 12, v * 9)
        for i in range(8):
            y = 0.225 + i * 0.091
            line = abs(z - y - 0.015 * np.cos(i * 7 + theta * 3))
            t = fade(theta, 2.24 + 0.25 * sin(i * 3), 1.04)
            p = blend(p, [44, 37, 34], t * fade(line, 0.049, 0.01) * 0.98)
    elif name == "Smoke rings":
        z = v + 0.024 * np.sin(3 * a + v * 27) + 0.01 * np.sin(9 * a + v * 32) + 0.017 * hair
        p = blend([178, 162, 141], [105, 93, 83], 0.5 + 0.5 * np.cos(a))
        p = blend(p, [51, 45, 42], fade(np.cos(6.5 * tau * z), -0.24, 0.74))
        p = blend(p, [45, 41, 40], fade(z, 0.805, 0.864))
        p = blend(p, [220, 205, 173], fade(z, 0.859, 0.971))
    elif name == "Brindled flanks":
        h = f + 0.075 * np.sin(a + 0.8)
        p = blend([184, 156, 126], [121, 110, 101], v)
        p = blend(p, [61, 49, 41], fade(np.cos(h * 24 + 2 * np.sin(a * 2 + v)), 0.10, 0.96) * 0.88)
    elif name in ("Spats", "Mittens"):
        p = blend([206, 175, 134], [139, 121, 102], v)
        p = blend(p, [67, 54, 48], fade(np.cos(28 * f + 1.2 * np.cos(2 * a)), 0.0, 0.9) * 0.91)
        p = blend(p, [237, 224, 201], fade(f, 0.43, 0.275))
    elif name == "Velvet ear":
        t = abs(a)
        p = blend([117, 103, 86], [41, 31, 31], v)
        edge = 1.12 - abs(v - 0.45) * 1.21
        p = blend(p, [208, 178, 137], fade(t + hair * 0.05, edge + 0.44, edge) * fade(v, 1, 0.85))
        p = blend(p, [52, 36, 35], fade(t + hair * 0.1, edge + 0.12, edge) * fade(v, 0.93, 0.75))
        q = blend([81, 51, 47], [185, 112, 94], fade(v, 0.21, 0.7))
        p = blend(p, q, fade(t + hair * 0.06, edge - 0.055, edge - 0.25) * fade(v, 0.91, 0.71))
        p = blend(p, [180, 157, 135], 0.82 * spot(abs(u - 0.5), v, 0.5, 0.45, 0.073, 0.2))
    elif name == "Frost pads":
        p = blend([231, 220, 197], [243, 231, 212], v)
        for row in range(3):
            for col in range(5):
                ctr = 0.398 + 0.049 * col + 0.012 * (row % 2)
                p = blend(p, [89, 69, 59], 0.88 * spot(x, f, ctr, 0.427 + row * 0.085, 0.009, 0.024))
    elif name == "Fawn bib":
        p = blend([243, 229, 200], [158, 127, 91], fade(abs(a), 0.34, 1.66))
        p = blend(p, [68, 52, 40], fade(abs(a), 1.52, 2.9) * 0.72)
    else:
        ends = {
            "Fawn locks": ([151, 112, 79], [241, 221, 182]),
            "Ivory locks": ([193, 159, 121], [250, 240, 216]),
            "Guard ash": ([72, 60, 50], [176, 161, 133]),
            "Guard sable": ([54, 43, 38], [109, 95, 84]),
            "Sable": ([29, 20, 16], [68, 51, 41]),
            "Ear pencil": ([55, 40, 33], [18, 16, 15]),
            "Winter cream": ([212, 191, 161], [249, 237, 218]),
            "Honey bridge": ([201, 146, 99], [172, 113, 69]),
        }
        p = blend(*ends[name], fade(f, 0, 1))
    return light(p, 23 * hair + 5.2 * noise(600 * u, v * 159) + 6 * noise(47 * u, 15 * v))


def gemstones(u, v):
    x = (u - 0.5) * 63
    z = (v - 0.5) * 63
    r = np.hypot(x, z)
    a = np.arctan2(z, x)
    ray = noise(38 * a, r * 0.18) + 0.45 * noise(a * 97, r * 0.32)
    p = blend([224, 170, 73], [73, 143, 107], fade(r + ray * 0.68, 8, 19))
    p = light(p, 14 * ray + 21 * np.sin(2 * r + ray * 0.56) - z * 2)
    p = blend(p, [12, 27, 21], fade(r + ray * 0.32, 16.7, 21.4))
    p = blend(p, [4, 10, 11], fade((x / 8.3) ** 2 + ((z - 1.7) / 16.8) ** 2, 1.12, 0.93))
    p = blend(p, [54, 97, 109], fade(z, 2, 20) * 0.74)
    p = blend(p, [241, 255, 250], fade(((x + 5) / 3.1) ** 2 + ((z - 8.3) / 3.8) ** 2, 1.16, 0.76))
    p = blend(p, [255, 243, 214], 0.91 * spot(x, z, 7, -8, 1.42, 1.5))
    return p


def paint_map(name, w, h):
    # Generate the map in scanline strips to bound working memory on the desk.

    def chunk(tag, raw):
        return struct.pack(">I", len(raw)) + tag + raw + struct.pack(">I", zlib.crc32(tag + raw))

    blocks = []
    for y in range(0, h, 96):
        u, v = np.meshgrid(
            (np.arange(w, dtype="f") + 0.5) / w, 1 - (np.arange(y, min(y + 96, h), dtype="f") + 0.5) / h
        )
        if name == "Tourmaline":
            rgb = gemstones(u, v)
        elif name == "Hammered bell":
            x = (u - 0.5) * 6.28
            dark = np.maximum(
                fade(abs(x), 0.067, 0.028) * fade(v, 0.33, 0.28),
                fade((x / 0.13) ** 2 + ((v - 0.29) / 0.066) ** 2, 1.25, 0.91),
            )
            rgb = blend([230, 150, 88], [39, 22, 15], dark)
        else:
            rgb = fur(name, u, v)
        blocks.extend(b"\x00" + row.tobytes() for row in np.clip(rgb, 1, 255).astype("uint8"))
    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(blocks), 6))
        + chunk(b"IEND", b"")
    )
    path = Path("/tmp") / ("d06-" + name.replace(" ", "-") + ".png")
    path.write_bytes(data)
    img = bpy.data.images.load(str(path), check_existing=False)
    img.pack()
    img.filepath_raw = "//maps/" + path.name
    path.unlink()
    return img


def textured(m, bs, img):
    tree = m.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.location = (-620, 295)
    tree.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
    if m.name not in ("Tourmaline", "Hammered bell"):
        bump = tree.nodes.new("ShaderNodeBump")
        bump.location = (-275, -95)
        bump.inputs["Strength"].default_value = 0.39
        bump.inputs["Distance"].default_value = 0.0019
        tree.links.new(tex.outputs["Color"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
        bs.inputs["Sheen Weight"].default_value = 0.26
        bs.inputs["Sheen Roughness"].default_value = 0.54
        bs.inputs["Sheen Tint"].default_value = (0.68, 0.56, 0.41, 1)


def textile(m, bs, color):
    # Object-space fine weave and cross-grain figuring on the curved trim.
    t = m.node_tree
    f = t.nodes.new("ShaderNodeTexCoord")
    f.location = (-1060, 100)
    mapping = t.nodes.new("ShaderNodeVectorMath")
    mapping.operation = "MULTIPLY"
    mapping.location = (-850, 110)
    t.links.new(f.outputs["Object"], mapping.inputs[0])
    wood = m.name == "Oiled walnut"
    mapping.inputs[1].default_value = (3, 17, 144) if wood else (275, 275, 300)
    tex = t.nodes.new("ShaderNodeTexNoise")
    tex.location = (-620, 80)
    tex.inputs["Scale"].default_value = 1.4
    tex.inputs["Roughness"].default_value = 0.68
    tex.inputs["Detail"].default_value = 4 if wood else 2
    tex.inputs["Distortion"].default_value = 0.3
    t.links.new(mapping.outputs[0], tex.inputs["Vector"])
    ramp = t.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-370, 240)
    for stop, k, pos in zip(ramp.color_ramp.elements, [0.35, 1.72], [0.26, 0.73]):
        stop.position = pos
        stop.color = (*(q * k for q in color), 1)
    t.links.new(tex.outputs[0], ramp.inputs[0])
    t.links.new(ramp.outputs[0], bs.inputs["Base Color"])
    bump = t.nodes.new("ShaderNodeBump")
    bump.location = (-300, -75)
    bump.inputs["Distance"].default_value = 0.00045 if wood else 0.0028
    bump.inputs["Strength"].default_value = 0.38
    t.links.new(tex.outputs[0], bump.inputs["Height"])
    t.links.new(bump.outputs[0], bs.inputs["Normal"])


def paint():
    solids = {
        "Kohl": ((0.012, 0.008, 0.006), 0.48, 0),
        "Waterline": ((0.083, 0.039, 0.025), 0.20, 0),
        "Nostril": ((0.029, 0.009, 0.01), 0.58, 0),
        "Rose leather": ((0.43, 0.14, 0.112), 0.46, 0),
        "Silver silk": ((0.88, 0.77, 0.61), 0.52, 0.05),
        "Copper": ((0.57, 0.225, 0.082), 0.32, 0.84),
        "Rose gold": ((0.88, 0.503, 0.237), 0.24, 0.92),
        "Brass": ((0.72, 0.39, 0.112), 0.29, 0.83),
        "Oiled walnut": ((0.21, 0.07, 0.025), 0.37, 0),
        "Petrol twill": ((0.012, 0.105, 0.126), 0.83, 0),
        "Linen": ((0.53, 0.35, 0.189), 0.72, 0),
        "Midnight piping": ((0.011, 0.034, 0.052), 0.47, 0),
        "Pale welt": ((0.07, 0.291, 0.287), 0.52, 0),
        "Flax thread": ((0.63, 0.47, 0.215), 0.58, 0),
    }
    dims = {
        "Smoke mantle": (1024, 768),
        "Lynx mask": (1536, 768),
        "Smoke rings": (512, 1024),
        "Velvet ear": (512, 512),
        "Tourmaline": (512, 512),
        "Mittens": (512, 512),
        "Fawn bib": (640, 512),
        "Brindled flanks": (512, 512),
    }
    for m in list(bpy.data.materials):
        if not m.use_nodes or not m.users:
            continue
        bs = m.node_tree.nodes.get("Principled BSDF")
        name = m.name
        if name in solids:
            color, rough, metal = solids[name]
            bs.inputs["Base Color"].default_value = (*color, 1)
            m.diffuse_color = (*color, 1)
            if name in ("Oiled walnut", "Petrol twill", "Linen"):
                textile(m, bs, color)
        else:
            rough, metal = 0.72, 0
            if name == "Tourmaline":
                rough = 0.22
                bs.inputs["Coat Weight"].default_value = 0.3
                bs.inputs["Coat Roughness"].default_value = 0.11
            if name == "Hammered bell":
                rough, metal = 0.28, 0.79
            img = paint_map(name, *dims.get(name, (320, 256)))
            textured(m, bs, img)
        bs.inputs["Roughness"].default_value = rough
        bs.inputs["Metallic"].default_value = metal
    bpy.ops.file.pack_all()
    print("D06 PAINT", len(bpy.data.images))
