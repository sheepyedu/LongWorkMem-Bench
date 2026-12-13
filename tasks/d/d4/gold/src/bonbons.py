"""Handheld miniatures. All lettering-free motifs are actual cast geometry."""


def bonbon(root, i):
    _, a, b, c, _, iris = palette(i)
    p = Piece(root, "treat")
    cream = fondant()
    jam = clay("Jam", "d91c37", 0.21, coat=0.25)
    crumb = clay("Biscuit", "f3b457", 0.43)
    leaf = clay("Pistachio", "65a439", 0.39)
    if i == 1:
        p.spin(
            [(40, 15), (43, 17), (47, 17), (51, 17), (55, 17), (60, 17.5), (62, 15)],
            [cream, crumb, a, crumb, cream, cream],
            10,
            offset=(0, -40, 0),
        )
        p.egg((0, -40, 67), (6.4, 6, 7), jam, 7, 4)
        for s in (-1, 1):
            p.egg((s * 9, -42, 63), (4, 4, 4.3), cream, 6, 3)
            p.egg((s * 3.25, -40, 72.5), (4, 2.7, 1.9), leaf, 5, 3)
        for x, y in ((-5, -56), (0, -57.2), (5, -56)):
            p.egg((x, y, 56.6), (2.25, 1.2, 3.7 if x else 4.9), cream, 6, 3)
    if i == 2:
        p.spin(
            [(39, 9), (41, 11), (49, 14), (57, 14), (58, 14.7), (61, 14.7), (61, 12.5), (60, 12.5)],
            [b, a, a, b, b, b, cream],
            12,
            offset=(0, -42, 0),
        )
        p.tube(
            [(13 + 6 * sin(t), -42, 50 + 6 * cos(t)) for t in [j * pi / 8 for j in range(9)]],
            2,
            cream,
            5,
            normal=(0, 1, 0),
        )
        for j, dx in enumerate((-4, 0, 4)):
            p.egg((dx, -42, 60), (2.7, 6 if j == 1 else 4, 1), a, 7, 3)
        p.badge(
            [(0, 45), (-5.2, 50), (-5, 53), (-3.5, 54), (0, 52), (3.5, 54), (5, 53), (5.2, 50)],
            -56.6,
            -54.0,
            cream,
            True,
        )
    if i == 3:
        # Tiny wheel of Swiss cheese with butter-yellow eyes and a brine drop.
        p.spin(
            [(39, 15), (42, 17), (58, 17), (60, 15)],
            [crumb, clay("Butter", "ffdb66"), crumb],
            12,
            offset=(0, -40, 0),
        )
        for x, y, z, r in [
            (-9, -54.1, 53, 2.7),
            (1, -56.8, 47, 3.2),
            (9, -54, 54, 1.85),
            (10, -53.6, 45, 1.25),
            (-6, -55.6, 46, 1.6),
        ]:
            p.egg(
                (x, y, z),
                (r, 0.8, r),
                clay("Cheese eyes", "c97523", 0.44),
                6,
                3,
                Matrix.Rotation(x / 16, 3, "Z"),
            )
        p.spin([(60, 3), (63, 5), (66, 4.4), (73, 1)], a, 8, offset=(0, -42, 0))
    if i == 4:
        p.spin([(40, 11), (41, 17), (43, 18), (44, 17)], [b, cream, c], 12, offset=(0, -42, 0))
        p.spin(
            [(44, 14), (47, 15), (57, 12), (59.5, 12), (61, 11)], [crumb, c, b, b], 12, offset=(0, -42, 0)
        )
        for x, y in [(4, -53.5), (-1, -54), (-6, -52.5)]:
            p.egg((x, y, 57), (2.65, 1.25, 5.25 if x > 0 else 3.8), b, 6, 3)
        p.egg((0, -42, 62.9), (7, 6, 3.5), cream, 8, 3)
        p.egg((0, -42, 68), (4.4, 4.4, 4.4), jam, 7, 4)
        p.tube([(0, -42, 71), (1, -42, 74), (4, -42, 77)], 0.7, leaf, 5)
    if i == 5:
        soda = clay("Fizz", "82dfe9", 0.16, 0.12, coat=0.52)
        p.spin(
            [(38, 10), (40, 10), (60, 14), (64, 14), (65, 13), (66, 12)],
            [b, a, soda, cream, cream],
            10,
            offset=(0, -42, 0),
        )
        p.tube([(6, -42, 65), (8, -42, 78), (14, -42, 81)], 1.6, c, 6)
        p.egg((-4, -43, 68), (5, 5, 5), b, 8, 4)
        p.egg((-4, -45, 72.2), (2.2, 2.3, 1.15), a, 6, 3)
        for x, y, z, r in [
            (-3, -53.9, 53, 2.55),
            (4, -54, 58, 1.85),
            (2, -52, 45, 1.65),
            (-6, -53, 60, 1.25),
        ]:
            p.egg((x, y, z), (r, 0.87, r), cream, 5, 3)
    if i == 6:
        # Gold star macaron with a domed opal centre.
        p.egg((0, -41, 53), (16, 11, 16), b, 10, 4)
        p.badge(star(0, 54, 19, 0.56), -53, -47, gold(), True)
        p.badge(star(0, 54, 14, 0.53), -54, -52, stars(), True)
        p.egg((0, -54, 54), (5, 2.75, 5), c, 8, 4)
        for s in (-1, 1):
            p.egg((s * 9, -51, 57), (1.65, 1.65, 1.65), gold(), 6, 3)
    p.v = [(x, y - 7, z) for x, y, z in p.v]
    p.build()


def hold(root, i):
    """Fit separate curved sleeves to both sides of each individual sweet."""
    skin, a, b, c, _, _ = palette(i)
    bpy.context.view_layer.update()
    treat = piece(root, "treat")
    fruit = BVHTree.FromObject(treat, bpy.context.evaluated_depsgraph_get())
    for side, s in (("l", -1), ("r", 1)):

        def hand(inset):
            rows = []
            for x, y, z, rz, rx, angle, blend in [
                (23, -15, 65, 6, 6, 0.05, 0),
                (27, -23, 58, 12.4, 11, 0.13, 0),
                (29, -34, 53, 12, 10.4, -0.22, 0.16),
                (27, -44, 51, 10, 9.3, -0.53, 0.57),
                (23, -49, 51, 5, 5, -0.84, 1),
            ]:
                dx = x - inset * blend
                rows.append(
                    [
                        (
                            s * (dx + rx * cos(t) * cos(angle)),
                            y + rx * cos(t) * sin(angle),
                            z + rz * sin(t),
                        )
                        for t in angles(8)
                    ]
                )
            p = Piece(root, "arm_" + side)
            p.loft(rows, [skin, skin, fondant() if i != 6 else a, fondant() if i != 6 else a])
            # Round the tip with a shallow dome facing inwards.
            end = p.f.pop()
            paint = p.m.pop()
            p.smooth.pop()
            center = sum((Vector(p.v[k]) for k in end), Vector()) / len(end)
            center += Vector((-s * 1.58, -1.5, 0))
            top = len(p.v)
            p.v.append(center)
            for j, k in enumerate(end):
                p.add([k, end[(j + 1) % len(end)], top], paint)
            return p

        def touch(k):
            handmesh = hand(k)
            tree = BVHTree.FromPolygons([Vector(v) * M for v in handmesh.v], handmesh.f)
            return bool(tree.overlap(fruit))

        lo, hi = -6, 16
        assert not touch(lo) and touch(hi), (i, s)
        for _ in range(16):
            mid = (lo + hi) / 2
            if touch(mid):
                hi = mid
            else:
                lo = mid
        hand(lo - 0.03).build()


def make(i):
    r = blank(i)
    sculpt(r, i)
    features(r, i)
    accessory(r, i)
    bonbon(r, i)
    hold(r, i)
    unwrap(group(r))
    print("Porcelain", r.name, triangles(group(r)), flush=True)
    return r
