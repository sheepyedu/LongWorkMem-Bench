"""A planished copper collar, working bail, upholstered perch and turned pedestals."""


def jewellery():
    p = Part("collar")
    tilt = 0.49
    c = Vector((0, -155, 310))
    rot = Matrix.Rotation(tilt, 3, "X")
    section = [(0, -13), (6, -16), (8, -12), (8, 12), (6, 16), (0, 13)]
    rows = []
    for t in loop(26):
        rows.append([c + rot @ Vector(((125 + d) * sin(t), -(130 + d) * cos(t), z)) for d, z in section])
    p.rings(rows, lambda i, j: "Copper" if j not in (1, 3) else "Rose gold", cyclic=True)
    p.build()
    p = Part("bell")
    p.torus((0, -278, 221), 10, 16, 3.2, "Rose gold", 10, 4, pi / 2)
    p.oval((0, -277, 239), (7, 6, 7), "Rose gold", 7, 4)
    section = [
        (4, 152),
        (13, 155),
        (20, 162),
        (24, 173),
        (25, 179),
        (27, 181),
        (27, 184),
        (24, 186),
        (21, 194),
        (13, 201),
        (5, 204),
    ]
    p.rings(
        [
            [(r * sin(t), -283 + 0.29 * max(z - 187, 0) - r * cos(t), z) for t in loop(12)]
            for r, z in section
        ],
        lambda i, j: "Rose gold" if i == 5 else "Hammered bell",
    )
    p.build()


def rounded(rx, ry, rad, seg=8):
    curve = []
    for j in range(4):
        cx = (rx - rad) * (1 if j in (0, 3) else -1)
        cy = (ry - rad) * (1 if j < 2 else -1)
        for i in range(seg + 1):
            a = (i / seg + j) * pi / 2
            curve.append(Vector((cx + rad * cos(a) + 46, cy + rad * sin(a) - 23, 0)))
    return curve


def furniture(detail):
    # The deck top is the support datum, with a broad level contact patch.
    deck = Part("support")
    section = [
        (-75, 25),
        (-75, 6),
        (-73, 2),
        (-70, 0),
        (-65, 0),
        (-64, 1.5),
        (-62, 1.5),
        (-61, 0),
        (-55, 0),
        (-52, 4),
        (-51, 8),
        (-46, 14),
        (-41, 9),
        (-35, 4),
        (-26, 2),
        (-18, 2),
        (-10, 6),
        (-4, 16),
        (-1, 26),
        (0, 39),
        (0, 54),
    ]

    def rim(d):
        return rounded(426 - d, 489 - d, 168 - d)

    def finish(i, j):
        return (
            "Brass"
            if i in (4, 5, 6)
            else "Oiled walnut"
            if i < 10
            else "Midnight piping"
            if i == 10
            else "Petrol twill"
        )

    deck.rings([[q + Vector((0, 0, z)) for q in rim(d)] for z, d in section], finish)
    o = deck.build()
    for face in o.data.polygons:
        if len(face.vertices) > 5:
            face.use_smooth = False
    base = Part("support_foot")
    base.rings(
        [
            [q + Vector((0, 0, z)) for q in rounded(330 - d, 397 - d, 185 - d)]
            for z, d in [
                (-335, 24),
                (-332, 20),
                (-327, 19),
                (-326, 10),
                (-321, 3),
                (-317, 1),
                (-313, 0),
                (-309, 0),
                (-308, 2),
                (-305, 2),
                (-304, 0),
                (-298, 0),
                (-292, 3),
                (-288, 9),
                (-287, 20),
            ]
        ],
        lambda i, j: "Brass" if i in (7, 8, 9) else "Oiled walnut",
    )
    foot = base.build()
    for face in foot.data.polygons:
        if len(face.vertices) > 5:
            face.use_smooth = False
    post = Part("support_pillars")
    for x, y in [(-111, -209), (201, 161), (-111, 164), (201, -206)]:
        steps = [
            (82, -287),
            (82, -282),
            (80, -279),
            (75, -276),
            (71, -273),
            (70, -269),
            (70, -263),
            (67, -262),
            (65, -254),
            (65, -237),
            (62, -233),
            (62, -125),
            (65, -121),
            (65, -98),
            (70, -96),
            (70, -92),
            (74, -90),
            (81, -85),
            (82, -75),
        ]
        post.rings(
            [[(x + r * sin(a), y - r * cos(a), z) for a in loop(26)] for r, z in steps],
            lambda i, j: "Brass" if i in (4, 5, 6, 13, 14, 15) else "Linen" if i == 10 else "Oiled walnut",
        )
        if detail:
            for k in range(14):
                post.torus((x, y, -229 + 7.7 * k), 62, 62, 4.1, "Linen", 23, 6)
    post.build()
    if detail:
        p = Part("support_piping")
        for z, d, r, col in [
            (-32, 4, 3.4, "Pale welt"),
            (-40, 9, 3, "Midnight piping"),
            (-49, 11, 2.3, "Brass"),
        ]:
            pts = rim(d)
            rows = []
            for j, q in enumerate(pts):
                tangent = (
                    (pts[(j + 1) % len(pts)] - q).normalized() + (q - pts[j - 1]).normalized()
                ).normalized()
                normal = Vector((tangent.y, -tangent.x, 0))
                rows.append([q + r * cos(a) * normal + Vector((0, 0, z + r * sin(a))) for a in loop(7)])
            p.rings(rows, col, cyclic=True)
        p.build()
        p = Part("support_topstitch")
        edge = rim(25)
        for i, a in enumerate(edge):
            b = edge[(i + 1) % len(edge)]
            k = max(1, round((b - a).length / 16))
            for j in range(k):
                p.tube(
                    [mix(a, b, (j + t) / k) + Vector((0, 0, -0.8)) for t in (0.15, 0.85)],
                    [1.02, 1.02],
                    "Flax thread",
                    5,
                    guide=(0, 0, 1),
                    flat=0.75,
                )
        p.build()


def model(detail=True):
    fresh()
    trunk()
    paws()
    brush()
    skull()
    ears(detail)
    muzzle(detail)
    eyes()
    if detail:
        cheeks()
        bib(detail)
        jewellery()
    furniture(detail)
    topology()
    save()
