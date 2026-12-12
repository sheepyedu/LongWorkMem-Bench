"""Pip, a tuxedo kitten made of solid interlocking voxel forms."""

from grid import *


def torso(fine):
    b = Solid("body")
    # Reclining haunch, rising chest and a narrower collar socket.
    for bottom, top, width, front, back, step, tone in [
        (12, 34, 94, -33, 182, 26, "Midnight"),
        (34, 72, 120, -67, 208, 27, "Ink"),
        (72, 128, 132, -95, 208, 31, "Ink"),
        (128, 169, 120, -118, 192, 29, "Ink"),
        (169, 201, 106, -122, 155, 27, "Ink"),
        (201, 230, 96, -122, 102, 24, "Ink"),
        (230, 240, 92, -118, 65, 22, "Ink"),
        (240, 315, 88, -115, 37, 22, "Ink"),
    ]:
        b.slab(width, front, back, bottom, top, step, tone)
    # Stepped shirtfront, with a point between the front legs.
    if fine:
        for z0, z1, w in [
            (91, 110, 16),
            (110, 137, 29),
            (137, 158, 45),
            (158, 180, 59),
            (180, 215, 72),
            (215, 229, 64),
            (229, 245, 54),
        ]:
            b.stain(-w, w, -145, -81, z0, z1, "Cloud")
        b.stain(-19, 19, -144, -100, 166, 239, "Milk")
        for s in [-1, 1]:
            a, bx = sorted([s * 79, s * 106])
            b.stain(a, bx, -100, -79, 184, 210, "Indigo")
        # Small pale stair steps on the rear, above the tail.
        b.stain(-39, 39, 183, 220, 78, 128, "Indigo")
        b.stain(-22, 22, 183, 220, 128, 147, "Indigo")
    return b


def head(fine):
    h = Solid("head")
    for z0, z1, w, front, back, k, m in [
        (298, 312, 103, -183, 13, 26, "Ink"),
        (312, 332, 136, -203, 23, 26, "Ink"),
        (332, 357, 157, -219, 40, 31, "Ink"),
        (357, 395, 174, -229, 48, 33, "Ink"),
        (395, 471, 182, -229, 54, 35, "Ink"),
        (471, 514, 171, -220, 49, 32, "Ink"),
        (514, 542, 152, -208, 33, 28, "Ink"),
        (542, 558, 122, -185, 12, 26, "Ink"),
    ]:
        h.slab(w, front, back, z0, z1, k, m)
    if fine:
        for z0, z1, w in [
            (298, 332, 84),
            (332, 355, 105),
            (355, 383, 95),
            (383, 402, 73),
            (402, 420, 44),
            (420, 445, 26),
            (445, 466, 15),
            (466, 483, 8),
        ]:
            h.stain(-w, w, -245, -151, z0, z1, "Cloud")
        for sign in [-1, 1]:

            def plane(a, b, z0, z1, mat):
                u, v = sorted([a * sign, b * sign])
                h.stain(u, v, -245, -189, z0, z1, mat)

            plane(109, 142, 356, 367, "Cloud")
            plane(95, 121, 367, 376, "Cloud")
            plane(113, 141, 378, 389, "Melon")
            plane(105, 131, 389, 396, "Shell")
            plane(117, 129, 378, 389, "Shell")
            # Satin glints on the front and side planes.
            plane(53, 84, 489, 496, "Silk")
            plane(63, 92, 496, 502, "Indigo")
            x0, x1 = sorted((sign * 122, sign * 188))
            for y0, y1, z0, z1, m in [
                (-124, -72, 358, 375, "Indigo"),
                (-103, -54, 375, 391, "Indigo"),
                (-116, -66, 466, 488, "Indigo"),
                (-91, -39, 488, 498, "Indigo"),
                (-57, -26, 391, 402, "Silk"),
            ]:
                h.stain(x0, x1, y0, y1, z0, z1, m)
        # A dark-on-dark stripe over the crown and a single star on the nape.
        h.stain(-46, 46, 37, 64, 461, 514, "Indigo")
        h.stain(-29, 29, 39, 64, 433, 462, "Indigo")
        h.stain(-10, 10, 39, 64, 420, 433, "Indigo")
        h.stain(-116, -80, 37, 64, 444, 484, "Indigo")
        h.stain(80, 116, 37, 64, 444, 484, "Indigo")
        h.stain(-74, -62, 37, 56, 380, 426, "Cream")
        h.stain(-86, -50, 37, 56, 396, 410, "Cream")
        h.stain(-42, -33, 38, 55, 414, 423, "Silk")
        h.stain(-18, 18, -134, -70, 542, 558, "Indigo")
        h.stain(18, 44, -108, -70, 542, 558, "Indigo")
        h.stain(-14, 14, -228, -160, 513, 550, "Indigo")
        h.stain(-34, 34, -228, -160, 531, 550, "Indigo")
    return h


def ear(sign, side, fine):
    e = Solid("ear_" + side, sign)
    # Black stepped perimeter around a recessed salmon centre.
    for x0, x1, y, z0, z1 in [
        (49, 158, -145, 493, 545),
        (57, 171, -146, 545, 567),
        (73, 171, -143, 567, 589),
        (94, 171, -139, 589, 610),
        (114, 165, -132, 610, 630),
        (131, 158, -126, 630, 646),
    ]:
        e.box(x0, x1, y, -40 - (z0 - 493) // 5, z0, z1, "Ink")
    if fine:
        for x0, x1, z0, z1, m in [
            (72, 151, 521, 554, "Melon"),
            (85, 151, 554, 574, "Melon"),
            (102, 151, 574, 591, "Shell"),
            (120, 151, 591, 607, "Shell"),
            (134, 147, 607, 618, "Shell"),
        ]:
            e.stain(x0, x1, -180, -94, z0, z1, m)
        e.box(94, 134, -166, -137, 543, 559, "Poppy")
        e.box(116, 142, -161, -137, 559, 580, "Poppy")
        # Front-facing rim raised above the inner ear.
        for x0, x1, z0, z1 in [
            (62, 80, 523, 544),
            (62, 89, 544, 561),
            (76, 105, 561, 582),
            (97, 121, 582, 603),
            (114, 134, 603, 623),
            (131, 158, 623, 639),
            (147, 165, 603, 623),
            (151, 171, 560, 603),
            (151, 171, 536, 560),
        ]:
            e.box(x0, x1, -156, -107, z0, z1, "Indigo" if x0 < 120 else "Ink")
        e.box(130, 158, -149, -99, 622, 646, "Ink")
        e.box(148, 164, -147, -91, 602, 622, "Ink")
        e.box(83, 106, -158, -133, 535, 546, "Cloud")
        e.box(93, 110, -161, -132, 528, 540, "Cream")
    return e


def eye(sign, side, fine):
    # Set the eye pivot through the pupil. Front and rear are a few mm apart.
    b = Solid("eye_" + side, sign, (sign * 81, -229, 433))
    for w, lo, hi in [(23, -39, 39), (32, -32, 32), (39, -21, 21)]:
        b.box(-w, w, -9, 4, lo, hi, "Liner")
    if fine:
        for w, lo, hi in [(20, -32, 31), (27, -25, 24), (32, -15, 14)]:
            b.box(-w, w, -12, -5, lo, hi, "Amber")
        for lo, hi, w in [(11, 14, 32), (14, 24, 27), (24, 31, 20)]:
            b.box(-w, w, -12, -6, lo, hi, "Caramel")
        for lo, hi, w in [(-32, -25, 18), (-25, -17, 27), (-17, -12, 32)]:
            b.box(-w, w, -12, -7, lo, hi, "Lemon")
        for lo, hi, w in [(-22, 27, 12), (-16, 23, 19), (-8, 17, 22)]:
            b.box(-w - 3, w - 3, -15, -8, lo, hi, "Jet")
        # Two reflections share a light direction across both eyes.
        offset = -sign * 13
        b.box(offset - 9, offset + 8, -18, -10, 7, 24, "Catchlight")
        b.box(offset + 8, offset + 14, -18, -10, 12, 19, "Catchlight")
        b.box(-offset - 5, -offset + 3, -17, -8, -12, -4, "Glacier")
        b.box(-offset - 3, -offset + 3, -18, -12, -10, -4, "Catchlight")
        b.box(30, 43, -8, 1, 20, 30, "Liner")
    return b


def muzzle():
    b = Solid("muzzle")
    for lo, hi, w in [(331, 344, 45), (344, 353, 67), (353, 382, 78), (382, 394, 57), (394, 399, 38)]:
        b.box(-w, w, -239, -205, lo, hi, "Milk")
    for s in [-1, 1]:

        def front(x, x2, z, z2, mat, y=-244):
            a, c = sorted((s * x, s * x2))
            b.box(a, c, y, -230, z, z2, mat)

        front(8, 53, 350, 380, "Milk")
        front(17, 47, 345, 354, "Cloud")
        front(53, 67, 358, 374, "Milk")
        for x, z in [(44, 375), (59, 365), (43, 361)]:
            front(x, x + 5, z, z + 5, "Sable", -246)
        for x, x2, z, z2 in [(0, 10, 356, 364), (10, 25, 352, 358), (25, 32, 356, 364)]:
            front(x, x2, z, z2, "Sable", -248)
    b.box(-4, 4, -247, -230, 361, 380, "Sable")
    b.box(-14, 14, -246, -228, 343, 354, "Sable")
    b.box(-10, 10, -248, -237, 338, 353, "Tongue")
    return b


def nose():
    b = Solid("nose")
    for w, z0, z1, m in [
        (9, 373, 381, "Cherry"),
        (16, 381, 387, "Nose"),
        (21, 387, 398, "Nose"),
        (16, 398, 402, "Nose glint"),
    ]:
        b.box(-w, w, -256, -232, z0, z1, m)
    b.box(-14, -4, -257, -251, 391, 397, "Nose glint")
    return b


def whiskers(side, s):
    b = Solid("whisker_" + side, s)
    for i, j, z in [
        (84, 142, 365),
        (142, 174, 371),
        (174, 197, 377),
        (197, 213, 383),
        (87, 141, 350),
        (141, 175, 345),
        (175, 203, 340),
    ]:
        b.box(i, j, -236, -231, z, z + 4, "Whisker")
    for x, z, h in [(142, 365, 10), (174, 371, 10), (197, 377, 10), (141, 345, 9), (175, 340, 9)]:
        b.box(x - 2, x + 2, -236, -231, z, z + h, "Whisker")
    b.box(82, 91, -235, -204, 365, 369, "Whisker")
    b.box(85, 92, -235, -204, 350, 354, "Whisker")
    return b


def paw(front, s, side, fine):
    name = "paw_" + ("f" if front else "b") + side
    b = Solid(name, s, (s * (56 if front else 122), -120 if front else 30, 0))
    if front:
        profiles = [
            (0, 11, 38, -54, 38, 10, "Cream"),
            (11, 44, 48, -64, 46, 12, "Milk"),
            (44, 62, 42, -55, 43, 10, "Milk"),
            (62, 79, 35, -32, 52, 12, "Cloud"),
            (79, 119, 33, -21, 60, 10, "Ink"),
            (119, 161, 37, -19, 64, 12, "Ink"),
            (161, 188, 29, -9, 66, 9, "Ink"),
        ]
    else:
        profiles = [
            (0, 11, 38, -62, 37, 12, "Cream"),
            (11, 42, 48, -73, 49, 11, "Milk"),
            (42, 57, 43, -64, 54, 12, "Cloud"),
            (57, 74, 40, -39, 76, 12, "Ink"),
            (74, 125, 44, -22, 113, 19, "Ink"),
            (125, 153, 35, -8, 99, 17, "Ink"),
            (153, 170, 21, 14, 75, 12, "Ink"),
        ]
    for lo, hi, w, f, y, trim, m in profiles:
        b.slab(w, f, y, lo, hi, trim, m)
    if fine:
        f = -64 if front else -73
        for x in (-16, 12):
            b.stain(x, x + 4, f, f + 9, 11, 31, "Toe")
        b.stain(0, 21, f + 4, f + 35, 43, 55, "Cloud")
        if front:
            b.stain(-24, 2, -46, -14, 79, 90, "Cloud")
            b.stain(21, 39, -6, 11, 86, 126, "Indigo")
        else:
            b.stain(27, 59, 14, 49, 82, 124, "Indigo")
            b.stain(28, 51, 9, 47, 123, 137, "Indigo")
        # Salmon-coloured beans are flush with the support plane.
        for x in (-22, 0, 22):
            b.stain(x - 6, x + 6, -44, -32, 0, 4, "Melon")
        b.stain(-16, 16, -13, 11, 0, 4, "Melon")
        b.stain(-8, 8, -21, 17, 0, 4, "Melon")
    return b


def tail(fine):
    b = Solid("tail")
    for x0, x1, y0, y1, z0, z1, m in [
        (41, 129, 152, 189, 41, 102, "Ink"),
        (100, 173, 148, 198, 41, 111, "Ink"),
        (150, 214, 146, 190, 47, 117, "Ink"),
        (193, 242, 110, 178, 61, 133, "Ink"),
        (215, 266, 95, 162, 80, 155, "Ink"),
        (237, 292, 81, 149, 109, 180, "Ink"),
        (256, 310, 72, 139, 144, 207, "Ink"),
        (267, 325, 66, 134, 178, 235, "Ink"),
        (273, 336, 63, 130, 209, 278, "Indigo"),
        (273, 336, 63, 130, 278, 319, "Ink"),
        (261, 325, 59, 127, 311, 348, "Ink"),
        (242, 310, 54, 123, 337, 370, "Cloud"),
        (229, 289, 50, 119, 360, 388, "Milk"),
        (219, 272, 53, 112, 384, 406, "Milk"),
        (227, 259, 61, 104, 406, 417, "Cloud"),
    ]:
        b.box(x0, x1, y0, y1, z0, z1, m)
    if fine:
        b.stain(280, 340, 50, 153, 209, 229, "Ink")
        b.stain(249, 287, 50, 155, 236, 263, "Ink")
        b.stain(240, 318, 45, 143, 317, 341, "Cloud")
        b.stain(240, 281, 50, 138, 306, 328, "Cloud")
        b.stain(289, 316, 110, 133, 246, 273, "Silk")
    return b


def collar():
    b = Solid("collar")
    b.slab(105, -132, 54, 248, 282, 24, "Copper")
    b.slab(94, -121, 43, 246, 284, 22, None)
    b.stain(-110, 110, -134, 56, 254, 276, "Ribbon")
    b.stain(-69, 69, -134, -129, 257, 269, "Scarlet")
    for x in [-64, -40, 40, 64]:
        b.box(x - 4, x + 4, -135, -129, 261, 269, "Sun")
    # Engraved buckle on the back.
    b.box(-24, 24, 52, 60, 245, 284, "Gilt")
    b.box(-17, 17, 58, 61, 252, 277, "Patina")
    b.box(-12, 12, 59, 62, 256, 273, "Ribbon")
    b.box(0, 24, 59, 64, 261, 267, "Sun")
    return b


def loop():
    b = Solid("clasp")
    b.box(-11, 11, -145, -128, 244, 273, "Gilt")
    b.box(-6, 6, -151, -139, 252, 265, "Sun")
    b.box(-5, 5, -146, -136, 229, 249, "Copper")
    return b


def bell():
    b = Solid("bell")
    for lo, hi, r, m in [
        (178, 184, 13, "Patina"),
        (184, 195, 21, "Copper"),
        (195, 203, 26, "Gilt"),
        (203, 210, 30, "Sun"),
        (210, 222, 25, "Gilt"),
        (222, 230, 19, "Copper"),
        (230, 235, 10, "Gilt"),
    ]:
        b.slab(r, -151 - r, -151 + min(25, r), lo, hi, max(4, r // 3), m)
    b.stain(-3, 3, -185, -158, 178, 198, "Keyhole")
    b.stain(-7, 7, -185, -166, 188, 198, "Keyhole")
    b.stain(-14, -5, -186, -169, 213, 220, "Sun")
    return b


def sculpt(fine=True, accessories=True):
    reset()
    parts = [torso(fine), head(fine), tail(fine)]
    for s, side in [(-1, "l"), (1, "r")]:
        parts.extend(
            [paw(True, s, side, fine), paw(False, s, side, fine), ear(s, side, fine), eye(s, side, fine)]
        )
        if fine:
            parts.append(whiskers(side, s))
    parts.extend([muzzle(), nose()])
    if accessories:
        parts.extend([collar(), loop(), bell()])
    for p in parts:
        p.build()
    bpy.context.view_layer.update()
    print("BUDGET", sum(count().values()), count())
