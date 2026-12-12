"""Nox | folded haunches, narrow waist, suspended front fork and articulated tail."""

BACK = [
    (8, 0, 100, 39, 55, 0),
    (14, 0, 98, 63, 77, 0),
    (24, 0, 96, 79, 91, 0),
    (50, 0, 93, 89, 109, 1),
    (83, 0, 79, 95, 123, -4),
    (112, 0, 52, 91, 130, -10),
    (139, 0, 29, 88, 127, -11),
    (145, 0, 20, 86, 126, -11),
    (150, 0, 13, 83, 125, -11),
    (175, 0, -6, 80, 119, -13),
    (201, 0, -25, 80, 108, -15),
    (216, 0, -37, 82, 101, -13),
    (221, 0, -42, 82, 98, -11),
    (239, 0, -56, 78, 87, -4),
    (252, 0, -72, 72, 73, 1),
    (263, 0, -91, 64, 59, 1),
    (267, 0, -97, 58, 53, 0),
    (270, 0, -97, 57, 52, 0),
    (292, 0, -97, 57, 52, 0),
    (296, 0, -97, 61, 55, 0),
    (307, 0, -97, 62, 55, 0),
    (313, 0, -98, 47, 43, 0),
]
# x, y, z, external radius. The flexible spine curves around the right of the silhouette.
CABLE = [
    (0, 156, 62, 25),
    (22, 212, 56, 24),
    (88, 225, 43, 22),
    (148, 187, 33, 22),
    (177, 115, 26, 23),
    (184, 30, 24, 25),
    (181, -43, 27, 25),
    (161, -117, 34, 24),
    (155, -165, 56, 22),
    (173, -189, 113, 18),
    (214, -177, 142, 10),
]


def torso(detail):
    shell = Part("body")

    def seam(i, j):
        if i in (6, 7, 11, 15, 16, 17, 18):
            if i == 7 and j in (0, 1, 4, 11, 14, 15):
                return "Ion"
            return "Gasket" if i != 16 else "Wire"
        if i in (3, 4, 5):
            return "Rump"
        if i == 12 and j in (0, 15, 2, 13):
            return "Ion"
        if i in (9, 10, 12, 13, 14):
            return "Dorsal"
        return "Obsidian"

    rotunda(shell, BACK, seam if detail else "Obsidian")
    shell.build()
    if detail:
        bib = Part("chest")
        # Overlapping ceramic gorget shaped like the white shirt of a tuxedo.
        for i, (z, y, w, d) in enumerate(
            [(151, -111, 30, 12), (177, -128, 42, 12), (204, -138, 49, 12), (232, -144, 53, 9)]
        ):
            points = []
            for v in (0, 0.12, 0.89, 1):
                row = []
                width = w * (0.65 + 0.35 * v)
                for a in loop(10):
                    x = width * sin(a)
                    row.append((x, y - v * 5 - d * cos(a) + 0.005 * x * x, z + v * 25 - 21 * cos(a) ** 2))
                points.append(row)
            bib.rings(points, course(["Edge", "Porcelain", "Ice rim"]))
        # Recess the top of the breast guard underneath the suspension.
        bib.points = [(x, max(y, -149 - 0.004 * x * x), z) for x, y, z in bib.points]
        bib.build()


def legs(detail):
    for side, s in SIDES:
        # The heel, toe pads and instep are one editable unit on each leg.
        for front in (True, False):
            p = Part("paw_" + ("f" if front else "b") + side)
            if front:
                sections = [
                    (0, 42, -134, 22, 31, 0),
                    (4, 42, -135, 27, 36, 0),
                    (10, 42, -137, 29, 36, 0),
                    (25, 42, -132, 28, 33, -2),
                    (31, 42, -125, 25, 25, -1),
                    (36, 42, -122, 23, 21, -1),
                    (42, 43, -122, 23, 21, -1),
                    (46, 43, -121, 24, 22, -1),
                    (83, 46, -115, 26, 24, -5),
                    (120, 49, -107, 26, 25, -6),
                    (126, 49, -104, 24, 24, -5),
                    (138, 49, -99, 23, 21, -3),
                    (146, 50, -98, 29, 29, -3),
                    (181, 54, -94, 33, 36, -4),
                    (206, 57, -94, 30, 35, 0),
                    (221, 55, -91, 18, 23, 0),
                ]
                names = [
                    "Gasket",
                    "Porcelain",
                    "Porcelain",
                    "Porcelain",
                    "Wire",
                    "Gasket",
                    "Ion",
                    "Shin",
                    "Shin",
                    "Carbide",
                    "Gasket",
                    "Brass",
                    "Shoulder",
                    "Shoulder",
                    "Carbide",
                ]
            else:
                sections = [
                    (0, 84, 8, 25, 52, 0),
                    (5, 85, 9, 31, 57, 0),
                    (20, 85, 12, 33, 57, 0),
                    (29, 87, 17, 30, 50, 0),
                    (34, 88, 22, 29, 48, -1),
                    (38, 88, 25, 29, 47, -1),
                    (52, 89, 41, 30, 44, -4),
                    (68, 85, 64, 32, 39, -4),
                    (78, 81, 81, 20, 24, 0),
                ]
                names = ["Gasket", "Porcelain", "Porcelain", "Edge", "Ion", "Carbide", "Obsidian", "Gasket"]
            rotunda(
                p,
                [(z, s * x, y, w, d, r) for z, x, y, w, d, r in sections],
                course(names) if detail else "Carbide",
                12 if front else 10,
            )
            if detail:
                for j in (-1, 0, 1):
                    x = s * ((42 if front else 85) + j * 17)
                    y = (-161 if front else -36) + abs(j) * 3
                    p.oval((x, y, 13), (11.5, 17, 12.8), "Porcelain", 6, 4 if front else 3)
            p.build()
        # Egg-shaped hind quarter, tucked in front of the hock.
        p = Part("haunch_" + side)
        sections = [
            (18, 78, 95, 28, 42),
            (26, 88, 86, 43, 73),
            (55, 89, 74, 51, 93),
            (98, 89, 62, 54, 95),
            (123, 88, 57, 52, 91),
            (130, 88, 57, 51, 89),
            (134, 87, 57, 51, 88),
            (157, 84, 55, 47, 76),
            (181, 80, 52, 36, 56),
            (190, 77, 51, 25, 39),
            (196, 73, 55, 13, 22),
        ]
        rotunda(
            p,
            [(z, x * s, y, w, d, -8) for z, x, y, w, d in sections],
            course(
                [
                    "Gasket",
                    "Obsidian",
                    "Thigh",
                    "Thigh",
                    "Edge",
                    "Gasket",
                    "Cowl",
                    "Cowl",
                    "Cowl",
                    "Carbide",
                ]
            )
            if detail
            else "Obsidian",
            14,
        )
        p.build()
        if detail:
            p = Part("hip_" + side)
            socket(p, (141 * s, 62, 108), (s, -0.04, 0.09), 35, True)
            p.build()
            p = Part("shoulder_" + side)
            socket(p, (86 * s, -96, 182), (s, -0.15, 0.11), 23, True)
            p.build()


def cable(detail):
    p = Part("tail")
    path = vec_path(CABLE, 5)
    radii = [v.w * (0.82 if i % 5 == 0 else 0.86 if i % 5 == 1 else 1) for i, v in enumerate(path)]

    def joint(i, j):
        if i >= len(path) - 4:
            return "Signal" if i != len(path) - 3 else "Ice rim"
        if i % 5 == 0:
            return "Gasket"
        if i % 5 == 1:
            return "Brass" if i // 5 in (2, 7, 9) else "Edge"
        if i % 5 == 4:
            return "Gasket"
        if i % 5 == 2 and i // 5 in (1, 4, 6, 8):
            return "Ion"
        return "Tail panels" if j % 4 else "Obsidian"

    p.tube([v.xyz for v in path], radii, joint if detail else "Carbon", 8, guide=(0, 0, 1))
    p.points = [(x, y, max(0.65, z)) for x, y, z in p.points]
    p.build()
