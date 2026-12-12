"""Faceted brow, scanning optics, folded receiver fins and jaw plates."""

SKULL = [
    (295, 34, -127, 31),
    (300, 55, -128, 52),
    (308, 69, -130, 63),
    (319, 80, -132, 70),
    (338, 93, -134, 76),
    (350, 99, -133, 78),
    (365, 102, -132, 81),
    (388, 103, -130, 82),
    (405, 99, -128, 81),
    (415, 95, -126, 79),
    (431, 85, -121, 73),
    (445, 65, -117, 56),
    (452, 43, -115, 39),
    (456, 20, -114, 18),
]


def skull(detail):
    p = Part("head")
    rows = []
    for z, w, y, d in SKULL:
        row = []
        for a in loop(24):
            x = w * sin(a)
            depth = y - d * cos(a)
            if cos(a) > 0:
                depth -= 5 * exp(-(((z - 350) / 32) ** 2)) * exp(-((x / 21) ** 2))
                depth += 8 * exp(-(((abs(x) - 46) / 23) ** 2) - ((z - 380) / 18) ** 2)
            row.append((x, depth, z))
        rows.append(row)

    def mask(i, j):
        if i <= 2:
            return "Jaw"
        if i == 3 and j in (2, 3, 20, 21):
            return "Ion"
        if i in (3, 4):
            return "Jaw"
        if 5 <= i <= 8:
            return "Visor"
        return "Helmet"

    p.rings(rows, mask if detail else "Helmet")
    p.build()


def receivers(detail):
    for label, s in SIDES:
        p = Part("ear_" + label)
        # A swept, slightly hollow triangular pinna. The light guide follows its inner lip.
        outline = [
            (-1, -0.66),
            (-0.82, -0.91),
            (-0.63, -0.97),
            (0.688, -1.0),
            (0.88, -0.89),
            (0.98, -0.69),
            (1, -0.15),
            (0.86, 0.53),
            (0.28, 1),
            (-0.50, 0.89),
            (-0.89, 0.42),
        ]
        rows = []
        for x, y, z, span, r in [
            (58, -120, 403, 31, 27),
            (62, -117, 421, 44, 31),
            (69, -111, 440, 43, 30),
            (84, -100, 475, 32, 23),
            (100, -95, 509, 18, 14),
            (108, -92, 530, 7, 6),
            (109, -92, 536, 2, 2),
        ]:
            ring = []
            for j, (u, v) in enumerate(outline):
                dy = v * r + (0.42 * r if j in (2, 3) and z >= 440 else 0)
                ring.append((s * (x + u * span), y + dy - 0.26 * u * span, z + 0.20 * span * u))
            rows.append(ring)

        def trim(i, j):
            if 1 <= i <= 4:
                if j in (1, 3):
                    return "Lumen" if i < 4 else "Amber"
                if j == 2:
                    return "Concha"
                if j in (0, 4):
                    return "Edge"
                if j in (6, 9) and i > 1:
                    return "Carbon"
            return "Carbide" if i < 5 else "Wire"

        p.rings(rows, trim if detail else "Obsidian")
        p.build()
        if detail:
            # Circular receivers sit on the skull, independent from ear rotation.
            p = Part("reader_" + label)
            socket(p, (102 * s, -126, 383), (s, 0.015, 0.08), 34)
            p.build()


def optics():
    for label, s in SIDES:
        p = Part("eye_" + label)

        def optic(t, rad, d):
            u = cos(t) * rad
            v = sin(t) * rad
            return (
                s * (45 + 31 * u),
                -205 + 12 * u + 6 * u * u + v * 2 - d,
                378 + v * 22.5 * (0.78 + 0.22 * abs(sin(t))) + 5 * u,
            )

        spec = [
            (0.77, -22),
            (1.115, -1),
            (1.10, 3),
            (1.025, 5.5),
            (0.945, 5.5),
            (0.91, 6),
            (0.56, 12.8),
            (0.19, 15.2),
        ]
        rows = [[optic(a, r, d) for a in loop(20)] for r, d in spec]
        p.rings(
            rows,
            course(["Lens seal", "Blue steel", "Chrome", "Lens seal", "Reticle", "Scanner", "Scanner"]),
        )
        signs(p, "Scanner", lambda i: True, lambda x, y, z: (0.5 + (x - 45 * s) / 61, 0.5 + (z - 378) / 61))
        p.build()


def face(detail):
    skull(detail)
    receivers(detail)
    optics()
    p = Part("nose")
    p.rings(
        [
            [(w * sin(a), y - d * cos(a), z) for a in loop(9)]
            for z, y, w, d in [
                (331, -228, 2, 3),
                (337, -225, 10, 9),
                (343, -220, 14, 14),
                (347, -216, 12, 14),
                (349, -212, 7, 9),
            ]
        ],
        course(["Nasal seal", "Nose", "Nose", "Nasal rim"]),
    )
    p.build()
    p = Part("muzzle")
    p.oval((0, -199, 317), (32, 21, 12), "Ice rim", 10, 4)
    p.oval((0, -207, 322), (31, 17, 6), "Gasket", 8, 3)
    for label, s in SIDES:
        p.oval((s * 20, -206, 334), (26, 21, 16), "Muzzle", 10, 5, s * -0.18)
    p.build()
    if not detail:
        return
    for label, s in SIDES:
        p = Part("cheek_" + label)
        for i in range(2):
            line = [
                (s * 36, -202, 337 - 7 * i),
                (s * 65, -191, 346 - 9 * i),
                (s * 88, -171, 361 - 8 * i),
                (s * 99, -149, 359 - 10 * i),
            ]
            p.tube(
                line,
                [2.4, 7.3, 7, 0.6] if not i else [1.1, 2.2, 2.7, 0.6],
                "Carbide" if not i else "Signal",
                5,
                guide=(0, -1, 0),
                flat=0.72,
            )
        p.build()
        p = Part("whiskers_" + label)
        for i in range(3):
            coords = [
                (s * (24 + 4 * i), -217 + 1.8 * i, 331 + 5 * i),
                (s * (91 + 6 * i), -239 + 7 * i, 336 + 9 * i),
                (s * (142 + 8 * i), -249 + 11 * i, 327 + 15 * i),
            ]
            p.tube(coords, [0.95, 0.67, 0.18], "Filament", 3)
        p.build()
