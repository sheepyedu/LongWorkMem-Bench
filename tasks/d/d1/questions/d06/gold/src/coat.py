"""An elongated recumbent trunk with bent hocks, metacarpals and brush tail."""

SIDES = (("l", 1), ("r", -1))

# y, widest half-breadth, brisket, spine. The front tapers into the ruff.
TRUNK = [
    (-258, 22, 113, 174),
    (-245, 55, 79, 203),
    (-218, 90, 59, 228),
    (-178, 109, 43, 265),
    (-126, 119, 35, 301),
    (-72, 128, 26, 331),
    (-17, 132, 20, 353),
    (37, 133, 19, 357),
    (100, 132, 16, 347),
    (149, 142, 15, 344),
    (210, 152, 16, 347),
    (264, 148, 21, 332),
    (308, 121, 35, 301),
    (335, 82, 71, 253),
    (350, 31, 126, 189),
]
# Cross sections in the tilted collar frame. The fur compresses at the band.
THROAT = [
    (-157, 73, 71),
    (-116, 112, 91),
    (-81, 137, 106),
    (-48, 139, 121),
    (-24, 132, 128),
    (-16, 122, 126),
    (0, 122, 126),
    (16, 122, 126),
    (25, 134, 134),
    (49, 129, 130),
    (79, 112, 107),
    (104, 93, 79),
    (127, 74, 50),
]
BRUSH = [
    (0, 283, 153, 42),
    (63, 358, 153, 52),
    (158, 351, 139, 55),
    (226, 292, 96, 56),
    (266, 210, 68, 63),
    (269, 94, 67, 68),
    (254, -36, 72, 74),
    (242, -160, 76, 78),
    (220, -262, 81, 72),
    (185, -332, 103, 58),
    (151, -377, 123, 43),
    (98, -409, 118, 13),
]


def trunk():
    p = Part("body")
    rows = []
    for i, (y, rx, bottom, top) in enumerate(TRUNK):

        def pt(a):
            # Oval rib cage, full lower flanks and a shallow dorsal ridge.
            z = (top + bottom) / 2 + (top - bottom) / 2 * cos(a)
            x = rx * sin(a) * (1 - 0.08 * cos(a))
            return (x, y, z)

        rows.append([pt(t) for t in loop(16)])
    p.rings(rows, "Smoke mantle")
    c = Vector((0, -155, 310))
    rot = Matrix.Rotation(0.49, 3, "X")
    throat = []
    for z, x, y in THROAT:
        row = []
        for a in loop(16):
            point = c + rot @ Vector((x * sin(a), -y * cos(a), z))
            if z < -24:
                point.y += 0.52 * (z + 24)
            if z > 25 and point.z > 397:
                point.z = 397 + 16 * (1 - exp((397 - point.z) / 24))
            row.append(point)
        throat.append(row)
    p.rings(throat, "Fawn bib")
    p.build()


def paws():
    for side, s in SIDES:
        # An uninterrupted skin from the bent elbow through the wrist to the toes.
        for front in (True, False):
            key = "paw_" + ("f" if front else "b") + side
            p = Part(key)
            if front:
                profile = [
                    (-439, 66, 27, 12, 33),
                    (-428, 66, 45, 3, 47),
                    (-408, 66, 51, 0, 59),
                    (-379, 66, 49, 0, 69),
                    (-342, 72, 39, 3, 75),
                    (-294, 80, 40, 6, 88),
                    (-248, 89, 47, 7, 107),
                    (-198, 90, 53, 10, 132),
                    (-149, 87, 57, 14, 179),
                    (-99, 87, 54, 29, 233),
                    (-63, 82, 39, 69, 251),
                    (-48, 74, 18, 117, 209),
                ]
            else:
                profile = [
                    (3, 132, 21, 11, 39),
                    (16, 134, 36, 2, 53),
                    (33, 137, 43, 0, 63),
                    (64, 139, 44, 0, 76),
                    (108, 138, 40, 4, 86),
                    (157, 134, 49, 7, 114),
                    (210, 118, 52, 8, 127),
                    (260, 94, 50, 24, 133),
                    (287, 87, 21, 60, 108),
                ]
            rows = []
            for i, (y, c, w, a, b) in enumerate(profile):
                offset = 12 if front and s < 0 and i < 5 else 0
                row = []
                for t in loop(12):
                    tx = sin(t)
                    z = a + (b - a) * (0.5 + 0.5 * cos(t))
                    if i < 5 and cos(t) < -0.75:
                        z = a
                    row.append((s * (c + w * tx), y + offset, z))
                rows.append(row)
            p.rings(rows, "Mittens" if front else "Spats")
            for j in (-1, 0, 1):
                if front:
                    center = (s * (67 + j * 28), -430 + abs(j) * 6 + (12 if s < 0 else 0), 24)
                else:
                    center = (s * (134 + j * 22), 13 + abs(j) * 5, 23)
                p.oval(
                    center,
                    (22 if front else 17, 30 if front else 21, 24.1 if front else 22.5),
                    "Winter cream",
                    6,
                    4 if front else 3,
                    0.08 * j * s,
                )
            p.build()
        thigh = Part("haunch_" + side)
        rows = []
        for z, c, y, rx, ry in [
            (30, 125, 164, 31, 40),
            (52, 128, 157, 49, 78),
            (88, 128, 163, 60, 101),
            (143, 121, 170, 68, 117),
            (205, 109, 184, 69, 113),
            (256, 99, 205, 60, 96),
            (289, 93, 218, 41, 73),
            (303, 86, 220, 17, 26),
        ]:
            rows.append([(s * (c + rx * sin(t)), y - ry * cos(t), z) for t in loop(10)])
        thigh.rings(rows, "Brindled flanks").build()


def brush():
    spine = vec_path(BRUSH, 2)
    p = Part("tail")
    p.tube(
        [v.xyz for v in spine],
        [v.w for v in spine],
        "Smoke rings",
        14,
        guide=(0, 0, 1),
        flat=1,
        twists=0.46,
        ripple=0.071,
    )
    # Slightly flattened underside where the long brush rests on the pad.
    p.points = [(x, y, max(0.85, z)) for x, y, z in p.points]
    p.build()


def bib(detail):
    if not detail:
        return
    p = Part("ruff")
    # Two staggered fans fall from the neck onto the brisket.
    for side, s in SIDES:
        for i in range(5):
            a = 0.70 + i * 0.46
            direct = Vector((s * sin(a), -cos(a), 0))
            b = Vector((0, -141, 223)) + direct * 98
            mid = Vector((0, -118, 162)) + direct * 141
            tip = Vector((0, -97, 74 + 9 * i)) + direct * (163 + (i % 2) * 13)
            p.tube(
                [b, mid, tip],
                [36, 39, 1.1],
                "Fawn locks" if i < 3 else "Guard ash",
                5,
                guide=direct,
                flat=0.52,
            )
        for i in range(3):
            a = 0.15 + i * 0.34
            direct = Vector((s * sin(a), -cos(a), 0))
            points = [
                Vector((0, -119, 215)) + direct * 93,
                Vector((0, -115, 154)) + direct * 143,
                Vector((0, -72, 50 + i * 16)) + direct * 169,
            ]
            p.tube(points, [30, 38, 1.3], "Ivory locks", 5, guide=direct, flat=0.52)
    # Part the chest fur to leave space behind the bell and below the brush.
    p.points = [
        (x - 0.42 * max(0, x - 102) * exp(-(((y + 150) / 97) ** 2)), max(y, -248 - 0.0009 * x * x), z)
        for x, y, z in p.points
    ]
    p.build()
