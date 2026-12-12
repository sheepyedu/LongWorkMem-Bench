"""The window seat. Build a separate, removable set in millimetres."""

from random import Random
from shape import (
    bpy,
    bmesh,
    V,
    Matrix,
    X,
    Y,
    Z,
    tau,
    pi,
    radians,
    cos,
    sin,
    axis,
    angles,
    paint,
    linear,
    group,
)


def textured(name, colors, scale, strength, distance, rough):
    m = paint(name, colors[0], rough)
    nt = m.node_tree

    def node(kind, x, y=100):
        n = nt.nodes.new("ShaderNode" + kind)
        n.location = (x, y)
        return n

    def link(a, output, b, input):
        nt.links.new(a.outputs[output], b.inputs[input])

    pos = node("TexCoord", -1120)
    mult = node("VectorMath", -915)
    mult.operation = "MULTIPLY"
    mult.inputs[1].default_value = scale
    link(pos, "Object", mult, 0)
    noise = node("TexNoise", -700)
    noise.inputs["Scale"].default_value = 1
    noise.inputs["Detail"].default_value = 3
    link(mult, 0, noise, 0)
    ramp = node("ValToRGB", -440)
    for f, k, c in zip(ramp.color_ramp.elements, [0.29, 0.71], colors):
        f.position = k
        f.color = (*linear(c), 1)
    link(noise, "Fac", ramp, 0)
    shader = nt.nodes["Principled BSDF"]
    link(ramp, 0, shader, 0)
    bump = node("Bump", -404, -170)
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    link(noise, "Fac", bump, "Height")
    link(bump, "Normal", shader, "Normal")
    return m


class Batch:
    """Batch ornaments by craft and collection, independently of the skinned prop."""

    def __init__(self, name, collection):
        self.name, self.collection = name, collection
        self.v, self.faces, self.index, self.mats = [], [], [], []

    def face(self, f, m):
        if m not in self.mats:
            self.mats.append(m)
        self.faces.append(f)
        self.index.append(self.mats.index(m))

    def ring(self, points):
        i = len(self.v)
        self.v.extend([V(p) * 0.001 for p in points])
        return list(range(i, len(self.v)))

    def loft(self, rings, m, end=True):
        prev = None
        for k, points in enumerate(rings):
            ring = self.ring(points)
            if prev is None:
                if end:
                    self.face(ring[::-1], m[0] if isinstance(m, list) else m)
            else:
                for j in range(len(ring)):
                    self.face(
                        [prev[j - 1], prev[j], ring[j], ring[j - 1]], m[k - 1] if isinstance(m, list) else m
                    )
            prev = ring
        if end:
            self.face(ring, m[-1] if isinstance(m, list) else m)

    def box(self, c, d, m, a=0):
        x, y, z = [q * 0.5 for q in d]
        R = Matrix.Rotation(radians(a), 3, "Z")
        self.loft(
            [
                [V(c) + R @ V((u * x, v * y, t * z)) for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
                for t in [-1, 1]
            ],
            m,
        )

    def lathe(self, c, profile, m, n=32):
        self.loft([[V(c) + V((r * cos(a), r * sin(a), z)) for a in angles(n)] for z, r in profile], m)

    def tube(self, line, r, m, sides=7):
        p = list(map(V, line))
        rings = []
        ref = Z
        for i, c in enumerate(p):
            u, v = axis(p[min(i + 1, len(p) - 1)] - p[max(i - 1, 0)], ref)
            ref = v
            size = r[i] if isinstance(r, list) else r
            rings.append([c + size * (u * cos(a) + v * sin(a)) for a in angles(sides)])
        self.loft(rings, m)

    def bead(self, c, rx, ry, rz, m, angle=0, n=9):
        R = Matrix.Rotation(angle, 3, "Z")
        self.loft(
            [
                [V(c) + R @ V((rx * s * cos(a), ry * s * sin(a), rz * h)) for a in angles(n)]
                for h, s in [(-0.92, 0.4), (-0.54, 0.84), (0, 1), (0.55, 0.84), (0.92, 0.4)]
            ],
            m,
        )

    def finish(self, bevel=0, smooth=False, shadow=True):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.v, [], self.faces)
        for mat in self.mats:
            me.materials.append(mat)
        for f, j in zip(me.polygons, self.index):
            f.material_index = j
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(me)
        bm.free()
        me.update()
        ob = bpy.data.objects.new(self.name, me)
        group(self.collection).objects.link(ob)
        ob.visible_shadow = shadow
        if bevel:
            b = ob.modifiers.new("Eased edges", "BEVEL")
            b.width = bevel * 0.001
            b.segments = 3
            b.harden_normals = True
        if smooth:
            for face in me.polygons:
                face.use_smooth = len(face.vertices) == 4
        return ob


SEAT = "02 | Window seat"
LIB = "03 | Reading nook"
GLASS = "04 | Orchard"


def seat():
    fabric = textured("Herringbone | fjord", ("0c4149", "2d6b71"), (990, 620, 800), 0.35, 0.00068, 0.9)
    fabric.node_tree.nodes["Principled BSDF"].inputs["Sheen Weight"].default_value = 0.115
    side = paint("Gusset | spruce", "16464d", 0.85)
    trim = paint("Cord | marigold", "f1b954")
    bisque = paint("Silk | warm white", "ffe6a6")
    aqua = paint("Thread | blue mist", "65abaa")
    leaf = paint("Thread | sea grass", "38948d")
    saffron = paint("Thread | pumpkin", "f38e3c")
    center = V((34, -34, 0))

    def rect(w, h, r, z):
        return [
            center + V((sx * (w - r) + r * cos(a), sy * (h - r) + r * sin(a), z))
            for k, (sx, sy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)])
            for a in [(k + j / 10) * pi / 2 for j in range(11)]
        ]

    def outline(inset, z):
        return rect(388 - inset, 360 - inset, 101 - inset, z)

    pad = Batch("Velvet | curved bolster", SEAT)
    pad.loft(
        [
            outline(i, z)
            for i, z in [
                (27, -55),
                (9, -52),
                (2, -45),
                (0, -28),
                (2, -14),
                (6, -7),
                (14, -2),
                (28, -0.08),
                (44, -0.08),
            ]
        ],
        [side, side, side, fabric, fabric, fabric, fabric, fabric, fabric],
    )
    pad.finish(smooth=True)
    b = Batch("Piping | couch stitch", SEAT)
    for inset, z, size, m in [(0, -28, 2.4, trim), (7, -5, 1.85, aqua), (29, 0.05, 1.22, trim)]:
        line = outline(inset, z)
        b.tube(line + line[:1], size, m)
    for k in range(4):
        w, h = [354, 326][k % 2], [326, 354][k % 2]
        R = Matrix.Rotation(k * pi / 2, 3, "Z")
        for n in range(-int((w - 70) / 12), int((w - 70) / 12) + 1):
            b.tube([center + R @ V((n * 12 + q, h, 0.25)) for q in (-3, 3)], 0.65, bisque, 5)
    b.finish(smooth=True)
    b = Batch("Embroidered | orange blossom", SEAT)
    for j, (x, y, angle) in enumerate(
        [(-250, -317, 0.33), (316, -319, 2.5), (-245, 249, -0.52), (313, 249, -2.5)]
    ):
        c = V((x, y, 0.5))
        R = Matrix.Rotation(angle, 3, "Z")
        for sign in (-1, 1):
            d = V((sign * 30, 2, 0))
            b.tube([c + R @ V((sign * t, 0.0028 * t * t, 0)) for t in [8, 24, 43, 62]], 0.82, leaf, 5)
            for i in range(3):
                for s in (-1, 1):
                    p = c + R @ V((sign * (23 + 14 * i), s * 4 + 1 + i * 3, 0))
                    b.bead(
                        p,
                        9 - i * 1.2,
                        2.5,
                        0.68,
                        aqua if s > 0 else leaf,
                        angle + 0.16 + sign * s * 0.54,
                        6,
                    )
        for a in angles(7):
            b.bead(c + V((10 * cos(a), 10 * sin(a), 0.19)), 7.7, 3.3, 0.84, bisque, a, 7)
        b.bead(c, 5.6, 5.6, 1.22, saffron)
    for x, y in [
        (-175, -333),
        (-145, -350),
        (216, -337),
        (247, -344),
        (-296, -241),
        (371, -220),
        (363, -192),
        (-331, -216),
    ]:
        for a in (0, pi / 2):
            b.bead((x, y, 0.29), 5.2, 0.93, 0.65, trim, a, 5)
    b.finish(smooth=True)


def architecture():
    elm = textured("Sill | chestnut", ("925131", "d89955"), (2, 64, 70), 0.22, 0.00095, 0.46)
    sash = paint("Sash | oat milk", "f3deae", 0.44)
    pine = paint("Sash | deep pine", "356266", 0.48)
    gilt = paint("Edge | aged gold", "d9a852", 0.36, 0.59)
    b = Batch("Sill | honey elm", SEAT)
    b.box((0, 0, -80), (2240, 952, 50), elm)
    b.box((0, 26, -129), (2210, 863, 48), pine)
    b.box((0, 25, -113), (2212, 877, 11), gilt)
    b.box((0, 57, -721), (2400, 767, 1140), pine)
    b.finish(4.2)
    b = Batch("French casement | daylight", GLASS)
    for c, d, m in [
        ((0, 443, -11), (3100, 75, 88), sash),
        ((0, 416, 9), (3100, 34, 12), gilt),
        ((0, 425, 48), (3100, 60, 31), sash),
        ((0, 453, 562), (3200, 42, 46), sash),
    ]:
        b.box(c, d, m)
    for x in [-1360, -815, -226, 564, 1109]:
        b.box((x, 452, 612), (51, 47, 1210), sash)
        b.box((x, 428, 612), (27, 18, 1210), sash)
    b.finish(3)


def library():
    paper = textured("Paper | deckle", ("d0a46e", "f9dfae"), (13, 12, 470), 0.15, 0.00036, 0.88)
    bronze = paint("Foil | old gold", "efc365", 0.34, 0.51)
    titles = [
        ("Atlas", "954130", 294, 194, 55, -7),
        ("Pomology", "2f5260", 251, 182, 39, 6),
        ("Poems", "d19345", 211, 139, 31, -10),
    ]
    z = -55
    for i, (name, tint, w, d, h, angle) in enumerate(titles):
        ob = Batch(name, LIB)
        cloth = paint("Bookcloth | " + name, tint, 0.77)
        R = Matrix.Rotation(radians(angle), 3, "Z")

        def part(x, y, dz, size, m):
            ob.box(V((584 - i * 8, 207 - i * 6, z)) + R @ V((x, y, dz)), size, m, angle)

        for dz in (2, h - 2):
            part(0, 0, dz, (w, d, 4), cloth)
        part(0, 0, h / 2, (w - 9, d - 10, h - 8), paper)
        part(0, -d / 2 + 2, h / 2, (w, 7, h), cloth)
        for x in (w / 2 - 22, -w / 2 + 22, w / 2 - 28, -w / 2 + 28):
            part(x, -d / 2 - 1.7, h / 2, (2, 1, h - 4), bronze)
        for k in range(-2, 3):
            part(k * 12, -d / 2 - 1.7, h / 2, (5, 1, 10 - abs(k) * 3), bronze)
        ob.finish(1)
        z += h
    b = Batch("Stoneware | tea for one", LIB)
    ivory = paint("Stoneware | milk glaze", "f7e8cc", 0.26, 0, 0.34)
    indigo = paint("Stoneware | blue band", "235158", 0.33, 0, 0.3)
    c = V((552, 203, z))
    b.lathe(
        c,
        [
            (0, 31),
            (6, 31),
            (11, 39),
            (18, 45),
            (52, 49),
            (58, 49),
            (67, 49),
            (73, 49),
            (75, 47),
            (74, 45),
            (17, 39),
            (13, 30),
        ],
        [indigo, ivory, ivory, ivory, indigo, ivory, indigo, bronze, ivory, ivory, ivory],
        40,
    )
    tea = paint("Tea | amber", "8d4013", 0.12, 0, 0.81)
    b.lathe(c, [(55, 43), (62, 44)], tea)
    b.tube(
        [c + V((45 + 25 * sin(k * pi / 18), 0, 41 + 21 * cos(k * pi / 18))) for k in range(19)],
        5.7,
        ivory,
        10,
    )
    b.finish(smooth=True)


def leaf(b, base, end, width, colors, roll):
    diff = V(end) - base
    side = Matrix.Rotation(roll, 3, diff) @ axis(diff)[0]
    bend = V((0, 0, diff.length * 0.21))
    mid = []
    for t, size in [(0.0, 0.16), (0.18, 0.76), (0.42, 1), (0.7, 0.75), (0.96, 0.16), (1, 0.035)]:
        center = base + diff * t + bend * sin(pi * t)
        row = b.ring(
            [center + side * width * q * size + Z * (1 - abs(q)) * width * 0.28 * size for q in [-1, 0, 1]]
        )
        if mid:
            for j in (0, 1):
                b.face([mid[j], row[j], row[j + 1], mid[j + 1]], colors[j])
        mid = row


def foliage():
    rng = Random(187)
    ceramic = paint("Cachepot | celadon", "92c6ab", 0.34, 0, 0.4)
    clay = paint("Biscuit | earth", "b4653f")
    soil = paint("Loam | umber", "543931")
    fern = [
        paint("Citrus | " + str(i), code)
        for i, code in enumerate(["224233", "306450", "528642", "9cb44e", "96ba70"])
    ]
    c = V((-448, 121, -55))
    b = Batch("Cachepot | celadon", LIB)
    b.lathe(
        c,
        [
            (0, 82),
            (9, 84),
            (12, 82),
            (18, 66),
            (72, 78),
            (79, 79),
            (85, 82),
            (129, 86),
            (132, 88),
            (148, 88),
            (151, 83),
            (148, 79),
            (106, 75),
        ],
        [clay, clay, clay, ceramic, clay, ceramic, ceramic, clay, ceramic, ceramic, ceramic, clay],
    )
    b.lathe(c, [(122, 76), (130, 78)], soil)
    b.finish(smooth=True)
    b = Batch("Citrus | in bloom", LIB)
    ivory = paint("Blossom | silk", "fff0cb")
    orange = paint("Citrus | kumquat", "f19324", 0.5, 0, 0.2)
    for n, (x, y, h) in enumerate(
        [(49, 37, 516), (-99, 52, 414), (83, -53, 351), (-92, -58, 307), (-12, 10, 495), (66, 71, 398)]
    ):

        def stem(t):
            return c + V((x * (0.19 + 0.81 * t) + 12 * sin(t * 5), y * t, 120 + (h - 120) * t))

        b.tube([stem(i / 9) for i in range(10)], [6 - 0.57 * i for i in range(10)], fern[0])
        for i in range(9):
            t = (i + 1) / 10
            s = stem(t)
            a = i * 2.4 + n * 1.72
            length = rng.uniform(55, 97)
            d = V((cos(a), sin(a), 0))
            k = rng.choice([0, 1, 1, 2])
            leaf(
                b,
                s,
                s + d * length + Z * (i * 7 - 21),
                length * 0.34,
                fern[k : k + 2],
                rng.uniform(-0.7, 0.7),
            )
            if (n + i) % 7 == 2 and i > 1:
                p = s + d * 46 - Z * 17
                b.tube([s, s + d * 28, p], 1.5, fern[1])
                b.bead(p, 21, 21, 24, orange, n=12)
            if (n + i) % 4 == 1:
                for a in angles(5):
                    b.bead(s + V((8 * cos(a), 8 * sin(a), 3)), 6, 3.5, 3, ivory, a, 6)
    b.finish()


def outdoors():
    rng = Random(547)

    # Perspective layers below the sill line: a distant town, orchard and near leaves.
    def wash(name, c, glow=1.25):
        m = paint(name, c)
        p = m.node_tree.nodes["Principled BSDF"].inputs
        p["Emission Color"].default_value = m.diffuse_color
        p["Emission Strength"].default_value = glow
        return m

    sky = wash("Haze", "9ad5ef", 2.95)
    warm = wash("Cloud", "ffeac0", 2)
    eaves = wash("Tile", "d98e6d")
    shade = wash("Gable", "b86e50")
    wall = wash("Plaster", "fbe2bc")
    lintel = wash("Balcony", "6f9397")
    b = Batch("Across the way | terracotta roofs", GLASS)
    b.box((0, 2740, 50), (10700, 25, 5640), sky)
    for k in range(13):
        x = (k - 6) * 591
        z = rng.uniform(-282, 424)
        for j in range(4):
            b.bead((x + 153 * j, 2470, z + rng.uniform(-35, 35)), 280, 24, rng.uniform(50, 145), warm)
    for k in range(16):
        x = (k - 7.4) * 430
        z = rng.uniform(-651, -409)
        y = rng.uniform(1780, 2050)
        b.box((x, y, z - 442), (430, 300, 884), wall)
        b.box((x + 125, y, z + 132), (43, 46, 137), wall)
        b.box((x + 125, y, z + 200), (65, 61, 22), shade)
        b.loft(
            [
                [(x + dx, y + dy, z + h) for dx, h in [(-230, -10), (230, -10), (0, 174)]]
                for dy in (-165, 165)
            ],
            eaves,
        )
        b.box((x, y - 166, z - 14), (463, 14, 23), shade)
        for dx in (-136, 0, 136):
            for q in range(3):
                b.box((x + dx, y - 152, z - 114 - 152 * q), (68, 15, 96), lintel)
                b.box((x + dx, y - 161, z - 163 - 152 * q), (91, 25, 12), warm)
    b.finish(shadow=False).visible_diffuse = False
    greens = [
        wash("Orchard | " + str(j), c)
        for j, c in enumerate(["466b51", "80a350", "bdce4c", "ead956", "ffed89", "9bca78", "cde470"])
    ]
    b = Batch("The old lime tree", GLASS)
    for k in range(76):
        x = rng.uniform(-2150, 2270)
        y = rng.uniform(960, 1330)
        h = rng.uniform(-730, -465)
        if x < -280 or x > 944:
            h += rng.uniform(0, 845)
        j = rng.choice([0, 1, 2, 5])
        b.bead((x, y, h), 185, 65, 146, greens[j], 0, 7)
        for i in range(5):
            b.bead(
                (x + rng.uniform(-140, 140), y - 94, h + rng.uniform(50, 155)),
                rng.uniform(28, 88),
                41,
                rng.uniform(30, 80),
                greens[rng.choice([1, 2, 4, 5, 6])],
                0,
                6,
            )
    for c, sign in [(V((1125, 823, 417)), -1), (V((-595, 810, 428)), 1)]:
        for j in range(4):
            start = c + Z * (j - 2) * 109
            end = start + V((sign * rng.uniform(345, 681), 0, rng.uniform(-347, -125)))
            b.tube([start, start.lerp(end, 0.5) - Z * 29, end], [13, 6, 1], greens[0])
            for i in range(17):
                p = start.lerp(end, i / 17) - Z * (30 * sin(pi * i / 17))
                direction = V((sign * 78, rng.uniform(-73, 73), (-1) ** i * rng.uniform(14, 107)))
                j = rng.choice([1, 2, 5])
                leaf(b, p, p + direction, 36, greens[j : j + 2], 0.87)
    b.finish(shadow=False).visible_diffuse = False


def optics():
    s = bpy.context.scene
    target = V((0, -0.02, 0.12))
    for name, pos, power, size, color in [
        ("Afternoon", (0.86, 1, 1.29), 7.4, 0, (1, 0.685, 0.325)),
        ("Sky", (-0.52, -0.67, 0.96), 13, 0.74, (1, 0.87, 0.74)),
        ("Bounce", (0.59, -0.78, 0.44), 6, 0.72, (0.68, 0.84, 1)),
        ("Rim", (0.27, 0.39, 0.55), 17, 0.37, (1, 0.84, 0.62)),
    ]:
        l = bpy.data.lights.new(name, "AREA" if size else "SUN")
        if size:
            l.shape = "DISK"
            l.size = size
        else:
            l.angle = radians(3.25)
        l.color = color
        l.energy = power
        ob = bpy.data.objects.new(name, l)
        group("06 | Daylight").objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (target - V(pos)).to_track_quat("-Z", "Y").to_euler()
    world = bpy.data.worlds.new("Mint sky")
    world.color = (0.14, 0.205, 0.28)
    s.world = world
    for name, a, e, t, w, lens, focus, stop in [
        ("Window", -16, 22, (4, -48, 113), 920, 58, 160, 4.3),
        ("Portrait", -27, 15, (-86, -182, 135), 459, 62, 84, 5.6),
        ("Heart", 0, 88, (33, -35, 89), 837, 72, 130, 11),
        ("Sweep", 38, 28, (25, -33, 116), 751, 62, 149, 5),
    ]:
        cam = bpy.data.cameras.new(name)
        ob = bpy.data.objects.new(name, cam)
        group("05 | Cameras").objects.link(ob)
        cam.lens = lens
        cam.clip_start = 0.012
        cam.clip_end = 50
        a, e = radians(a), radians(e)
        normal = V((sin(a) * cos(e), -cos(a) * cos(e), sin(e)))
        distance = w * 0.001 * lens / 36
        ob.location = V(t) * 0.001 + normal * distance
        ob.rotation_euler = (-normal).to_track_quat("-Z", "Y").to_euler()
        cam.dof.use_dof = True
        cam.dof.focus_distance = distance - 0.001 * focus
        cam.dof.aperture_fstop = stop
        cam.dof.aperture_blades = 8
    s.camera = bpy.data.objects["Window"]
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = 128
    s.cycles.adaptive_threshold = 0.022
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 5
    s.cycles.diffuse_bounces = 3
    s.cycles.glossy_bounces = 3
    s.cycles.seed = 542
    s.render.resolution_x = 1600
    s.render.resolution_y = 1200
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.render.filepath = "//../gallery/window.png"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                sp = area.spaces.active
                sp.overlay.show_overlays = False
                sp.shading.color_type = "MATERIAL"
                sp.shading.show_cavity = True
                sp.clip_start = 0.01
                sp.region_3d.view_distance = 1.2
                sp.region_3d.view_perspective = "CAMERA"


def setup():
    seat()
    architecture()
    library()
    foliage()
    outdoors()
    optics()
