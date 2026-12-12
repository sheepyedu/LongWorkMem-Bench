"""Sculpted lynx tips, almond eyelids, a long bridge and paired whisker pads."""

SKULL = [
    (291, 40, -260, 42),
    (303, 74, -255, 73),
    (322, 98, -248, 90),
    (345, 119, -241, 109),
    (365, 131, -234, 114),
    (387, 138, -228, 117),
    (411, 138, -224, 116),
    (434, 133, -220, 118),
    (454, 126, -216, 117),
    (473, 117, -211, 110),
    (492, 102, -206, 100),
    (508, 79, -202, 84),
    (518, 48, -199, 58),
    (523, 19, -198, 22),
]


def skull():
    p = Part("head")
    rows = []
    for z, w, cy, d in SKULL:
        row = []
        for a in loop(26):
            x = w * sin(a)
            y = cy - d * cos(a)
            if cos(a) > 0:
                y -= 10 * (abs(x) / 140) ** 2 * cos(a)
                y += 6 * exp(-(((abs(x) - 58) / 28) ** 2) - ((z - 420) / 18) ** 2)
                y -= 9 * exp(-((x / 23) ** 2) - ((z - 383) / 41) ** 2)
            row.append((x, y, z))
        rows.append(row)
    p.rings(rows, "Lynx mask", vs=[(row[0] - 291) / 232 for row in SKULL]).build()


def ears(detail):
    for label, s in SIDES:
        p = Part("ear_" + label)
        rows = []
        # Concave inner pinna with a rolled leading edge and convex back.
        for z, cx, cy, w, d in [
            (455, 85, -216, 39, 29),
            (483, 87, -213, 60, 41),
            (503, 93, -207, 60, 39),
            (538, 109, -198, 48, 32),
            (576, 126, -187, 31, 20),
            (614, 137, -177, 13, 10),
            (630, 141, -174, 3, 4),
        ]:
            row = []
            for a in loop(12):
                x = sin(a)
                y = (-cos(a) + 1.02 * max(0, cos(a)) ** 4) if z >= 503 else -cos(a)
                row.append((s * (cx + w * x), cy + d * y - 0.22 * w * x, z))
            rows.append(row)
        p.rings(rows, "Velvet ear", vs=[0, 0.16, 0.275, 0.475, 0.69, 0.91, 1])
        if detail:
            for i in range(3):
                p.tube(
                    [
                        (s * (55 + 22 * i), -242 + 4 * i, 480 + i * 2),
                        (s * (66 + 18 * i), -230 + i, 505 + i * 3),
                        (s * (71 + 16 * i), -219, 548 + 2 * i),
                    ],
                    [11, 5, 0.32],
                    "Fawn locks",
                    5,
                    flat=0.38,
                )
            for i in range(2):
                p.tube(
                    [
                        (s * (129 + i * 6), -228, 493 + i * 19),
                        (s * (125 + i * 6), -222, 516 + i * 19),
                        (s * (114 + i * 6), -209, 542 + i * 16),
                    ],
                    [7, 4, 0.3],
                    "Fawn locks",
                    4,
                    flat=0.6,
                )
        p.build()
        if detail:
            t = Part("tuft_" + label)
            for i in range(5):
                dx = (i - 2) * 4
                t.tube(
                    [
                        (s * (136 + dx), -179 + dx * 0.45, 602 + abs(dx)),
                        (s * (142 + dx), -175 + dx * 0.7, 629 - abs(dx) * 0.6),
                        (s * (148 + dx * 2), -160 + dx * 0.55, 677 - abs(dx) * 4 + (3 if i == 1 else 0)),
                    ],
                    [6, 4, 0.38],
                    "Ear pencil" if i != 4 else "Sable",
                    4,
                    flat=0.65,
                )
            t.build()


def eyes():
    for label, s in SIDES:
        p = Part("eye_" + label)
        n = 18

        def eye(t, r, depth):
            u = r * cos(t)
            h = r * sin(t) * (0.84 + 0.16 * abs(sin(t)))
            # The eyelid curves around the globe and rakes up towards the temple.
            return (s * (56 + 33 * u), -332 + 12 * u + 3 * h + 6 * u * u - depth, 419 + 22 * h + 3.2 * u)

        rows = [
            [eye(t, r, y) for t in loop(n)]
            for r, y in [
                (0.79, -19),
                (1.085, 0),
                (1.02, 4),
                (0.96, 4),
                (0.925, 5.2),
                (0.57, 9.2),
                (0.17, 11.5),
            ]
        ]
        mats = ["Kohl", "Kohl", "Kohl", "Waterline", "Tourmaline", "Tourmaline"]
        p.rings(rows, lambda i, j: mats[i])
        # Planar mapping of the cornea preserves the vertical slit on the domed eye.
        for face_index, face in enumerate(p.faces):
            if p.slots[p.labels[face_index]] == "Tourmaline":

                def uv(k):
                    x, y, z = p.points[k]
                    return (0.5 + (s * x - 56) * s / 63, 0.5 + (z - 419) / 63)

                p.maps[face_index] = [uv(k) for k in face]
        p.build()


def cheeks():
    p = Part("sideburns")
    for side, s in SIDES:
        for i in range(6):
            x = 90 + 5 * sin(i * 1.5)
            z = 449 - i * 16.5
            y = -269 + 4 * i
            points = [
                (s * x, y, z),
                (s * (127 + 5 * sin(i)), y + 12, z - 12),
                (s * (158 + 10 * sin(i * 0.92) + 2 * i), y + 62, z - 33),
            ]
            p.tube(
                points,
                [23, 26 - 1.1 * i, 1.5],
                ["Guard ash", "Guard sable", "Guard ash", "Fawn locks", "Ivory locks", "Ivory locks"][i],
                5,
                guide=(0, -1, 0),
                flat=0.59,
            )
        for i in range(4):
            z = 440 - 23 * i
            p.tube(
                [(s * 95, -198, z + 23), (s * 140, -202, z), (s * (157 + i * 7), -176, z - 32 - i * 3)],
                [31, 28, 1.6],
                "Guard ash" if i < 3 else "Fawn locks",
                5,
                flat=0.7,
            )
    p.build()


def muzzle(detail):
    p = Part("nose")
    # Triangular leather with two cut-in nostril markings.
    p.rings(
        [
            [(w * sin(t), y - d * cos(t), z) for t in loop(9)]
            for z, w, y, d in [
                (354, 4, -400, 5),
                (361, 13, -399, 9),
                (371, 23, -395, 14),
                (377, 20, -391, 12),
                (379, 8, -387, 4),
            ]
        ],
        "Rose leather",
    )
    for _, s in SIDES:
        p.oval((s * 11, -405, 368), (6, 2.3, 3.3), "Nostril", 6, 3, -0.45 * s)
    p.build()
    p = Part("muzzle")
    p.oval((0, -347, 310), (53, 36, 26), "Winter cream", 10, 5)
    p.oval((0, -350, 317), (55, 33, 8), "Nostril", 8, 4)
    p.oval((0, -347, 372), (30, 35, 40), "Honey bridge", 10, 5)
    for _, s in SIDES:
        p.oval((s * 29, -357, 340), (46, 42, 33), "Frost pads", 12, 6, -0.18 * s)
    p.build()
    if not detail:
        return
    p = Part("whiskers")
    for _, s in SIDES:
        for i in range(6):
            start = 42 + 7 * sin(i * 1.3)
            length = 132 + 28 * sin(0.78 * i)
            pts = [
                (
                    s * (start + length * t),
                    -390 - (16 + 2 * i) * sin(t * 2.2) + 7 * i * t * t,
                    354 - 4 * i + (49 - 6 * i) * t - (38 + 3 * i) * t * t,
                )
                for t in [0, 0.28, 0.56, 0.81, 1]
            ]
            p.tube(pts, [0.80, 0.73, 0.56, 0.37, 0.10], "Silver silk", 3)
        for i in range(3):
            p.tube(
                [
                    (s * (45 + 7 * i), -324, 454),
                    (s * (56 + 14 * i), -351, 481 - i * 6),
                    (s * (100 + 22 * i), -352, 508 - i * 13),
                ],
                [0.85, 0.54, 0.14],
                "Silver silk",
                3,
            )
    p.build()
