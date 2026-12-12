"""Copper collar and slotted spherical service bell."""


def brass():
    p = Part("collar")
    section = [
        (59, 54, 271),
        (64, 59, 269),
        (67, 64, 271),
        (66, 62, 276),
        (66, 62, 287),
        (64, 59, 292),
        (59, 54, 291),
    ]

    def trim(i, j):
        if i == 3 and j in (2, 3, 16, 17):
            return "Collar light"
        return ["Copper", "Rolled brass", "Collar braid", "Copper", "Rolled brass", "Copper", "Copper"][i]

    p.rings(
        [[(x * sin(a), -97 - y * cos(a), z) for x, y, z in section] for a in loop(20)],
        lambda i, j: trim(j, i),
        cyclic=True,
    )
    p.oval((0, -159, 275), (7, 5, 7), "Rolled brass", 8, 3)
    p.build()
    p = Part("bell")
    p.torus((0, -163, 263), 6, 10, 2.35, "Brass", 10, 4, pi / 2)
    section = [
        (5, 215),
        (14, 220),
        (18, 229),
        (19, 232),
        (21, 233),
        (21, 236),
        (18, 237),
        (16, 244),
        (10, 250),
        (4, 253),
    ]
    p.rings(
        [
            [(r * sin(t), -177 + max(0, z - 237) * 0.76 - r * cos(t), z) for t in loop(12)]
            for r, z in section
        ],
        lambda i, j: "Brass" if i == 4 else "Chime",
    )
    p.build()


def model(detail=True):
    fresh()
    torso(detail)
    legs(detail)
    cable(detail)
    face(detail)
    if detail:
        brass()
    topology()
    save()
