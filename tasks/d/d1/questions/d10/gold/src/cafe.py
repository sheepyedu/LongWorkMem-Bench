"""Seven Paws • a portable brass and lacquer espresso island."""

from forms import *
from cats import COATS

MAIN = "01   /   Cabinetry"
REAR = "02   /   Espresso bar"
SIGN = "03   /   Arcade"
DAIS = "04   /   Porcelain and upholstery"
PHOTO = "05   /   Softboxes"
SWATCH = {
    "dark": ("102932", 0.34, 0.25, 0.19),
    "jade": ("11504e", 0.32, 0.22, 0.35),
    "mint": ("3c9785", 0.42, 0.08, 0.29),
    "wine": ("7c2834", 0.36, 0.16, 0.25),
    "rose": ("c85649", 0.43, 0.1, 0.25),
    "ivory": ("ffe5b6", 0.32, 0.09, 0.24),
    "gold": ("efb758", 0.27, 0.81, 0.25),
    "brass": ("ad6139", 0.37, 0.78, 0.18),
    "mahogany": ("643428", 0.51, 0.06, 0.12),
    "maple": ("c0784b", 0.56, 0.08, 0.17),
    "oat": ("dc9a62", 0.55, 0.11, 0.18),
    "caramel": ("b66130", 0.53, 0.04, 0.16),
    "coffee": ("391517", 0.33, 0.04, 0.1),
    "almond": ("ffbb61", 0.65),
    "leaves": ("288268", 0.49),
    "new": ("7eae5f", 0.52),
    "bud": ("eda035", 0.49),
    "bulb": ("ffd999", 0.26, 0.02, 0.1, 3.5),
    "letters": ("ffe7ad", 0.34, 0.38, 0.16, 0.48),
    "chalk": ("fff4da", 0.34, 0.03, 0.12),
}


def c(n):
    key = "House   /   " + n
    return bpy.data.materials.get(key) or paint(key, *SWATCH[n])


def write(word, x, y, z, height, mat="letters", angle=90, reverse=False, group=SIGN, spacing=1.06):
    f = bpy.data.curves.new(word, "FONT")
    f.align_x = "CENTER"
    f.align_y = "CENTER"
    f.body = word
    f.size = height * 0.001
    f.space_character = spacing
    f.extrude = 0.0011
    f.bevel_depth = 0.00045
    f.bevel_resolution = 2
    f.materials.append(c(mat))
    o = object_in(word, f, group)
    o.location = V((x, y, z)) * 0.001
    o.rotation_euler = (radians(angle), 0, pi if reverse else 0)


def tube(radius):
    return [(radius * cos(tau * i / 6), radius * sin(tau * i / 6)) for i in range(6)]


class Joinery(Surface):
    def lathe(self, x, y, profile, mat, n=32):
        self.profile([(x, y, z, r, r) for z, r in profile], c(mat) if isinstance(mat, str) else mat, n=n)

    def drum(self, x, y, lo, height, r, mat, bevel=3, n=32):
        b = min(height * 0.4, r * 0.33, bevel)
        self.lathe(
            x,
            y,
            [
                (lo, 0),
                (lo, r - b),
                (lo + b, r),
                (lo + height - b, r),
                (lo + height, r - b),
                (lo + height, 0),
            ],
            mat,
            n,
        )

    def box(self, x, y, z, width, depth, height, radius, mat, b=3, rot=None):
        """A radiused cabinet part, bevelled on both horizontal faces."""
        b = min(b, height * 0.35, radius * 0.65)
        rings = []
        center = V((x, y, z))
        r = radius
        for h, shrink in [
            (-height * 0.5, None),
            (-height * 0.5, b),
            (-height * 0.5 + b, 0),
            (height * 0.5 - b, 0),
            (height * 0.5, b),
            (height * 0.5, None),
        ]:
            row = []
            if shrink is None:
                row = [V((0, 0, h))]
            else:
                for i in range(4):
                    a = i * pi * 0.5
                    u = 1 if i in (0, 3) else -1
                    v = 1 if i < 2 else -1
                    for j in range(5):
                        t = a + j * pi / 8
                        row.append(
                            V(
                                (
                                    u * (width / 2 - r) + (r - shrink) * cos(t),
                                    v * (depth / 2 - r) + (r - shrink) * sin(t),
                                    h,
                                )
                            )
                        )
            rings.append([center + (rot @ p if rot else p) for p in row])
        self.loft(rings, c(mat))

    def out(self, name, loc):
        return self.build(name, loc, uv=False)


def cabinet():
    b = Joinery()
    for z, w, d, h, r, m in [
        (-320, 3380, 3240, 60, 362, "dark"),
        (-286, 3450, 3310, 18, 395, "brass"),
        (-232, 3480, 3340, 100, 405, "jade"),
        (-188, 3510, 3370, 14, 420, "gold"),
        (-166, 3550, 3410, 36, 440, "mahogany"),
        (-144, 3516, 3376, 10, 425, "gold"),
        (-137, 3500, 3360, 6, 418, "dark"),
    ]:
        b.box(0, 1100, z, w, d, h, r, m, 7)
    b.box(0, 1100, -130.5, 3484, 3348, 6, 410, "mahogany", 2)
    # Staggered walnut marquetry trimmed to the rounded rim.
    for j in range(24):
        y = 1100 + (j - 11.5) * 138
        h = max(0, abs(y - 1100) + 69 - 1242)
        w = 1320 + sqrt(max(0, 416**2 - h * h))
        cuts = [-w, *[x for x in range(-1200 + (j % 3 - 1) * 274, 1560, 805) if abs(x) < w - 125], w]
        for i, (a, t) in enumerate(zip(cuts, cuts[1:])):
            mat = ("maple", "oat", "maple", "caramel", "oat", "maple", "caramel")[(j * 4 + i * 2) % 7]
            # Scribe each plank directly to the circular corners.
            if h and (a == -w or t == w):
                rings = []
                for z, lip in [(-132, None), (-132, 1.2), (-130, 0), (-125, 0), (-124, 1.2), (-124, None)]:
                    if lip is None:
                        rings.append([((a + t) * 0.5, y, z)])
                        continue
                    outline = []
                    for left in (False, True):
                        for n in range(9):
                            v = y + (n / 4 - 1) * (67.7 - lip) * (-1 if left else 1)
                            r = 1320 + sqrt(416**2 - max(0, abs(v - 1100) - 1242) ** 2)
                            u = (
                                (-r if a == -w else a) + lip + 1.3
                                if left
                                else (r if t == w else t) - lip - 1.3
                            )
                            outline.append((u, v, z))
                    rings.append(outline)
                b.loft(rings, c(mat))
            else:
                b.box((a + t) / 2, y, -129, t - a - 2.6, 135.4, 10, 6, mat, 1.7)
    outline = []
    for j in range(4):
        for k in range(14):
            a = (j + k / 13) * pi / 2
            outline.append(
                (
                    (1320 if j in (0, 3) else -1320) + 420 * cos(a),
                    1100 + (1242 if j < 2 else -1242) + 420 * sin(a),
                    -127,
                )
            )
    b.cord(outline + [outline[0]], 7, c("gold"), 8)
    for side in (-1, 1):
        for j in list(range(-14, -5)) + list(range(6, 15)):
            b.jewel((j * 88, 1100 + 1671 * side, -235), (7, 4, 7), c("gold"), 8, 4)
            b.jewel((1741 * side, 1100 + j * 84, -235), (4, 7, 7), c("gold"), 8, 4)
    b.out("Walnut • fluted brass edge", MAIN)
    for rev in (False, True):
        y = 1100 + (1675 if rev else -1675)
        write("S E V E N    P A W S", 0, y, -235, 61, "letters", reverse=rev, group=MAIN)


def seat(k, x, y):
    x *= 1000
    y *= 1000
    b = Joinery()
    r = 456 if k == 6 else 387
    fabric = ["297f76", "993445", "3f7082", "326962", "b45238", "316e6b", "243c55"][k - 1]
    dye = paint("Mohair   /   " + COATS[k][0], fabric, 0.72, velvet=0.22)
    b.drum(x, y, -124, 21, r - 19, "brass", 7, 64)
    b.drum(x, y, -103, 46, r, "ivory", 9, 64)
    b.drum(x, y, -93, 13, r + 2, "jade" if k != 2 else "wine", 3, 64)
    b.drum(x, y, -66, 11, r + 1, "gold", 3, 64)
    b.lathe(
        x,
        y,
        [
            (-55, 0),
            (-55, r - 33),
            (-49, r - 17),
            (-34, r - 9),
            (-14, r - 12),
            (-5, r - 25),
            (0, r - 38),
            (0, r - 70),
            (0, 0),
        ],
        dye,
        64,
    )
    b.ring((x, y, -28), (r - 8, r - 8), tube(3.6), c("gold"), 64)
    b.ring((x, y, -0.9), (r - 53, r - 53), tube(1.72), c("ivory"), 72)
    for j in range(48):
        a = tau * j / 48
        b.jewel((x + (r - 9) * sin(a), y - (r - 9) * cos(a), -37), (3.7, 3.7, 3.7), c("ivory"), 6, 3)
    # Ivory type and two brass pins on a sloped enamel ticket.
    rot = Matrix.Rotation(radians(28), 3, "X")
    name = COATS[k][0]
    b.box(x, y - r - 23, -66, 318, 114, 18, 25, "gold", 5, rot)
    b.box(x, y - r - 23, -64, 306, 102, 19, 21, "wine" if k == 2 else "dark", 4, rot)
    for s in (-1, 1):
        b.jewel((x + s * 136, y - r - 28, -55), (5, 5, 5), c("gold"), 8, 4)
    write(f"0{k}   {name.upper()}", x, y - r - 28, -53, 28, "letters", 28, group=DAIS)
    b.out(f"Salon {k:02d}  /  " + name, DAIS)


def leafpot(x, y, z, scale, idx):
    b = Joinery()
    b.lathe(
        0, 0, [(0, 0), (0, 64), (14, 70), (119, 94), (143, 98), (144, 0)], "wine" if idx % 2 else "jade"
    )
    b.drum(0, 0, 118, 11, 98, "gold", 2)
    b.drum(0, 0, 143, 3, 85, "coffee", 1)
    for i in range(11):
        a = tau * i * 0.381966
        d = V((cos(a), sin(a), 0))
        side = Z.cross(d)
        h = (204 - 10 * i) * (1 + 0.18 * sin(a * 5))
        span = 80 + 12 * i
        blade = []
        for t, girth in [(0, 0), (0.25, 0.76), (0.49, 1), (0.72, 0.81), (0.94, 0.25), (1, 0)]:
            mid = d * (span * (0.23 + 0.77 * t * t)) + Z * (141 + h * (t * 1.8 - 0.8 * t * t))
            w = girth * 35
            blade.append(
                [mid] if not girth else [mid - side * w, mid + Z * 10, mid + side * w, mid - Z * 4]
            )
        b.loft(blade, c("new" if i % 3 == 0 else "leaves"))
    o = b.build("Tea tree " + str(idx), REAR, scale=scale, uv=False)
    o.location = V((x, y, z)) * 0.001


def service():
    for s in (-1, 1):
        x = s * 1110
        y = 2180
        b = Joinery()
        for z, w, d, h, m in [
            (-97, 940, 664, 54, "mahogany"),
            (36, 914, 646, 218, "jade"),
            (149, 954, 686, 14, "gold"),
            (173, 972, 702, 34, "ivory"),
        ]:
            b.box(x, y, z, w, d, h, 85, m, 8)
        for t in (-1, 1):
            for j in range(-8, 9):
                b.cord([(x + j * 42, y + 323 * t, -42), (x + j * 42, y + 323 * t, 118)], 7, c("mint"), 6)
            b.box(x, y + t * 332, 40, 396, 22, 120, 10, "dark")
            write(
                "ESPRESSO" if s == -1 else "PATISSERIE", x, y + t * 346, 41, 48, reverse=t > 0, group=REAR
            )
        b.out("Drink rail" if s < 0 else "Cake rail", REAR)
        leafpot(x + s * 330, y + 122, 190, 1.04, 2 + s)
    # Lever machine and a pair of full demitasses.
    b = Joinery()
    x = -1000
    y = 2260
    for z, width, d, h, r, m in [
        (217, 512, 386, 54, 46, "dark"),
        (245, 489, 357, 15, 41, "gold"),
        (386, 475, 188, 272, 49, "rose"),
        (544, 520, 379, 135, 64, "wine"),
        (608, 515, 368, 20, 52, "gold"),
    ]:
        b.box(x, y + (66 if z == 386 else 0), z, width, d, h, r, m, 9)
    for j in range(12):
        b.box(x + (j - 5.5) * 30, y - 106, 257, 9, 130, 9, 4, "brass")
    for i in (-1, 1):
        u = x + i * 113
        b.drum(u, 2164, 435, 45, 51, "gold")
        b.cord([(u, 2164, 453), (u + i * 80, 2086, 451)], [12, 17], c("dark"), 10)
        b.cord([(u, 2164, 441), (u, 2164, 400)], 8, c("brass"), 9)
        b.jewel((u, 2069, 544), (24, 16, 24), c("bulb"), 12, 6)
        for v, z, dy in [(u, 261, 2164), (x + i * 90, 618, 2260)]:
            b.lathe(
                v, dy, [(z, 0), (z, 35), (z + 12, 41), (z + 44, 57), (z + 80, 59), (z + 81, 0)], "chalk"
            )
            b.drum(v, dy, z + 80, 3, 51, "coffee", 1)
            b.ring(
                (v + 57 * i, dy, z + 48),
                (21, 21),
                tube(6),
                c("chalk"),
                16,
                rot=Matrix.Rotation(pi / 2, 3, "X"),
            )
            b.jewel((v, dy, z + 83), (24, 16, 1.6), c("ivory"), 12, 4, p=0.75)
    b.jewel((x, 2069, 543), (51, 12, 51), c("gold"), 18, 7)
    b.jewel((x, 2061, 543), (43, 12, 43), c("chalk"), 18, 7)
    b.cord([(x, 2049, 543), (x + 23, 2049, 567)], [4, 1], c("wine"))
    b.out("Double lever   /   porcelain", REAR)
    b = Joinery()
    # A three-tier cake stand and three small stacks of macarons.
    x = 940
    y = 2270
    b.drum(x, y, 190, 28, 148, "jade")
    b.drum(x, y, 218, 406, 16, "gold")
    for i, n in enumerate((7, 5, 3)):
        z = 276 + i * 119
        r = 214 - i * 44
        b.drum(x, y, z - 15, 11, r + 3, "gold")
        b.drum(x, y, z - 4, 9, r, "chalk")
        for j in range(n):
            a = tau * j / n
            u = x + (r - 57) * sin(a)
            v = y - (r - 57) * cos(a)
            b.drum(u, v, z + 5, 43, 43, "caramel", 5, 12)
            b.jewel((u, v, z + 48), (43, 43, 27), c("ivory" if j % 2 else "almond"), 12, 5)
            b.jewel((u, v, z + 76), (13, 13, 13), c("rose"), 8, 5)
    b.jewel((x, y, 638), (27, 27, 27), c("brass"))
    for j in range(3):
        x = 1230
        y = 2006 + j * 112
        for i in range(2 + j):
            z = 190 + i * 47
            t = ("rose", "mint", "almond")[(i + j) % 3]
            b.drum(x, y, z, 17, 49, t, 8, 16)
            b.drum(x, y, z + 17, 13, 45, "chalk", 3, 16)
            b.drum(x, y, z + 30, 17, 49, t, 8, 16)
    b.out("High tea   /   choux and macarons", REAR)


def marquee():
    b = Joinery()
    for s in (-1, 1):
        x = s * 818
        b.drum(x, 2660, -124, 82, 98, "dark", 9)
        b.drum(x, 2660, -42, 12, 92, "gold")
        b.drum(x, 2660, -30, 1224, 21, "gold")
        for z in (-30, 795, 1098):
            b.drum(x, 2660, z, 91, 33, "jade")
            b.drum(x, 2660, z + 91, 12, 36, "gold")
        b.jewel((x, 2660, 1217), (48, 48, 48), c("brass"), 14, 8)
        b.cord(
            [
                (x, 2660, 1120),
                (s * 942, 2660, 1171),
                (s * 1160, 2660, 1171),
                (s * 1250, 2660, 1090),
                (s * 1250, 2660, 999),
            ],
            14,
            c("gold"),
            9,
            4,
        )
        u = s * 1250
        b.jewel((u, 2660, 903), (95, 95, 129), c("bulb"), 24, 14)
        b.lathe(u, 2660, [(962, 0), (962, 107), (980, 111), (1023, 48), (1032, 44), (1032, 0)], "jade")
        b.drum(u, 2660, 960, 11, 112, "gold", 4)
        b.drum(u, 2660, 774, 16, 49, "brass")
        b.jewel((u, 2660, 767), (18, 18, 19), c("gold"))
        b.cord(
            [(x, 2660, 849), (x * 0.92, 2660, 865), (x * 0.8, 2660, 930), (x * 0.78, 2660, 1017)],
            12,
            c("gold"),
            8,
            4,
        )
        b.cord([(x, 2660, 1122), (x * 0.86, 2660, 1122)], 15, c("gold"))
    for y, w, d, h, r, mat in [
        (2660, 1520, 126, 348, 60, "gold"),
        (2660, 1498, 138, 318, 64, "jade"),
        (2660, 1455, 144, 277, 60, "dark"),
    ]:
        b.box(0, y, 1112, w, h, d, r, mat, 8, Matrix.Rotation(pi / 2, 3, "X"))
    for s in (-1, 1):
        for k in (-1, 1):
            b.cord([(s * 465, 2660 + 72 * k, 1070), (s * 633, 2660 + 72 * k, 1070)], 3, c("gold"))
            b.jewel((s * 608, 2660 + 72 * k, 1128), (31, 5, 21), c("letters"), 12, 5)
            for j in range(-1, 2):
                b.jewel(
                    (s * (608 + 26 * j), 2660 + 72 * k, 1172 - abs(j) * 11), (10, 5, 13), c("letters"), 8, 4
                )
    for rev, y in [(False, 2585), (True, 2735)]:
        write("SEVEN   PAWS", 0, y, 1156, 138, "letters", reverse=rev, spacing=1.15)
        write("C A F É     /     P A T I S S E R I E", 0, y, 1043, 53, "letters", reverse=rev, spacing=1.1)
    b.out("The arcade   /   opaline pendants", SIGN)


def boxlight(name, loc, target, energy, diam, tint):
    l = bpy.data.lights.new(name, "AREA")
    l.shape = "DISK"
    l.size = diam
    l.energy = energy
    l.color = tint
    o = object_in(name, l, PHOTO)
    o.location = loc
    o.rotation_euler = (V(target) - V(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def direct(cam, mid, angle, elev, width):
    a, b = radians(angle), radians(elev)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = width
    cam.location = V(mid) + V((sin(a) * cos(b), -cos(a) * cos(b), sin(b))) * 7
    cam.rotation_euler = (V(mid) - cam.location).to_track_quat("-Z", "Y").to_euler()


def setup():
    cabinet()
    marquee()
    service()
    for i, x in enumerate((-1550, 1550)):
        leafpot(x, 557, -124, 0.78, i + 4)
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new("Winter afternoon")
    sc.world.color = (0.29, 0.36, 0.48)
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 72
    sc.cycles.max_bounces = 5
    sc.cycles.use_denoising = True
    sc.cycles.adaptive_threshold = 0.032
    sc.cycles.seed = 4488
    sc.render.resolution_x = sc.render.resolution_y = 1024
    sc.render.resolution_percentage = 100
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.camera = object_in("Counter • front", bpy.data.cameras.new("Portrait"), "06   /   Lenses")
    direct(sc.camera, (0, 1.11, 0.34), 12, 32, 4.53)
    for name, loc, w, size, hue in [
        ("Window", (-2.5, -1.6, 4.4), 337, 3.6, (1, 0.83, 0.68)),
        ("Skylight", (2.7, -0.8, 2.3), 245, 3.2, (0.72, 0.89, 1)),
        ("Apricot", (-0.9, 3.4, 3.8), 527, 3, (1, 0.71, 0.45)),
        ("Card", (0, -3, 1.7), 133, 2.8, (1, 0.86, 0.79)),
    ]:
        boxlight(name, loc, (0, 1, 0.33), w, size, hue)
    for s in (-1, 1):
        l = bpy.data.lights.new("Bar glow", "POINT")
        l.energy = 8
        l.color = (1, 0.55, 0.16)
        l.shadow_soft_size = 0.21
        object_in(l.name, l, PHOTO).location = (s * 1.25, 2.47, 0.86)
    # Keep the softboxes out of the modelling viewport.
    for ob in collection(PHOTO).objects:
        ob.hide_set(True)
