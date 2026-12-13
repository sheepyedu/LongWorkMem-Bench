"""Flavour-specific accessories and the hollow chase vitrine."""


def beret(root, i):
    shell, a, b, c, base, ink = palette(i)
    cream = fondant()
    p = Piece(root, "prop")
    rz = Matrix.Rotation(-0.135, 3, "Y") @ Matrix.Rotation(0.39, 3, "X")
    normal = rz @ Vector((0, 0, 1))
    h = max((v.co / M).dot(normal) for v in piece(root, "head").data.vertices)
    at = Vector((-3, -25, 0))
    at.z = (h - normal.dot(at)) / normal.z + 0.04
    p.spin(
        [(0, 20, 16), (3.5, 23, 18), (5, 23, 18), (8, 32, 23), (14, 34, 25), (20, 28, 22), (23, 12, 10)],
        [b, cream, a, a, a, a],
        14,
        offset=at,
        rot=rz,
    )

    def hat(pos):
        return at + rz @ Vector(pos)

    # A miniature strawberry stalk in place of a wool button.
    p.spin(
        [(0, 3), (6, 7.6), (11, 8), (15, 5)],
        clay("Jam", "d91c37", 0.21, coat=0.25),
        10,
        offset=hat((0, -4, 22)),
        rot=rz,
    )
    for j, t in enumerate(angles(5)):
        p.egg(
            hat((5 * sin(t), -4 - 5 * cos(t), 37)),
            (2.9, 6, 1.65),
            clay("Pistachio", "65a439", 0.39),
            6,
            3,
            rz @ Matrix.Rotation(t, 3, "Z"),
        )
    for x, z in [(-3, 10), (3, 10), (0, 6)]:
        p.egg(hat((x, -11.1, z + 22)), (0.86, 0.57, 1.3), cream, 5, 3, rz)
    p.build()


def bow(root, i):
    shell, a, b, c, base, ink = palette(i)
    p = Piece(root, "prop")
    for s in [-1, 1]:
        rows = []
        for x, y, h, w, d in [
            (3, -33, 80, 3, 4),
            (11, -34, 80, 7, 6),
            (20, -32, 81, 10, 7),
            (24, -31, 81, 9, 6),
            (26, -31, 81, 6, 4),
        ]:
            rows.append([(s * x, y + d * sin(t), h + w * cos(t)) for t in angles(10)])
        p.loft(rows, lambda j, k: c if j == 2 else (b if k == 7 else a))
        p.badge(
            [(s * x, z) for x, z in [(4, 79), (14, 76), (20, 63), (13, 65), (9, 61), (5, 72)]],
            -37.8,
            -34,
            b,
        )
    p.egg((0, -35, 80), (7, 7, 8.7), b, 10, 5)
    # A mounting stud on the hidden face of the knot touches the chest.
    p.spin([(23.82, 1), (26, 4), (33, 5)], b, 8, offset=(0, 0, 80), rot=Matrix.Rotation(pi / 2, 3, "X"))
    p.egg((0, -41, 80), (4.7, 1.8, 4.7), gold(), 8, 4)
    p.badge(star(0, 80, 3.2), -43.2, -42.2, fondant(), True)
    p.build()


def glasses(root, i):
    _, a, b, c, _, iris = palette(i)
    p = Piece(root, "prop")
    bronze = clay("Tea brass", "a86e39", 0.24, 0.68)
    for s in [-1, 1]:
        p.tube(
            [(24 * s + 16.3 * cos(t), -49.3, 129 + 16.3 * sin(t)) for t in angles(20)],
            1.92,
            lambda j, k: bronze if j > 12 and k in (1, 2, 3) else b,
            n=5,
            loop=True,
            normal=(0, 1, 0),
        )
        p.tube(
            [
                (s * x, y, z)
                for x, y, z in [
                    (40, -49, 131),
                    (51, -46, 131),
                    (64, -31, 132),
                    (65, -3, 132),
                    (64, 7, 130),
                    (62, 12, 127),
                ]
            ],
            1.12,
            bronze,
            5,
            normal=(0, 0, 1),
        )
        p.egg((s * 41.6, -49.7, 131), (2.65, 2, 2.1), gold(), 7, 3)
    p.tube(
        [(x, -49.4, z) for x, z in [(-8.5, 130), (-5, 132), (0, 133), (5, 132), (8.5, 130)]],
        1.26,
        bronze,
        n=6,
        normal=(0, 1, 0),
    )
    p.build()


def scarf(root, i):
    _, a, b, c, _, iris = palette(i)
    brick = clay("Toasted croissant", "c45122", 0.61)
    sugar = fondant()
    p = Piece(root, "prop")
    # Rolled collar with alternating rib and a double knitted stripe.
    p.spin(
        [
            (76, 32.9, 26.9),
            (76, 37, 31),
            (78, 39, 33),
            (81, 39, 33),
            (85, 38, 32),
            (88, 36, 30),
            (88, 28.25, 23.34),
        ],
        lambda j, k: c if j == 2 else (a if k % 2 else brick),
        24,
        loop=True,
    )
    for s in (0, 1):
        x = 23 + 8 * s
        rows = []
        for z, y, w in [
            (43 + 10 * s, -60 + s * 1, 7),
            (49 + 10 * s, -60 + s * 1, 7),
            (53 + 10 * s, -60 + s * 1, 7),
            (68, -53 + s * 2, 8),
            (80, -33 + s, 7),
        ]:
            rows.append(
                [
                    (x + w * sin(t) + (80 - z) * 0.14, y - 3.55 * cos(t), z + 0.7 * sin(t))
                    for t in angles(7)
                ]
            )
        p.loft(rows, [brick, sugar, a, brick])
    for t in range(-4, 4):
        x = 6.5 * t + 2.5
        y = -32.2 * sqrt(1 - (x / 39) ** 2)
        p.tube([(x - 1.8, y - 0.25, 84.9), (x, y - 0.88, 82.6), (x + 1.8, y - 0.2, 84.9)], 0.56, sugar, 4)
    p.build()


def phones(root, i):
    _, a, b, c, _, iris = palette(i)
    p = Piece(root, "prop")
    foam = clay("Soft ear pads", "392852", 0.58)
    silver = clay("Soda chrome", "dab0e2", 0.23, 0.68)
    for s in [-1, 1]:
        rot = Matrix.Rotation(s * pi / 2, 3, "Y")
        p.spin(
            [(63.04, 17), (65, 22), (72, 23), (76, 22), (82, 20), (84, 10)],
            [foam, foam, silver, a, c],
            12,
            offset=(0, 0, 130),
            rot=rot,
        )
        path = [(s * 84, y, z) for y, z in [(-3, 128), (-3, 137), (4, 139), (4, 131)]]
        p.tube(path, 1.2, iris, 5, normal=(1, 0, 0))
        for y, z in [(-5, 127), (2, 130)]:
            p.egg((s * 84, y, z), (1.45, 3.1, 2.3), iris, 7, 3)
    ts = [pi * k / 14 for k in range(15)]
    rows = []
    for t in ts:
        rows.append(
            [
                ((77 + w) * cos(t), y, 146 + (69 + w) * sin(t))
                for w, y in [(-3, -7), (-2, -9), (2, -9), (2, 9), (-3, 7)]
            ]
        )
    p.loft(rows, lambda j, k: a if k in (1, 2, 3) else (c if k == 4 else b))
    p.build()


def royal(root, i):
    _, a, b, c, _, iris = palette(i)
    metal = gold()
    p = Piece(root, "prop")
    crown = []
    for z, r, h in [
        (174.55, 7, 0),
        (176.2, 16, 0),
        (180, 16, 0),
        (190, 20, 10),
        (190, 16.3, 10),
        (181, 12, 0),
    ]:
        crown.append([(r * sin(t), -r * cos(t), z + h * (j % 2 == 0)) for j, t in enumerate(angles(12))])
    p.loft(crown, [metal, metal, metal, metal, b])
    p.badge(star(0, 185, 6.6), -19.6, -15.8, stars(), True)
    p.build()
    p = Piece(root, "halo")
    p.tube(
        [(74 * cos(t), 56, 133 + 74 * sin(t)) for t in angles(32)], 2.0, metal, 4, True, normal=(0, 1, 0)
    )
    for deg in (29, 57, 90, 123, 151, 208, 332):
        t = radians(deg)
        p.badge(
            star(74 * cos(t), 133 + 74 * sin(t), 9 if deg == 90 else 7.35),
            52.7,
            58.5,
            stars() if deg in (57, 123) else metal,
            True,
        )
    p.tube([(0, 56, 15.02), (0, 56, 22), (0, 56, 60)], [4, 2.6, 2.25], metal, 6)
    p.build()
    p = Piece(root, "case")
    acrylic = clay("Optical acrylic", "d4f8ff", 0.088, alpha=0.108, transmit=0.94)
    # Hollow, open underneath. The inner and outer surfaces are bridged at the foot.
    rows = []
    for rx, ry, z in [
        (91, 78, 0),
        (91, 78, 224),
        (87, 74, 228),
        (86, 73, 226.8),
        (89.8, 76.8, 223.4),
        (89.8, 76.8, 0),
    ]:
        corner = 8
        rows.append(
            [
                (sx * (rx - corner) + corner * cos(t), sy * (ry - corner) + corner * sin(t), z)
                for j, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1)))
                for t in (j * pi / 2, j * pi / 2 + pi / 4, (j + 1) * pi / 2)
            ]
        )
    # Bridge both shells at the open bottom. Close the two roof panels separately.
    p.loft(rows[3:] + rows[:3], acrylic, flat=True)
    o = p.build()
    o.visible_shadow = False


def accessory(root, i):
    (beret, bow, glasses, scarf, phones, royal)[i - 1](root, i)
