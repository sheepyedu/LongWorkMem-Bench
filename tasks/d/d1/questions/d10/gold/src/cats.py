"""Seven portrait sculptures. All parts are separate closed shells under their own rig."""

from forms import *

COATS = {
    1: ("Buttermilk", "f1dcc2", "795447", "4a3636", "fff4dc", "63b5ed", "223c82", "f89794"),
    2: ("Earl Grey", "8a9fae", "596e85", "384253", "fff0d4", "f9b544", "903921", "dd827c"),
    3: ("Fig", "d99989", "a95c60", "8d444e", "ffcfb2", "a9d975", "277678", "ce636f"),
    4: ("Marmalade", "f39a3a", "bb5222", "84311c", "fff0c8", "7ad6aa", "146052", "ed8781"),
    5: ("Sesame", "ffebc9", "df7231", "373342", "fff8dc", "aace64", "126c52", "ef8277"),
    6: ("Walnut", "88604a", "533837", "332630", "e3b788", "f6c245", "aa451e", "bb6967"),
    7: ("Oolong", "273451", "111729", "090b19", "d5edf3", "56f6ff", "3089f0", "ff6699"),
}
SIZES = {i: 1.28 if i == 6 else 1.0 for i in COATS}
HEAD_SCALE = {1: 1.02, 2: 1.055, 3: 0.91, 4: 1.015, 5: 0.975, 6: 1.0, 7: 0.985}


def factor(i):
    return 0.92 if i == 3 else 1


def palette(k, id):
    name, a, b, c, d, e, f, g = COATS[k]
    smooth = k in (2, 4)
    robot = k == 7

    def dye(role, col, rough=0.46, metal=0, coat=0, glow=0, skin=0, velvet=0):
        return paint(id + " • " + role, col, rough, metal, coat, glow, skin, velvet)

    result = {}
    for role, col in zip(["coat", "shade", "deep", "milk"], [a, b, c, d]):
        result[role] = dye(
            role,
            col,
            0.30 if robot else 0.69 if smooth else 0.58,
            0.91 if robot and role != "milk" else 0,
            0.32 if robot else 0.025,
            skin=0.17 if k == 3 else 0,
            velvet=0.17 if k in (1, 6) else 0.08 if k == 5 else 0,
        )
    result.update(
        iris=dye("Iris", e, 0.22, 0.06, 0.42, 1.85 if robot else 0),
        rim=dye("Limbal ring", f, 0.26, 0.1, 0.34, 0.95 if robot else 0),
        jet=dye("Pupil", "140e1b" if k != 7 else "061029", 0.21, 0.02, 0.43),
        glint=dye("Catchlights", "fffdf2", 0.19, 0.02, 0.5, 0.55),
        leather=dye("Nose", g, 0.29, 0.04, 0.31, 0.9 if robot else 0),
        ink=dye("Ink", "452531" if not robot else "143054", 0.61),
        pink=dye(
            "Rosewater",
            "cf7474" if k != 7 else "fc528f",
            0.56,
            0.18 if robot else 0,
            glow=1.5 if robot else 0,
            skin=0.12 if k == 3 else 0,
        ),
        pale=dye("Pearl", "ffc3a6" if k != 7 else "55e9fa", 0.45, glow=1.15 if robot else 0),
        line=dye("Whisker", "faf0d6" if not robot else "62f9ff", 0.48, glow=1.15 if robot else 0),
        bronze=dye("Copper", (0.56, 0.23, 0.10), 0.29, 0.84, 0.24),
        clasp=dye("Fastener", "f0b456", 0.26, 0.83, 0.33),
        piping=dye(
            "Enamel",
            ["125a65", "863145", "31526d", "147d6c", "ba533c", "163d43", "0b1923"][k - 1],
            0.33,
            0.16,
            0.27,
        ),
    )
    return result


class Cat:
    def __init__(self, k, x, y):
        self.k = k
        self.id = f"CAT-{k:02d}"
        self.s = SIZES[k]
        self.flat = k == 5
        self.seat = self.id + "   /   " + COATS[k][0]
        self.root = object_in(self.id, None, self.seat)
        self.root.empty_display_size = 0.022
        self.root.location = (x, y, 0)
        self.m = palette(k, self.id)
        self.w, self.h, self.d = (
            175 * HEAD_SCALE[k],
            (123 if k != 3 else 117),
            (142 if k not in (2, 3) else 145 if k == 2 else 134),
        )
        self.root["atelier"] = COATS[k][0]

    def part(self, role, b):
        return b.build(self.id + "__" + role, self.seat, self.root, self.s, self.flat)

    def torso(self):
        m = self.m
        k = self.k
        wide = {1: 1.03, 2: 1.0, 3: 0.83, 4: 1.32, 5: 1.0, 6: 1.045, 7: 0.93}[k]
        b = Surface()
        rows = [
            (0, 99, 5, 0, 0),
            (0, 99, 11, 68, 88),
            (0, 99, 27, 109, 119),
            (0, 95, 55, 134, 139),
            (0, 84, 94, 146, 153),
            (0, 67, 132, 142, 156),
            (0, 40, 166, 132, 141),
            (0, 9, 195, 115, 113),
            (0, -22, 221, 99, 88),
            (0, -41, 234, 81, 72),
            (0, -54, 243, 74, 61),
            (0, -54, 268, 74, 61),
            (0, -54, 286, 74, 62),
            (0, -54, 296, 60, 52),
            (0, -54, 300, 0, 0),
        ]
        rows = [(x, y, z, w * wide if z <= 221 else w, h) for x, y, z, w, h in rows]
        if self.flat:
            rows = [rows[j] for j in [0, 2, 4, 6, 7, 9, 10, 11, 12, 14]]

        def coat(i, j, v):
            x, y, z = v
            if k == 5:
                return m[
                    (
                        "deep"
                        if (x < -33 and z > 98) or (x > 65 and z < 86)
                        else "shade" if (x > 8 and y > 28) or (x < -15 and z < 68) else "coat"
                    )
                ]
            if i in (6, 7, 8, 9) and min(j, 23 - j) < (2 if i == 6 else 4):
                return m["milk"]
            if k == 1 and y > 128 and z < 110:
                return m["shade"]
            if (
                k in [2, 4, 6]
                and y > 47
                and ((i in [3, 5] and y > 100 + abs(x) * 0.23) or (i == 7 and abs(x) > 61))
            ):
                return m["shade"]
            if k == 3 and y > 112 and x < -26:
                return m["shade"]
            if k == 7:
                if i == 4 and y > 20:
                    return m["deep"]
                if y > 100 and i == 6:
                    return m["pale"]
                if j % 5 == 2 and y > 50:
                    return m["shade"]
            return m["coat"]

        def bib(v, i, a):
            if not self.flat and 5 <= i <= 8 and cos(a) > 0.25:
                v.z += (1 - cos(a)) * 26 * exp(-(((i - 7) / 1.29) ** 2))
            return v

        b.profile(rows, coat, 12 if self.flat else 24, power=0.90 if k == 7 else 1.0, warp=bib)
        self.part("body", b)
        for side, s in [("l", -1), ("r", 1)]:
            for front in [True, False]:
                x = s * ((47 if k == 3 else 54) if front else (116 if k == 3 else 138 if k == 4 else 126))
                y = -109 if front else 55
                w = 0.85 if k == 3 else 1.03 if k == 1 else 1
                if front:
                    dims = [
                        (0, -7, 0, 0),
                        (0, -7, 32, 39),
                        (8, -10, 44, 51),
                        (24, -13, 46, 58),
                        (39, -9, 42, 52),
                        (52, 4, 36, 39),
                        (84, 15, 35, 38),
                        (126, 19, 37, 41),
                        (162, 27, 36, 37),
                        (183, 37, 29, 32),
                        (199, 44, 0, 0),
                    ]
                else:
                    dims = [
                        (0, -33, 0, 0),
                        (0, -33, 33, 42),
                        (8, -35, 47, 59),
                        (22, -38, 49, 65),
                        (39, -30, 47, 62),
                        (51, -10, 38, 43),
                        (70, 11, 43, 63),
                        (104, 21, 54, 81),
                        (140, 18, 48, 67),
                        (165, 11, 27, 38),
                        (178, 10, 0, 0),
                    ]
                if self.flat:
                    dims = [dims[i] for i in (0, 1, 3, 5, 7, 8, 10)]
                coords = [
                    (x * (1 - max(0, z - 52) * (0.0014 if front else 0.0018)), y + off, z, width * w, depth)
                    for z, off, width, depth in dims
                ]

                def sock(i, j, p):
                    if p.z < (76 if k == 1 else 48):
                        if k == 1:
                            return m["deep" if p.z < 18 else "shade"]
                        return m["milk" if k != 3 else "coat"]
                    if k == 5:
                        return m["deep" if (s > 0) == front else "shade"]
                    if k == 7 and i in (5, 7):
                        return m["pale" if i == 5 else "deep"]
                    if k in [2, 4, 6] and i == 6:
                        return m["shade"]
                    return m["coat"]

                b = Surface()
                b.profile(coords, sock, n=9 if self.flat else 14, power=0.84 if k == 7 else 1.0)
                self.part("paw_" + ("f" if front else "b") + side, b)
                if not self.flat:
                    toes = Surface()
                    for j in [-1, 0, 1]:
                        toes.jewel(
                            (x + 20 * w * j, y + (-56 if front else -89) + abs(j) * 4, 18),
                            (14 * w, 16 if front else 15, 15),
                            m["shade" if k == 1 else "milk" if k != 3 else "coat"],
                            8,
                            4,
                        )
                    self.part("toes_" + ("f" if front else "b") + side, toes)

    def tail(self):
        k = self.k
        m = self.m
        s = 1 if k in (1, 3, 5, 6, 7) else -1
        thick = {1: 1.14, 2: 0.96, 3: 0.50, 4: 1.02, 5: 0.91, 6: 1.25, 7: 0.84}[k]
        lift = {1: 160, 2: 240, 3: 314, 4: 120, 5: 183, 6: 265, 7: 284}[k]
        b = Surface()
        coords = [
            (22, 197, 83),
            (120, 240, 72),
            (213, 213, 62),
            (254, 124, 59),
            (263, 25, 61),
            (266, -32, 99),
            (252, -65, lift * 0.77),
            (225, -77, lift),
        ]
        if k in [1, 4, 5]:
            coords[-2:] = [(248, -118, 78), (184, -158, lift * 0.78), (133, -179, lift)]
        if k == 3:
            coords[-1] = (203, -27, lift)
        if k == 7:
            coords[-1] = (226, -88, lift)
        points = [(s * x, y, z) for x, y, z in coords]

        def mark(i, j, p):
            if k == 7:
                return m["pale" if i in (5, 10, 15, 19) else "deep" if i % 2 else "coat"]
            if k == 5:
                return m["shade" if i < 14 else "deep"]
            if k == 3:
                return m["shade" if i >= 20 else "coat"]
            if k in (1, 6):
                return m[
                    "deep" if i >= (22 if k == 1 else 19) else "shade" if i % 6 < 4 or k == 1 else "coat"
                ]
            return m["milk" if i >= (22 if k == 4 else 20) else "shade" if i % 5 < 2 else "coat"]

        b.cord(
            points,
            [thick * w for w in [25, 31, 37, 42, 43, 41, *([36] if len(coords) == 9 else []), 31, 10]],
            mark,
            n=8 if self.flat else 12,
            sub=2 if self.flat else 3,
        )
        self.part("tail", b)

    def collar(self):
        b = Surface()
        m = self.m
        low = self.flat
        section = [
            (-4, -12),
            (3, -12),
            (6, -9),
            (6, -6),
            (6, 6),
            (6, 9),
            (3, 12),
            (-4, 12),
            (-5, 10),
            (-5, -10),
        ]
        if low:
            section = [(-4, -12), (5, -12), (5, -7), (5, 7), (5, 12), (-4, 12)]

        def finish(i, j, v):
            return m["piping"] if i == (2 if low else 3) and abs(v.x) > 18 else m["bronze"]

        b.ring((0, -54, 257), (85, 74), section, finish, n=16 if low else 28)
        # The padded liner touches the nape. The buckle stays clear of the fur.
        b.jewel((0, 12.501, 257), (17, 5.5, 9), m["piping"], 8, 4)
        self.part("collar", b)
        if not low:
            b = Surface()
            for a in [-0.93, -0.49, 0.49, 0.93, pi]:
                b.jewel((90 * sin(a), -54 - 80 * cos(a), 257), (3.6, 3.6, 3.6), m["clasp"], 7, 4)
            self.part("rivets", b)

    def head(self):
        k, m, w, h, d = self.k, self.m, self.w, self.h, self.d
        b = Surface()
        n, r = (16, 9) if self.flat else (32, 18)
        rings = []
        for i in range(r + 1):
            a = pi * (i / r - 0.5)
            z0 = 407 + h * signpow(sin(a), 0.94)
            row = []
            for j in range(n if 0 < i < r else 1):
                t = tau * j / n
                z = z0
                u = min(j, n - j)
                if k == 1 and 4 <= i <= 13:
                    # Open inverted V, two rounded points outside the eye line.
                    t += (
                        (-1 if j > n / 2 else 1)
                        * ({1: -0.149, 2: -0.09, 3: -0.042}.get(u, 0))
                        * exp(-(((i - 10) / 1.36) ** 2))
                    )
                    z += exp(-(((i - 11) / 1.69) ** 2)) * [3, 4, 9, 11, 5, -11, -10, -5, 0][min(8, u)]
                    z += exp(-(((i - 6) / 1.78) ** 2)) * [2, 4, 0, -2, 3, 13, 6, 3, 0][min(8, u)]
                elif k in (2, 4, 6, 7) and 4 <= i <= 11:
                    z += exp(-(((i - 8) / 1.86) ** 2)) * [7, 4, -2, -9, -14, -17, -10, -5, 0][min(8, u)]
                # Broad cheeks and a lightly squared forehead, tapering to the chin.
                q = signpow(cos(a), 0.87) * (1 + 0.047 * exp(-(((z - 375) / 26) ** 2)))
                x = w * q * signpow(sin(t), 0.91)
                y = -54 - d * q * signpow(cos(t), 0.94)
                if k == 3:
                    x *= 0.88 + 0.16 * min(1, max(0, (z - 351) / 82))
                if k == 6:
                    y -= max(0, cos(t)) ** 4 * exp(-(((z - 367) / 30) ** 2)) * 11
                row.append((x, y, z))
            rings.append(row)

        def pattern(i, j, v):
            x, y, z = v
            a = abs(x)
            if k == 5:
                if x < -18 and z > 395 + max(0, y + 127) * 0.18:
                    return m["deep"]
                if x > 36 and z > 370 or x < -87 and z < 353:
                    return m["shade"]
                return m["coat" if z > 362 else "milk"]
            if k == 1:
                if min(j, n - 1 - j) < 5 and 6 <= i <= 10:
                    if i < 10 and min(j, n - 1 - j) == 0:
                        return m["milk"]
                    return m["shade"]
                return m["shade" if y > 15 and z > 445 else "coat"]
            if k == 3:
                return m["shade" if y > 12 and x > 18 else "coat"]
            if k == 7:
                if min(j, n - 1 - j) < 3 and i < 8:
                    return m["milk"]
                if i in (10, 11) and y > -97:
                    return m["deep"]
                if y > 5 and i == 9:
                    return m["pale"]
                return m["shade" if z < 359 or a > 150 else "coat"]
            if min(j, n - 1 - j) < 5 and i < 8:
                return m["milk"]
            if y < -114 and a < 18 and z < 404 and k == 6:
                return m["milk"]
            if y > -91 and (i in (7, 10) and a > 73 or (j % 6 == 2 and z > 420)):
                return m["shade"]
            return m["coat"]

        b.loft(rings, pattern)
        self.part("head", b)
        for side, s in [("l", -1), ("r", 1)]:
            self.ear(side, s)
            self.eye(side, s)
        self.mouth()
        self.finishes()

    def ear(self, side, s):
        m, k = self.m, self.k
        b = Surface()
        if k == 2:
            # The fold runs over the ridge and down past the front attachment.
            b.profile(
                [
                    (122 * s, -68, 452, 0, 0),
                    (135 * s, -80, 466, 36, 29),
                    (135 * s, -82, 483, 49, 34),
                    (133 * s, -95, 506, 51, 39),
                    (127 * s, -100, 519, 38, 28),
                    (126 * s, -95, 527, 0, 0),
                ],
                lambda i, j, p: m["shade" if p.y < -103 else "coat"],
                16,
            )
            b.profile(
                [
                    (149 * s, -158, 428, 0, 0),
                    (148 * s, -155, 436, 13, 9),
                    (146 * s, -147, 451, 28, 14),
                    (138 * s, -140, 474, 39, 17),
                    (132 * s, -128, 496, 46, 20),
                    (126 * s, -116, 516, 34, 13),
                    (122 * s, -110, 524, 0, 0),
                ],
                lambda i, j, p: m["shade" if i >= 2 else "deep"],
                14,
            )
            self.part("ear_" + side, b)
            return
        # Sculpt the pinna about a rounded triangular rim, then inset the concha.
        span = 1.21 if k == 3 else 0.99 if k == 6 else 1.0
        ht = {3: 1.46, 6: 1.23, 5: 0.94, 7: 1.10}.get(k, 1.0)
        base = {3: 93, 6: 104}.get(k, 107)
        z0 = 462
        outline = [
            (-63, -4),
            (-55, 21),
            (-39, 44),
            (-18, 69),
            (9, 94),
            (36, 112),
            (50, 117),
            (58, 114),
            (64, 98),
            (68, 75),
            (70, 44),
            (69, 12),
            (61, -10),
            (43, -28),
            (17, -34),
            (-14, -34),
            (-44, -25),
        ]
        if self.flat:
            outline = outline[::2]

        def pin(x, z, depth):
            x *= span
            return (
                s * (base + x + (0.21 * z if k == 3 else 0)),
                -73 - depth + (z - 30) * 0.21 + x * 0.22,
                z0 + z * ht,
            )

        rings = [[pin(6, 33, -42)]]
        for scale, depth in (
            [(0.83, -25), (1, 4), (0.91, 30), (0.71, 36), (0.45, 19)]
            if not self.flat
            else [(1, 5), (0.85, 30), (0.64, 28)]
        ):
            rings.append([pin(5 + (x - 5) * scale, 30 + (z - 30) * scale, depth) for x, z in outline])
        rings.append([pin(5, 30, 11)])

        def lining(i, j, v):
            if i >= (3 if self.flat else 4):
                return m["pale" if i == 5 and v.z < 514 else "pink"]
            if k == 7:
                return m["iris" if i == 3 else "deep"]
            if k in (1, 6) and i < 3:
                return m["deep" if v.z > 534 else "shade"]
            if k == 5 and s < 0:
                return m["deep"]
            if k == 5:
                return m["shade"]
            return m["coat"]

        b.loft(rings, lining)
        self.part("ear_" + side, b)
        if k == 6:
            b = Surface()
            for i in [-1, 0, 1]:
                b.cord(
                    [
                        pin(47 + i * 9, 100, 7),
                        pin(52 + i * 9, 116, 6),
                        pin(66 + i * 13, 151 - abs(i) * 16, 4),
                    ],
                    [8, 5, 0.6],
                    m["deep"],
                    n=6,
                )
            self.part("tuft_" + side, b)

    def eye(self, side, s):
        k, m = self.k, self.m
        w = {1: 37, 2: 42, 3: 40, 4: 34, 5: 35, 6: 32, 7: 36}[k]
        h = {1: 42, 2: 43, 3: 37, 4: 36, 5: 39, 6: 33, 7: 31}[k]
        x = 70 if k not in (2, 3, 6) else {2: 74, 3: 61, 6: 72}[k]
        c = V((s * x, -54 - self.d * 0.931 - (3 if k == 6 else 0), 401))
        rot = Matrix.Rotation(s * 0.34, 3, "Z") @ Matrix.Rotation(
            -s * (0.15 if k in (3, 6, 7) else 0.055), 3, "Y"
        )
        # Ring topology keeps the pupil, iris and lid in the same solid.
        b = Surface()
        n = 12 if self.flat else 20
        rings = [[c + rot @ V((0, 20, 0))]]
        rows = [
            (1.0, 3, 0),
            (0.99, -5, 0),
            (0.90, -11, -2),
            (0.77, -14, -2),
            (0.64, -16, 2),
            (0.55, -17, 3),
        ]
        if self.flat:
            rows = [rows[i] for i in (0, 2, 4)]
        for scale, y, z in rows:
            r = []
            for j in range(n):
                t = tau * j / n
                px = w * cos(t) * scale
                if scale <= 0.64 and k in (3, 6, 7):
                    px *= 0.65
                r.append(c + rot @ V((px, y, h * sin(t) * scale + z)))
            rings.append(r)
        rings.append([c + rot @ V((0, -19, 2))])

        def iris(i, j, p):
            if self.flat:
                return m["jet" if i in (0, 1, 3) else "iris" if p.z < 404 else "rim"]
            if i in (0, 1, 2, 6):
                return m["jet"]
            if k == 7:
                return m["iris" if i in (3, 5) else "rim"]
            return m["rim" if i == 3 or p.z >= 409 else "iris"]

        b.loft(rings, iris)
        b.jewel(
            c + rot @ V((-w * 0.31, -18, h * 0.36)),
            (w * 0.225, 4, h * 0.215),
            m["glint"],
            7 if self.flat else 10,
            4,
        )
        if not self.flat:
            b.jewel(c + rot @ V((w * 0.31, -18, -h * 0.13)), (3.9, 2.5, 3.9), m["glint"], 7, 4)
        self.part("eye_" + side, b)

    def mouth(self):
        k = self.k
        m = self.m
        y = -54 - self.d * (1 if k != 3 else 0.99) - (10 if k == 6 else 0)
        b = Surface()
        for s in (-1, 1):
            b.jewel(
                (s * 21, y + 2, 361),
                (32 if k != 6 else 37, 20, 22 if k != 6 else 26),
                m["milk" if k != 3 else "pale"],
                9 if self.flat else 16,
                5 if self.flat else 8,
                p=0.91,
            )
        self.part("muzzle", b)
        b = Surface()
        b.profile(
            [
                (0, y - 15, 365, 0, 0),
                (0, y - 15, 369, 8, 7),
                (0, y - 15, 378, 17, 10),
                (0, y - 15, 383, 15, 7),
                (0, y - 15, 385, 0, 0),
            ],
            m["leather"],
            7 if self.flat else 12,
            power=0.85,
        )
        self.part("nose", b)
        b = Surface()
        for s in (-1, 1):
            b.cord(
                [
                    (0, y - 15.2, 356),
                    (9 * s, y - 17.9, 350),
                    (17 * s, y - 17.6, 350),
                    (24 * s, y - 17, 355),
                ],
                [2.0, 1.9, 1.8, 0.7],
                m["ink"],
                5,
                1 if self.flat else 2,
            )
        b.cord([(0, y - 16, 371), (0, y - 16.5, 356)], [1.6, 1.9], m["ink"], 5)
        self.part("smile", b)
        if k != 3:
            for s, side in [(-1, "l"), (1, "r")]:
                b = Surface()
                for i, tilt in enumerate((11, -11)):
                    b.cord(
                        [
                            (s * 36, y - 5, 361 - 6 * i),
                            (s * 59, y - 14, 362 - 6 * i),
                            (s * 125, y - 17, 364 + tilt),
                            (s * (197 - 12 * i), y - 13, 363 + tilt * 1.65),
                        ],
                        [1.55, 1.28, 0.95, 0.29],
                        m["line"],
                        5,
                    )
                self.part("whiskers_" + side, b)

    def finishes(self):
        k = self.k
        m = self.m
        from mathutils.bvhtree import BVHTree

        brain = bpy.data.objects[self.id + "__head"].data
        tree = BVHTree.FromPolygons(
            [v.co * (1000 / self.s) for v in brain.vertices], [p.vertices[:] for p in brain.polygons]
        )
        b = Surface()

        def draw(coords, widths, key, sub=1):
            line = []
            for x, z in coords:
                p, no, _, _ = tree.ray_cast(V((x, -390, z)), Y)
                if p is None:
                    return
                line.append(p - no * 0.65)
            b.cord(line, widths, m[key], 5, sub)

        for s in (-1, 1):
            if k in (2, 4, 6):
                for q in (0, 1):
                    x = s * (31 + 34 * q)
                    draw(
                        [
                            (x * 1.10, 509 - 6 * q),
                            (x, 493 - 5 * q),
                            (x * 0.83, 472 - 4 * q),
                            (x * 0.77, 456 - 3 * q),
                        ],
                        [5, 9, 8, 0.9],
                        "shade",
                    )
                for j in (0, 1):
                    draw(
                        [(s * 159, 404 - j * 21), (s * 145, 395 - j * 21), (s * 122, 384 - j * 21)],
                        [7, 8, 0.8],
                        "shade",
                    )
            if k == 3:
                for j in (0, 1, 2):
                    draw(
                        [(s * 43, 456 + j * 11), (s * 22, 452 + j * 11), (s * 1, 450 + j * 11)],
                        [0.4, 2.25, 1.1],
                        "shade",
                    )
            if k == 7:
                draw(
                    [(s * 137, 442), (s * 124, 455), (s * 113, 464), (s * 90, 469), (s * 62, 470)],
                    [2, 3, 4, 3, 2],
                    "iris",
                )
                draw([(s * 156, 393), (s * 132, 368), (s * 113, 365)], [5, 7, 2], "pale")
                draw([(s * 134, 409), (s * 128, 403), (s * 118, 397)], [2, 3, 2], "pink")
            else:
                draw(
                    [(s * 52, 447), (s * 70, 452), (s * 86, 452)],
                    [1.2, 4.4, 1.4],
                    "milk" if k not in (1, 3) else "deep",
                    2,
                )
            if k in (1, 2, 4, 5):
                draw([(s * 106, 367), (s * 118, 368), (s * 126, 371)], [1.9, 4.4, 1.8], "pink", 2)
        self.part("markings", b)
        if k in (1, 6):
            b = Surface()
            for s in (-1, 1):
                for i in range(3):
                    z = 355 + i * 19
                    b.cord(
                        [
                            (s * (128 + i * 4), -82, z),
                            (s * (156 + i * 6), -76, z - 9),
                            (s * (179 + i * 5), -60, z - 18),
                        ],
                        [19, 16, 1.1],
                        m["coat" if i != 1 else "shade"],
                        7,
                    )
            self.part("sideburns", b)
        if k == 7:
            b = Surface()
            for s in (-1, 1):
                rot = Matrix.Rotation(s * pi / 2, 3, "Z")
                b.jewel((s * 167, -44, 410), (49, 18, 47), m["deep"], 12, 6, p=0.68, rot=rot)
                b.jewel((s * 182, -44, 410), (38, 7, 38), m["iris"], 12, 4, p=0.72, rot=rot)
                b.jewel((s * 187, -44, 410), (30, 7, 30), m["coat"], 12, 4, p=0.72, rot=rot)
            self.part("phones", b)
            b = Surface()
            for s in (-1, 1):
                for a in (0, 1, 2):
                    b.jewel(
                        (s * 196, -44, 399 + 11 * a),
                        (3, 9 + 8 * (a == 1), 3),
                        m["pale" if a != 1 else "pink"],
                        8,
                        4,
                        p=0.75,
                    )
            self.part("meters", b)

    def sculpt(self):
        self.torso()
        self.tail()
        self.collar()
        self.head()
        return self.root


def bind(id):
    root = bpy.data.objects[id]
    k = int(id[-2:])
    s = SIZES[k] * 0.001
    arm = bpy.data.armatures.new(id + " • skeleton")
    o = object_in(id + "__rig", arm, root.users_collection[0].name, root)
    arm.display_type = "STICK"
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, a, b, parent=None):
        x = arm.edit_bones.new(name)
        x.head = V(a) * s
        x.tail = V(b) * s
        if parent:
            x.parent = arm.edit_bones[parent]

    bone("pelvis", (0, 117, 41), (0, 117, 112))
    bone("spine", (0, 117, 112), (0, 24, 179), "pelvis")
    bone("chest", (0, 24, 179), (0, -54, 248), "spine")
    bone("neck", (0, -54, 248), (0, -54, 308), "chest")
    bone("head", (0, -54, 308), (0, -179, 308), "neck")
    bone("tail", (0, 197, 83), ((1 if k in (1, 3, 5, 6, 7) else -1) * 120, 240, 72), "pelvis")
    bone("charm", (0, -133, 250), (0, -142, 215), "neck")
    for side, t in [("l", -1), ("r", 1)]:
        bone("ear." + side, (96 * t, -54, 449), (135 * t, -108, 512), "head")
        bone("eye." + side, (65 * t, -159, 401), (65 * t, -197, 401), "head")
        for a in ("f", "b"):
            bottom = (56 * t, -105, 31) if a == "f" else (122 * t, 41, 31)
            bone(
                "leg." + a + side,
                (64 * t, -41, 182) if a == "f" else (99 * t, 84, 148),
                bottom,
                "chest" if a == "f" else "pelvis",
            )
            bone("paw." + a + side, bottom, (bottom[0], bottom[1] - 42, 20), "leg." + a + side)
    bpy.ops.object.mode_set(mode="OBJECT")
    o.select_set(False)
    for ob in list(root.children):
        if ob.type == "MESH":
            skin(ob, o, s)
    return o


def skin(obj, arm, s):
    role = obj.name.split("__")[-1]
    groups = {}

    def put(name, idx, w=1.0):
        if w < 1e-6:
            return
        if name not in groups:
            groups[name] = obj.vertex_groups.new(name=name)
        groups[name].add([idx], w, "REPLACE")

    for v in obj.data.vertices:
        z = v.co.z / s
        if role == "body":
            t = min(2, max(0, (z - 48) / 87))
            for name, w in [("pelvis", 1 - t), ("spine", 1 - abs(1 - t)), ("chest", t - 1)]:
                put(name, v.index, w)
            continue
        if role.startswith(("paw_", "toes_")):
            t = max(0, min(1, (z - 41) / 41))
            put("paw." + role[-2:], v.index, 1 - t)
            put("leg." + role[-2:], v.index, t)
            continue
        key = {"collar": "neck", "rivets": "neck", "bell": "charm", "tail": "tail"}.get(role, "head")
        if role.startswith(("ear_", "tuft_")):
            key = "ear." + role[-1]
        if role.startswith("eye_"):
            key = "eye." + role[-1]
        put(key, v.index)
    obj.parent = arm
    obj.modifiers.new("Articulation", "ARMATURE").object = arm


def revise(id):
    root = bpy.data.objects[id]
    rig = bpy.data.objects[id + "__rig"]
    k = int(id[-2:])
    silver = paint(id + " • brushed silver", (0.62, 0.66, 0.70), 0.30, 0.94, 0.23)
    charcoal = paint(id + " • inlay", (0.47, 0.54, 0.63), 0.23, 0.91, 0.29)
    slot = bpy.data.objects[id + "__collar"].data.materials
    slot[0] = silver
    slot[1] = charcoal
    b = Surface()
    b.ring(
        (0, -136.2, 243),
        (8, 9),
        [(2, -2.2), (2, 2.2), (-2, 2.2), (-2, -2.2)],
        silver,
        n=14,
        rot=Matrix.Rotation(pi / 2, 3, "X"),
    )
    b.profile(
        [
            (0, -143, 191, 0, 0),
            (0, -143, 195, 11, 11),
            (0, -143, 203, 19, 19),
            (0, -143, 210, 21, 21),
            (0, -143, 212, 22.5, 22.5),
            (0, -143, 216, 22.5, 22.5),
            (0, -143, 217, 21, 21),
            (0, -143, 228, 16, 16),
            (0, -143, 235, 8, 8),
            (0, -143, 237, 0, 0),
        ],
        lambda i, j, v: charcoal if i in [3, 4, 5] else silver,
        18,
    )
    ink = paint(id + " • bell vent", "242032", 0.33, 0.49)
    b.jewel((0, -162, 206), (3.4, 1.6, 3.4), ink, 8, 4)
    b.cord([(0, -162, 206), (0, -156, 199), (0, -149, 194), (0, -143, 192)], [1.3, 1.5, 1.4, 1.1], ink, 5)
    bell = b.build(id + "__bell", root.users_collection[0].name, root, SIZES[k])
    skin(bell, rig, SIZES[k] * 0.001)
    pb = rig.pose.bones["head"]
    q = pb.bone.matrix_local.to_3x3()
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (q.inverted() @ Matrix.Rotation(radians(20), 3, "Z") @ q).to_quaternion()
    bpy.context.view_layer.update()
