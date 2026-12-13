"""The common slip mould and individual enamel decoration."""

# Fruit, edge shadow, sorbet, pedestal, iris.
SWATCHES = (
    ("ed425c", "9a1e45", "ff91a1", "ae304b", "593037"),
    ("97c354", "32624a", "d3e986", "417563", "284940"),
    ("60c3de", "256095", "beeafa", "3880a6", "154567"),
    ("e79038", "914029", "ffcf64", "97472c", "622e26"),
    ("9a80da", "503d9f", "dab2fa", "514381", "442777"),
    ("548adc", "152653", "80dffa", "1c3464", "091329"),
)


def palette(i):
    name = FLAVOURS[i - 1]
    a, b, c, d, e = SWATCHES[i - 1]
    shell = (
        clay("MAT_STD_VINYL", CREAM, 0.45)
        if i in (1, 2, 4, 5)
        else clay("MAT_FLEUR_DE_SEL", CREAM, 0.72)
        if i == 3
        else clay("MAT_MITHRIL", (0.36, 0.60, 0.87), 0.235, 0.95, coat=0.14)
    )
    main = clay(name + " / lacquer", a, 0.27, 0.38 if i == 6 else 0.025, coat=0.24)
    dark = clay(name + " / ganache", b, 0.30, 0.15 if i == 6 else 0)
    tint = clay(name + " / sorbet", c, 0.37)
    base = clay(name + " / pedestal", d, 0.26, 0.16, coat=0.27)
    iris = clay(name + " / eyes", e, 0.19, coat=0.5)
    return shell, main, dark, tint, base, iris


def fondant():
    return clay("Vanilla meringue", "fff2de", 0.38)


def cocoa():
    return clay("Burnt sugar", "402129", 0.28)


def stars():
    return clay("Starlight", "ffdd77", 0.21, 0.09, light=2)


def blank(i):
    c = bpy.data.collections.new(f"{i:02d}   " + FLAVOURS[i - 1])
    bpy.context.scene.collection.children.link(c)
    root = bpy.data.objects.new(f"FIG-{i:02d}", None)
    c.objects.link(root)
    root.empty_display_type = "CIRCLE"
    root.empty_display_size = 0.063
    root.location = (((i - 1) % 3 - 1) * 0.30, int(i > 3) * 0.30, 0)
    return root


def sculpt(root, i):
    shell, a, b, c, base, iris = palette(i)
    p = Piece(root, "base")
    p.spin([(0, 61.7), (1.95, 65), (12.7, 65), (15, 62.7)], base, 28)
    p.build()
    p = Piece(root, "body")
    p.spin(
        [
            (21, 21, 19, 1),
            (26, 33, 26, 1),
            (41, 40, 30, 2),
            (56, 38, 29, 2),
            (72, 33, 26, 1),
            (89, 27, 22),
            (96, 21, 18),
        ],
        shell,
        16,
        power=0.92,
    )
    p.build()
    p = Piece(root, "head")
    p.spin(
        [
            (88, 17, 14),
            (91, 34, 26),
            (98, 50, 36),
            (109, 60, 43.2),
            (121, 63, 46),
            (134, 62, 46),
            (147, 58, 42.5),
            (159, 49, 36),
            (168, 35, 27),
            (173, 20, 16),
            (174.5, 8, 7),
        ],
        shell,
        24,
        power=0.88,
    )
    p.build()
    # Rounded, slightly asymmetric ears with a recessed lining.
    for side, s in (("l", -1), ("r", 1)):
        p = Piece(root, "ear_" + side)
        outline = [(-24, -11), (-6, -14), (12, -11), (15, 3), (11, 22), (7, 25), (1, 23), (-13, 9)]
        z0 = 166 + (2 if (i == 5 and s == 1) else 0)
        rows = []
        for w, y in ((0.77, 19), (1.02, 7), (1, -7), (0.78, -16), (0.54, -16.6), (0.43, -15.2)):
            rows.append([(s * (39 + u * w), y + v * 0.105, z0 + v * w) for u, v in outline])
        p.loft(rows, [a, a, a, c, b if i == 6 else clay("Apricot lining", "ff948c", 0.40)])
        p.build()
        for end, t in (("front", -1), ("back", 1)):
            p = Piece(root, "paw_" + end + "_" + side)
            x = 20 if t < 0 else 27
            y = -24 if t < 0 else 17
            p.spin(
                [(15, 10, 11), (18, 14, 15.5), (26, 15, 16), (35, 11, 12), (38, 6, 7)],
                [fondant(), fondant(), shell, shell] if i != 6 else [b, c, shell, shell],
                8,
                offset=(s * x, y, 0),
                rot=Matrix.Rotation(0.12 * s, 3, "Z"),
            )
            p.build()
    p = Piece(root, "tail")
    sign = -1 if i in (2, 5) else 1
    path = [
        (15, 21, 35),
        (30, 26, 30),
        (42, 20, 31),
        (48, 10, 39),
        (51, 3, 50),
        (53, 1, 60),
        (51, -1, 66),
        (47, -2, 70),
        (44, -2, 69),
    ]
    p.tube(
        [(sign * x, y, z) for x, y, z in path],
        [7, 9, 9, 8.4, 8.1, 8.2, 7.8, 5, 2],
        [shell, shell, a, shell, a, c, a, a],
        7,
    )
    p.build()


def face_depth(root):
    mesh = piece(root, "head")
    bpy.context.view_layer.update()

    def front(x, z):
        ok, loc, _, _ = mesh.ray_cast((x * M, -0.20, z * M), (0, 1, 0))
        if not ok:
            raise ValueError((root.name, x, z))
        return loc.y / M

    return front


def features(root, i):
    shell, a, b, c, base, iris = palette(i)
    surface = face_depth(root)
    sugar = clay("Sugar glint", "fffaf1", 0.14, light=0.18)
    ink = cocoa() if i != 6 else clay("Vanilla gold", "ffdf85", 0.19, 0.5)
    pink = clay("Rosewater", "fb8480", 0.35) if i != 6 else clay("Polar violet", "ab99fa", 0.22, 0.31)
    dec = Piece(root, "paint")

    def print_on(p, points, m, ht=0.65, base=-0.55):
        p.badge(points, lambda x, z: surface(x, z) - ht, lambda x, z: surface(x, z) - base, m)

    for side, s in (("l", -1), ("r", 1)):
        eye = Piece(root, "eye_" + side)
        x, z = 24 * s, 129
        if i == 6:
            print_on(dec, star(x, z, 14, 0.52), iris, 1.4)
            print_on(eye, star(x, z, 11.2, 0.51), stars(), 2.5, 0.65)
        elif i == 4 or (i == 5 and s < 0):
            path = [
                (x + d, surface(x + d, z + h) - 0.85, z + h)
                for d, h in [(-7.8, -1.6), (-5.3, 1.2), (-2, 2.8), (1, 3), (5.2, 1.3), (7.8, -1.6)]
            ]
            eye.tube(path, [0.72, 1.85, 2, 2, 1.85, 0.72], iris, 6)
        else:
            w, h = {1: (6.4, 8.2), 2: (5.65, 7.25), 3: (5.2, 6.9), 5: (7, 8.6)}[i]
            eye.loft(
                [
                    [(u, surface(u, v) - d, v) for u, v in ellipse(x, z, w * r, h * r, 12)]
                    for r, d in [(1, -1), (1, 0.7), (0.79, 1.9), (0.36, 2.45)]
                ],
                iris,
            )
            print_on(dec, ellipse(x - 1.65, z + 2.8, 2.12, 2.12, 8), sugar, 3.05, 1.3)
            print_on(dec, ellipse(x + 2.1, z - 2, 0.91, 0.91, 6), sugar, 2.81, 1.72)
            if i != 3:
                print_on(dec, ellipse(x, z - 4.5, 2.87, 1.12, 8), c, 2.63, 1.55)
        eye.build()
        print_on(dec, ellipse(s * 36, 116 if i != 3 else 111.5, 7.3, 3.95, 10), pink, 1, -0.9)
        if i != 6:
            for dx in (-1.6, 1.65):
                x1 = s * 36 + dx
                z1 = 116 if i != 3 else 111.5
                print_on(
                    dec,
                    [
                        (x1 - 1, z1 - 1.64),
                        (x1 - 0.04, z1 - 1.64),
                        (x1 + 1.05, z1 + 1.64),
                        (x1, z1 + 1.64),
                    ],
                    fondant(),
                    1.55,
                    0.57,
                )
        for z1 in (120, 126):
            d = 1 if z1 > 121 else -1
            print_on(
                dec,
                [
                    (s * u, z1 + h)
                    for u, h in [(45, -1.1), (54, 1.9 * d - 0.4), (54, 1.9 * d + 0.45), (45, 1.02)]
                ],
                ink if i == 6 else b,
                1,
                -0.7,
            )
    # A small candy nose above a moulded double curve.
    nose = Piece(root, "nose")
    nose.egg((0, -46.2, 124), (3.45, 1.93, 2.48), ink, 8, 3)
    nose.build()
    p = Piece(root, "mouth")
    path = [
        (x, surface(x, z) - 0.48, z)
        for x, z in [
            (-6, 120),
            (-4.7, 118),
            (-2.6, 117.7),
            (0, 120.4),
            (2.6, 117.7),
            (4.7, 118),
            (6, 120),
        ]
    ]
    p.tube(path, [0.55, 1.1, 1.13, 1.18, 1.13, 1.1, 0.55], ink, 6, normal=(0, 1, 0))
    if i in (1, 4, 5):
        print_on(p, ellipse(0, 116.8, 2.85, 2.83, 8), pink, 0.35, -0.75)
    p.build()
    # Paired marquetry spots form each edition's forehead mark.
    if i == 6:
        print_on(dec, star(0, 151, 5.3), gold(), 0.93, -0.8)
    else:
        for s in (-1, 1):
            print_on(
                dec, [(s * x, z) for x, z in [(2, 153), (4, 150), (9, 153), (10, 157), (6, 157)]], a, 1
            )
    dec.build()
