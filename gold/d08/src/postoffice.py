"""Pip at the night post. Removable miniature diorama, independent of the toy."""

from mathutils import Matrix
from grid import *
from random import Random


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


DESK = "02   Counter"
MAIL = "03   Night mail"
SET = "04   Rooftops"


def colors():
    global brass, teal, mint, blue, black, paper, letter, stamp, sky, glow, amber, lamp, coral, ruby, wood, oak
    brass = paint("Trim • spun gold", "f5b956", 0.31, 0.53, 0.25)
    teal = paint("Counter • petrol", "0d596b", 0.54, 0, 0.12)
    mint = paint("Counter • duck egg", "66b3b4", 0.38, 0, 0.26)
    blue = paint("Blue enamel", "144253", 0.39, 0.14, 0.23)
    black = paint("Dark well", "15182a", 0.8)
    paper = paint("Mail • rag paper", "fff1c7", 0.76)
    letter = paint("Mail • crease", "cca777", 0.74)
    stamp = paint("Postage • marine blue", "217899", 0.7)
    coral = paint("Postbox • vermilion", "df3b29", 0.36, 0, 0.23)
    ruby = paint("Postbox • garnet", "a62122", 0.42, 0.08, 0.36)
    wood = textured("Pearwood", ("834332", "c97949"), (3, 66, 62), 0.18, 0.001, 0.45)
    oak = paint("Lacquer • oak", "7b3f2c", 0.46, 0.03, 0.19)

    def lit(name, hex, power):
        m = paint(name, hex, 0.68)
        shader = m.node_tree.nodes["Principled BSDF"].inputs
        shader["Emission Color"].default_value = m.diffuse_color
        shader["Emission Strength"].default_value = power
        return m

    sky = lit("Indigo • sky", "244574", 0.97)
    glow = lit("Pixel • moonlight", "ffdf88", 3.4)
    amber = lit("Pixel • windows", "ffaf44", 1.38)
    lamp = lit("Pixel • spark", "90cbe6", 1.4)


def art(b, c, lines, scale, thickness, inks, u=X, v=Z):
    # Run-length encode the rows of an original miniature mosaic.
    for j, row in enumerate(lines):
        i = 0
        while i < len(row):
            stop = i + 1
            while stop < len(row) and row[stop] == row[i]:
                stop += 1
            if row[i] in inks:
                p = (
                    V(c)
                    + u * ((i + stop - len(row)) * 0.5 * scale)
                    + v * ((len(lines) - 1 - 2 * j) * 0.5 * scale)
                )
                b.box(
                    p,
                    u * ((stop - i) * scale) + v * scale + V(tuple(abs(q) * thickness for q in u.cross(v))),
                    inks[row[i]],
                )
            i = stop


star = ["..x..", "..x..", "xxxxx", "..x..", "..x.."]
spark = ["...x...", "...x...", "..xxx..", "xxxxxxx", "..xxx..", "...x...", "...x..."]
heart = [".xx..xx.", "xxxxxxxx", "xxxxxxxx", ".xxxxxx.", "..xxxx..", "...xx..."]


def plinth():
    table = Batch("Counter • cherrywood", DESK)
    table.box((0, 0, -134), (3150, 2400, 124), wood)
    for i in range(-6, 7):
        table.box((0, 173 * i + 69, -72), (3100, 2, 2), oak)
    table.finish(2)
    b = Batch("Collector base • stacked enamel", DESK)

    def outline(w, d, k, z):
        return [
            (x + 43, y, z)
            for x, y in [
                (-w + k, -d),
                (w - k, -d),
                (w, -d + k),
                (w, d - k),
                (w - k, d),
                (-w + k, d),
                (-w, d - k),
                (-w, -d + k),
            ]
        ]

    for a, bottom, h, k, mat in [
        (344, -72, 12, 52, blue),
        (357, -60, 6, 56, brass),
        (360, -54, 34, 54, teal),
        (360, -20, 8, 54, mint),
        (353, -12, 6, 51, brass),
        (345, -6, 6, 48, blue),
    ]:
        b.loft([outline(a, a - 62, k, z) for z in (bottom, bottom + h)], mat)
    b.finish(1.6)
    b = Batch("Collector base • constellations", DESK)
    for n in range(-9, 10):
        for sign in (-1, 1):
            c = (43 + n * 31, sign * 264, 0.07)
            if abs(n) % 4 == 0:
                art(b, c, spark, 2.75, 0.45, {"x": brass}, X, Y)
            else:
                b.box(c, (14, 1.7, 0.46), mint)
    for i in range(-6, 7):
        for s in (-1, 1):
            c = (43 + 325 * s, i * 35, 0.07)
            if abs(i) % 3 == 0:
                art(b, c, star, 2.7, 0.48, {"x": brass}, X, Y)
            else:
                b.box(c, (1.8, 15, 0.5), mint)
    for i in [-1, 1]:
        for j in [-1, 1]:
            art(b, (43 + i * 292, j * 219, 0.09), spark, 5.4, 0.64, {"x": brass}, X, Y)
            art(b, (43 + i * 269, j * 233, 0.12), star, 2.3, 0.65, {"x": paper}, X, Y)
    # Brass seal and paw-shaped enamel inlay.
    seal = [".aa..aa.", "aaa..aaa", ".aa..aa.", "...aa...", "..aaaa..", ".aaaaaa.", ".aaaaaa."]
    b.box((43, -301, -37), (81, 7, 31), brass)
    b.box((43, -305, -37), (73, 3, 25), blue)
    for x in [13, 73]:
        b.box((x, -307, -37), (4, 2, 4), brass)
    art(b, (43, -307, -37), seal, 2.6, 2, {"a": brass})
    b.finish()


def counter():
    # A vintage pillar box with a square slot and enamel envelope pictogram.
    b = Batch("Pillar box • outgoing mail", MAIL)
    x, y = -474, 50

    def sq(dx, dy, z, w, d, h, m):
        b.box((x + dx, y + dy, z + h * 0.5), (w, d, h), m)

    for z, h, w, d, m in [
        (-72, 21, 190, 187, blue),
        (-51, 8, 177, 172, brass),
        (-43, 12, 170, 165, ruby),
        (-31, 278, 152, 151, coral),
        (247, 9, 166, 165, ruby),
        (256, 8, 185, 176, brass),
        (264, 20, 194, 187, coral),
        (284, 12, 163, 163, coral),
        (296, 11, 132, 135, coral),
        (307, 10, 98, 101, coral),
        (317, 11, 42, 42, brass),
    ]:
        sq(0, 0, z, w, d, h, m)
    sq(0, -78, 182, 125, 10, 37, ruby)
    sq(0, -85, 190, 114, 5, 22, black)
    sq(0, -91, 212, 141, 28, 9, ruby)
    sq(0, -96, 218, 140, 22, 6, coral)
    sq(0, -79, 28, 106, 9, 102, ruby)
    sq(0, -83, 32, 94, 8, 93, coral)
    sq(0, -88, 41, 6, 6, 9, brass)
    for i in [-44, 44]:
        sq(i, -78, 148, 10, 8, 11, brass)
    b.finish(2.2)
    b = Batch("Emblems • first pickup", MAIL)
    art(
        b,
        (x, y - 89, 85),
        [
            "ggggggggggg",
            "eegggggggee",
            "ggeeggggeeg",
            "gggeegeeggg",
            "gggggeggggg",
            "ggggggggggg",
            "ggggggggggg",
        ],
        6.6,
        3,
        {"g": paper, "e": ruby},
    )
    art(b, (x, y - 79, 153), star, 5.4, 6, {"x": brass})
    art(b, (x + 77, y, 105), spark, 7.6, 3, {"x": brass}, Y, Z)
    b.finish()

    # Mail tied together on the right and a loose, heart-sealed envelope on the left.
    def parcel(x, y, w, d, z, h, angle):
        b = Batch("Parcel • " + str(z), MAIL)
        R = Matrix.Rotation(radians(angle), 3, "Z")

        def brick(cx, cy, cz, size, mat):
            b.box(V((x, y, z)) + R @ V((cx, cy, cz)), size, mat, angle)

        brick(0, 0, h * 0.5, (w, d, h), letter)
        brick(0, 0, h * 0.80, (w + 2, d + 2, h * 0.27), paper)
        for a in [-0.27, 0.26]:
            brick(w * a, 0, h * 0.5, (9, d + 5, h + 3), ruby)
        brick(0, 0, h * 0.5, (w + 5, 7, h + 5), coral)
        brick(-w * 0.27, 0, h + 7, (23, 16, 12), ruby)
        brick(15, -d / 2 - 0.6, h * 0.5, (49, 3, 25), paper)
        for i in [-7, 0, 7]:
            brick(14, -d / 2 - 2.6, h * 0.5 + i, (30 - i, 1, 2), oak)
        b.finish(1.4)

    parcel(545, 22, 222, 160, -72, 131, -6)
    parcel(542, 27, 190, 143, 62, 99, 5)
    b = Batch("Letters • airmail", MAIL)
    for x, y, angle, z, n in [(-443, -214, -12, -68, 9), (545, -218, 13, -68, 6)]:
        for i in range(n):
            b.box((x, y, z + i * 6), (190, 117, 6), paper if i % 2 == 0 else letter, angle + (i % 3) * 3)
        b.box((x, y, z + n * 6), (211, 135, 7), paper)
        for i in range(9):
            for s in [-1, 1]:
                b.box((x + 86 * s - i * 10 * s, y + 49 - i * 6, z + n * 6 + 4), (11, 3, 1), letter)
        for i in range(-8, 9):
            b.box((x + i * 12, y - 61, z + n * 6 + 4), (8, 6, 1), coral if i % 2 else stamp, 25)
        art(b, (x, y - 9, z + n * 6 + 5), heart, 5, 3, {"x": ruby}, X, Y)
    b.finish(0.5)


def mailroom():
    f = Batch("Mail slots • sorting wall", MAIL)
    rng = Random(41)
    for side in [-1, 1]:
        x0 = side * 930 - 150
        f.box((x0, 550, 516), (680, 166, 1190), oak)
        for i in range(4):
            for j in range(8):
                x = x0 - 249 + 166 * i
                z = j * 141
                f.box((x, 452, z), (159, 29, 134), teal if (i + j) % 3 else blue)
                if rng.random() < 0.62:
                    f.box((x, 423, z + 13), (81, 33, 34), brass)
                    f.box((x, 405, z + 13), (65, 5, 23), paper)
                    f.box((x, 395, z - 23), (26, 21, 16), brass)
                else:
                    f.box((x, 433, z), (137, 10, 108), black)
                    for a in range(rng.randint(1, 5)):
                        f.box(
                            (x + rng.uniform(-6, 6), 426, z - 44 + 14 * a),
                            (116, 40, 11),
                            paper if a % 2 else letter,
                        )
    f.finish(2.7)
    # Open the room to the sky. The pale bulbs sit in front of the cornice.
    f = Batch("Casing • shop front", SET)
    for z, m, h in [(0, teal, 87), (56, brass, 14), (72, mint, 21), (797, teal, 75), (833, brass, 16)]:
        f.box((-140, 660, z), (1380, 124, h), m)
    for x in [-851, 577]:
        f.box((x, 550, 456), (39, 100, 932), blue)
        f.box((x, 504, 456), (10, 16, 921), brass)
    for n in range(-8, 9):
        f.box((-112 + n * 89, 458, 768), (37, 34, 38), amber if n % 3 else glow)
    f.finish(2)


def city():
    rng = Random(73)
    b = Batch("Night • indigo sky", SET)
    b.box((0, 2840, 20), (18500, 79, 8300), sky)
    b.finish(shadow=False).visible_diffuse = False
    b = Batch("City • lighted windows", SET)
    shades = [
        paint("Roofs " + str(i), c, 0.66)
        for i, c in enumerate(["17284b", "223e68", "274763", "243556", "21475e"])
    ]
    for layer in range(2):
        for k in range(-18, 16):
            x = k * 196 + 71 * layer
            y = 1710 - 414 * layer
            h = rng.randrange(-24, 194) - 79 * layer
            mat = rng.choice(shades)
            b.box((x, y, h - 478), (190, 96, 956), mat)
            b.box((x + 31, y, h + 24), (67, 73, 48), mat)
            for i in range(-1, 2):
                for j in range(7):
                    if rng.random() < 0.38:
                        b.box(
                            (x + i * 48, y - 50, h - 44 - j * 62),
                            (24, 6, 28),
                            rng.choice([amber, glow, lamp]),
                        )
    b.finish(shadow=False).visible_diffuse = False
    b = Batch("Moon • cut paper", SET)
    moon = [
        "....xxxxxx....",
        "..xxxxxx......",
        ".xxxxxx.......",
        ".xxxxx........",
        "xxxxx.........",
        "xxxxx.........",
        "xxxxx.........",
        "xxxxx.........",
        "xxxxxx.......x",
        ".xxxxxx.....xx",
        ".xxxxxxxxxxxxx",
        "..xxxxxxxxxxx.",
        "....xxxxxxx...",
    ]
    art(b, (-710, 885, 517), moon, 13.7, 15, {"x": glow})
    for n in range(76):
        x, z = rng.uniform(-1443, 1150), rng.uniform(119, 860)
        if (
            (abs(x + 710) < 170 and abs(z - 517) < 145)
            or (6 < x < 184 and 128 < z < 327)
            or (-485 < x < -315 and 450 < z < 690)
        ):
            continue
        size = rng.choice([2, 3, 4, 8])
        shade = rng.choice([glow, lamp, lamp, amber])
        # Leave the space just inside both ears clear in the close-up.
        if 246 < x < 570 and 530 < z < 655 and not (460 < x < 525):
            continue
        art(b, (x, 968, z), spark if n % 5 == 0 else star, size, 7, {"x": shade})
    b.finish(shadow=False).visible_diffuse = False
    # Reverse angle sees the lettering rail across the shop.
    b = Batch("Shop • opposite wall", SET)
    b.box((0, -2800, 210), (12550, 75, 5000), teal)
    for k in range(-33, 34):
        b.box((k * 154, -2720, 180), (21, 42, 4000), blue)
        if k % 3 == 1:
            art(b, (k * 154, -2606, 214), spark, 12, 12, {"x": glow})
    b.finish(shadow=False)


def studio():
    s = bpy.context.scene
    for name, pos, target, power, size, color in [
        ("Softbox", (-0.54, -0.77, 1.05), (0, 0, 0.33), 20, 0.49, (1, 0.82, 0.66)),
        ("Moon kicker", (-0.44, 0.32, 0.86), (0, -0.08, 0.49), 21, 0.4, (0.37, 0.68, 1)),
        ("Lamp", (0.41, 0.21, 0.94), (0.07, 0, 0.33), 19, 0.42, (1, 0.63, 0.32)),
        ("Cool bounce", (0.71, -0.37, 0.61), (0, -0.08, 0.32), 9, 0.55, (0.57, 0.76, 1)),
        ("Toe light", (-0.17, -0.73, 0.14), (0, -0.1, 0.15), 1.35, 0.42, (1, 0.66, 0.49)),
    ]:
        data = bpy.data.lights.new(name, "AREA")
        data.shape = "SQUARE"
        data.size = size
        data.energy = power
        data.color = color
        ob = bpy.data.objects.new(name, data)
        group("06   Lamplight").objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (V(target) - V(pos)).to_track_quat("-Z", "Y").to_euler()
    s.world = bpy.data.worlds.new("Dusk")
    s.world.color = (0.095, 0.14, 0.23)
    for name, a, e, t, w, lens, focus, stop in [
        ("Midnight", 13, 11, (36, -31, 256), 1260, 59, 166, 3.3),
        ("Portrait", -24, 9, (0, -154, 421), 566, 68, 67, 5.2),
        ("Listen", 41, 34, (42, -44, 275), 946, 64, 175, 5.6),
        ("Seal", 151, 32, (40, 6, 270), 965, 62, 115, 6.7),
    ]:
        cam = bpy.data.cameras.new(name)
        ob = bpy.data.objects.new(name, cam)
        group("05   Cameras").objects.link(ob)
        cam.lens = lens
        a, e = radians(a), radians(e)
        normal = V((sin(a) * cos(e), -cos(a) * cos(e), sin(e)))
        length = w * 0.001 * lens / 36
        ob.location = V(t) * 0.001 + length * normal
        ob.rotation_euler = (-normal).to_track_quat("-Z", "Y").to_euler()
        cam.clip_start = length - 0.32 if name == "Seal" else 0.01
        cam.clip_end = 25
        cam.dof.use_dof = True
        cam.dof.focus_distance = length - focus * 0.001
        cam.dof.aperture_fstop = stop
        cam.dof.aperture_blades = 8
    s.camera = bpy.data.objects["Midnight"]
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = 128
    s.cycles.adaptive_threshold = 0.023
    s.cycles.use_denoising = True
    s.cycles.seed = 834
    s.cycles.max_bounces = 5
    s.cycles.diffuse_bounces = 3
    s.cycles.glossy_bounces = 3
    s.render.resolution_x = 1600
    s.render.resolution_y = 1200
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.render.filepath = "//../gallery/midnight.png"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                sp = area.spaces.active
                sp.overlay.show_overlays = False
                sp.shading.color_type = "MATERIAL"
                sp.shading.show_cavity = True
                sp.clip_start = 0.01
                sp.region_3d.view_distance = 1.45
                sp.region_3d.view_perspective = "CAMERA"


def setup():
    colors()
    plinth()
    counter()
    mailroom()
    city()
    studio()
