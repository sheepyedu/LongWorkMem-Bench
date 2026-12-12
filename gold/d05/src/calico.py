"""Yuzu, curled counterclockwise. Artist-authored contours and face markings."""

from shape import *

C = V((-78, -143, 155))
ROLL = Matrix.Rotation(radians(-8), 3, "Y")
TURN = Matrix.Rotation(radians(5), 3, "Z")
FACE = TURN @ ROLL @ Matrix.Rotation(radians(2), 3, "X")


def face(v):
    return C + FACE @ v


def trunk(fine):
    # Shoulder, spine, raised right haunch, tucked hock, hollow at the chest.
    plan = [
        (-198, -18),
        (-206, 36),
        (-191, 96),
        (-160, 144),
        (-109, 184),
        (-49, 209),
        (18, 215),
        (87, 205),
        (147, 174),
        (191, 129),
        (217, 78),
        (226, 19),
        (223, -46),
        (208, -105),
        (185, -158),
        (151, -192),
        (113, -203),
        (79, -188),
        (69, -151),
        (56, -95),
        (4, -36),
        (-40, -45),
        (-111, -44),
        (-166, -46),
    ]
    # A fitted lower footprint, then the successive ridges of the folded back.
    profiles = [
        (2, 0.62),
        (9, 0.80),
        (34, 0.919),
        (71, 0.982),
        (117, 1),
        (160, 0.988),
        (205, 0.917),
        (240, 0.785),
        (262, 0.59),
        (273, 0.30),
    ]
    if not fine:
        profiles = profiles[::2]
    rings = []
    for z, k in profiles:
        row = []
        for j, (x, y) in enumerate(plan):
            t = max(0, min(1, (z - 34) / 218))
            front = max(0, -y / 203)
            xx = 20 + (x - 20) * k + 20 * t * t
            yy = 40 + (y - 40) * k + 54 * t * t + front * (65 * t * t - 10)
            if j in (18, 19, 20, 21):
                yy += 17 * (1 - t) + 10
            if j in (0, 1, 2, 3, 4, 21, 22, 23):
                yy += 15 * t
            if j in (14, 15, 16, 17):
                yy -= 23 * max(0, 1 - abs(z - 72) / 83)
            zz = z
            if z > 125:
                zz -= 32 * front * min(1, (z - 125) / 70) * k
                zz -= 11 * max(0, -x / 198) * min(1, (z - 125) / 90) * k
                zz += 3 * sin(2 * pi * j / 12) * k
            if z >= 205:
                a = (j - 5.6) * tau / 24
                mix = {205: 0.20, 240: 0.53, 262: 0.82, 273: 1.0}[z]
                xx = xx * (1 - mix) + (38 + 207 * k * sin(a)) * mix
                yy = yy * (1 - mix) + (59 + 165 * k * cos(a)) * mix
                zz = zz * (1 - mix) + z * mix
            # The chest reaches forward inside the tilted collar and joins the head.
            if j in (21, 22, 23):
                arc = {
                    2: (-21, -39, -8),
                    9: (-41, -60, -26),
                    34: (-50, -63, -36),
                    71: (-68, -90, -54),
                    117: (-106, -121, -87),
                    160: (-98, -119, -86),
                    205: (-77, -87, -63),
                    240: (-23, -25, 1),
                }.get(z)
                if arc:
                    yy = arc[j - 21]
                    xx = [-36, -91, -149][j - 21] if z < 230 and z > 9 else xx
            if j in (18, 19) and z < 205:
                xx += 10
            if j == 20:
                xx -= 12
                yy = {71: -59, 117: -74, 160: -72, 205: -52, 240: -12}.get(z, yy + 9)
            if z == 205 and j == 21:
                yy -= 12
            if z == 262:
                yy += 10 * cos((j - 6) * tau / 24) + 4 * sin(0.7854 * j)
                xx += 11 * sin((j - 6) * tau / 24)
            if z == 273:
                u = (j - 6) % 24
                v = min(u, 24 - u)
                radii = [0.35, 0.77, 1.04, 1.10, 1.08, 1.0, 0.90, 0.81, 0.75, 0.72, 0.73, 0.82, 1.08]
                theta = (j - 6) * tau / 24 + 0.30
                xx = 39 + 54 * radii[v] * sin(theta)
                yy = 59 + 51 * radii[v] * cos(theta)
                zz = 278 - 6 * radii[v] * radii[v]
            row.append((xx, yy, zz))
        rings.append(row if fine else row[::2])
    o = Shell("body")
    # Patches cross the ridge of the back. No bilateral reflection.
    pattern = [
        "CCCCCCCCCCCCCCCCCCCCCCCC",
        "CCGGGGGCCCCCCCCCCCCCCCCC",
        "GGGGGGGCDDDDCCCGGGCCCCCC",
        "GGGGGGGDDDDDDCGGGGGCCCCC",
        "GGGGGCCDDDDDDCGGGGGGCCCC",
        "GGGGTCCDDDDDCCGGGGGCCCCC",
        "GGGCCCCDDDDDCCGGTGGCCCDD",
        "DCCCCCCDDDDCCCGGGGCCDDDD",
        "DDDDCCCDDDCCCGGGGCCCDDDD",
        "DDDDDDDDDCCCGGGGGGCDDDDD",
    ]
    inks = {"C": "Ivory", "G": "Persimmon", "D": "Ink", "T": "Burnt", "S": "Slate"}

    def patch(i, j):
        return inks[pattern[i][j]] if i < 8 else "Ink"

    bands = o.loft(rings, patch, first="Ivory", last="Ink")
    if fine:
        o.f.pop()
        o.ink.pop()
        middle = o.layer([(39, 59, 277)])[0]
        for j, p in enumerate(bands[-1]):
            o.face([p, bands[-1][(j + 1) % len(bands[-1])], middle], "Ivory")
    return o


def paws(fine):
    # Folded legs tucked into the hollow of the chest and along the haunch.
    result = []
    for name, x, y, a, w, l, h in [
        ("fl", -119, -155, -5, 37.5, 64, 59),
        ("fr", -36, -153, 8, 37, 64, 57),
        ("bl", 49, -132, -13, 43, 79, 51),
        ("br", 138, -105, 8, 34, 70, 61),
    ]:
        rot = Matrix.Rotation(radians(a), 3, "Z")
        base = V((x, y, 0))
        hand = Shell("paw_" + name, lambda v: base + rot @ v)
        ring = []
        section = [(0, 0.62, 0), (0.115, 0.89, 0), (0.43, 1.0, 0), (0.77, 0.91, 8), (0.975, 0.60, 20)]
        for z, s, dy in (section if fine else section[::2]):
            rr = []
            for t in angles(10 if fine and name[0] == "f" else 8):
                co = cos(t)
                rr.append((w * s * sin(t) * (1 + 0.14 * co), -l * s * co + dy, z * h * (1 - 0.19 * co)))
            ring.append(rr)
        if name[0] == "f":
            ring = [
                [
                    (
                        xx,
                        yy * 1.76 if yy > 0 else yy,
                        zz * (1 - min(0.53, 0.022 * max(0, yy - 8)) + (0.18 if yy < 21 and zz > 38 else 0)),
                    )
                    for xx, yy, zz in row
                ]
                for row in ring
            ]
        hand.loft(ring, lambda i, j: "Persimmon" if name == "br" and i >= 2 and 2 <= j <= 6 else "Ivory")
        if fine and name[0] == "f":
            for s in (-1, 1):
                hand.taper(
                    [(s * 12, -60, 11), (s * 12, -61.35, 20), (s * 13, -59, 28)],
                    [0.75, 1.35, 0.28],
                    3,
                    "Toe",
                )
        result.append(hand)
    return result


def tail(fine):
    # Sweep from the sacrum along the outer thigh, curling across the forepaws.
    route = [
        (83, 110, 129, 21),
        (132, 158, 117, 37),
        (177, 157, 100, 43),
        (219, 119, 86, 44),
        (241, 74, 71, 47),
        (252, 18, 59, 48),
        (251, -42, 54, 50),
        (239, -101, 52, 51),
        (222, -154, 52, 52),
        (194, -199, 54, 52),
        (156, -232, 55, 52),
        (111, -251, 54, 50),
        (64, -256, 49, 46),
        (22, -255, 44, 41),
        (-12, -248, 40, 34),
        (-38, -239, 39, 25),
        (-54, -230, 39, 15),
        (-60, -228, 41, 5),
    ]
    colors = [
        "Ink",
        "Ink",
        "Persimmon",
        "Persimmon",
        "Burnt",
        "Persimmon",
        "Ivory",
        "Ivory",
        "Ink",
        "Ink",
        "Slate",
        "Ink",
        "Persimmon",
        "Persimmon",
        "Ivory",
        "Ivory",
        "Ivory",
    ]
    o = Shell("tail")
    data = route if fine else route[::2]
    line = [V(p[:3]) for p in data]
    frames = []
    for i, (x, y, z, r) in enumerate(data):
        d = (line[min(i + 1, len(data) - 1)] - line[max(i - 1, 0)]).normalized()
        u, v = axis(d, Z)
        ring = []
        for a in angles(9 if fine else 7):
            pt = line[i] + r * (cos(a) * u + sin(a) * v)
            pt.z = max(pt.z, 1.3)
            if i in (6, 8, 12, 14):
                pt += d * (6 * sin(a) + 4 * cos(a))
            ring.append(pt)
        frames.append(ring)
    o.loft(frames, lambda i, j: colors[i], last="Ivory")
    return o, route


def cranium(fine):
    # Horizontal cross sections, wide lower cheeks and a lower median muzzle.
    head = Shell("head", face)
    rings = []
    rows = [
        (-94, 43, 41, -6),
        (-84, 75, 69, -8),
        (-67, 105, 90, -5),
        (-46, 125, 102, -4),
        (-24, 133, 107, -2),
        (1, 132, 108, 0),
        (25, 126, 105, 2),
        (51, 114, 96, 5),
        (73, 98, 83, 7),
        (91, 74, 64, 9),
        (103, 38, 30, 9),
    ]
    n = 24 if fine else 12
    for z, w, l, y in (rows if fine else rows[::2]):
        rr = []
        for j, t in enumerate(angles(n)):
            side = min(j, n - j) * 24 / n
            round_muzzle = max(0, 1 - abs(z + 40) / 46)
            px = sin(t) * w
            py = y - cos(t) * l
            if side <= 2:
                py -= round_muzzle * ([15, 22, 10][int(side)])
                if side == 1:
                    px *= 0.85
            if side == 3:
                py -= 6 * round_muzzle
            if fine and j in (1, 23) and z >= 1:
                px *= {1: 1.12, 25: 0.80, 51: 0.48, 73: 0.64, 91: 0.62, 103: 0.57}[z]
            if fine and j in (2, 3, 22, 21) and z in (-24, -46):
                zshift = -6 if j in (3, 21) else 6
            else:
                zshift = 0
            rr.append((px, py, z + zshift))
        rings.append(rr)

    # A cream flame between the dark mask and a ginger temple.
    def marking(i, j):
        col = j if j < 12 else j - 24
        if i < 3:
            return "Ivory"
        if i == 3:
            if 3 <= col <= 7:
                return "Persimmon"
            if -8 <= col <= -4:
                return "Ink"
            return "Ivory"
        if i == 4:
            if 2 <= col <= 9:
                return "Persimmon"
            if -10 <= col <= -3:
                return "Ink"
            return "Ivory"
        if col >= 0:
            if col < (1 if i in (5, 6) else 0):
                return "Ivory"
            if col >= 10 and i <= 7:
                return "Ivory"
            if (i in (8, 9) and col == 3) or (i in (7, 8) and col == 5):
                return "Burnt"
            return "Persimmon"
        if col == -1 and i in (5, 6, 7, 8, 9):
            return "Ivory"
        if -12 <= col < -9 and i <= 7:
            return "Ivory"
        return "Ink"

    bands = head.loft(rings, marking, first="Ivory", last="Persimmon")
    if fine:
        head.f.pop()
        head.ink.pop()
        middle = head.layer([(-3, 6, 107)])[0]
        for j, p in enumerate(bands[-1]):
            head.face(
                [p, bands[-1][(j + 1) % len(bands[-1])], middle],
                "Persimmon" if j <= 12 or j == 23 else "Ink",
            )
    return head


def ears(fine):
    ears = []
    for s, side in ((-1, "l"), (1, "r")):
        # An outer shell rolls over a soft rim into a recessed concha.
        rim = [
            (39, 77),
            (66, 104),
            (107, 143),
            (116, 145),
            (124, 140),
            (130, 104),
            (131, 69),
            (124, 36),
            (107, 20),
            (70, 39),
        ]
        if not fine:
            rim = rim[::2]
        ear = Shell("ear_" + side, face)
        base = "Ink" if s < 0 else "Persimmon"
        shadow = "Slate" if s < 0 else "Burnt"
        profiles = []
        for k, depth in [(0.54, 37), (1, 6), (0.955, -22), (0.705, -28), (0.56, -10), (0.25, -12)]:
            ring = []
            for x, z in rim:
                xx = 92 + (x - 92) * k
                zz = 81 + (z - 81) * k
                yy = depth + 0.51 * (xx - 99) + 0.24 * (zz - 107) - 25
                ring.append(
                    (s * (xx + (zz - 86) * (0.065 if s > 0 else -0.011)), yy, zz + (3 if s < 0 else -2))
                )
            profiles.append(ring)
        ear.loft(
            profiles,
            lambda i, j: [
                base,
                base,
                base if j in (2, 3, 4) else ("Honey" if s > 0 else "Slate"),
                "Peach",
                "Ear",
            ][i],
            first=base,
            last="Rose",
        )
        ears.append(ear)
    return ears


def expression(head, fine):
    tree = head.tree()

    def on(x, z, amount):
        origin = face(V((x, -240, z)))
        hit = tree.ray_cast(origin, FACE @ Y)[0]
        if hit is None:
            raise ValueError((x, z))
        return hit - amount * (FACE @ Y)

    result = []
    details = Shell("muzzle")
    for s, side in ((-1, "l"), (1, "r")):
        eye = Shell("eye_" + side)
        # Closed eyelid, stroked through the surface along the cheek.
        trace = [(26, 4), (34, -0.6), (45, -3.7), (57, -4), (69, -2.2), (78, 1.6), (86, 7)]
        if fine:
            # Fitted swept lid, with an apricot lower line on the black mask.
            path = []
            for (x, z), w in zip(trace, [0.44, 2.2, 3.3, 3.6, 3.35, 2, 0.28]):
                path.append(
                    [
                        on(s * x, z + q * w, d)
                        for q, d in [(1, -2), (1, 2.3), (-1, 2.3), (-1.72, 1.95), (-1.72, -2)]
                    ]
                )
            eye.loft(path, lambda i, j: "Lid" if j in (2, 3) else "Lash", first="Lash", last="Lash")
            eye.taper(
                [on(x * s, z, 1.25) for x, z in [(41, 31), (48, 34), (56, 34)]],
                [0.45, 2.65, 0.42],
                4,
                "Milk" if s < 0 else "Honey",
                Y,
            )
            for x, z, r in [(41, -30, 1.8), (52, -33, 1.55), (45, -40, 1.36)]:
                c = on(x * s, z, 0.69)
                details.taper(
                    [c - FACE @ Y * 0.51, c + FACE @ Y * 1.58], [r, 1.2 * r], 4, "Whisker", Z, 1, pi / 4
                )
            for j, (x, z, dx, dz) in enumerate([(67, -23, 74, 12), (65, -32, 87, -4), (63, -42, 65, -18)]):
                if s < 0:
                    dx, dz = [(72, 16), (73, 1), (52, -12)][j]
                a = on(x * s, z, 0.54)
                details.taper(
                    [a, a + FACE @ V((s * dx * 0.54, -5, dz * 0.67 + 2)), a + FACE @ V((s * dx, 4, dz))],
                    [1.26, 1.02, 0.15],
                    3,
                    "Whisker",
                    Y,
                )
        else:
            eye.taper([on(x * s, z, 1.0) for x, z in trace[::3]], [0.38, 3, 0.36], 4, "Lash", Y)
        result.append(eye)
    nose = Shell("nose")
    outline = [(-13, -23), (-10, -19), (0, -18), (10, -19), (13, -23), (5, -31), (0, -34), (-5, -31)]
    c = FACE.inverted() @ (on(0, -25, 0) - C)
    fronts = []
    for k, d in [(1, 0), (0.72, -6)]:
        fronts.append([face(V((x * k, c.y + d, -25 + (z + 25) * k))) for x, z in outline])
    nose.loft(
        fronts, lambda i, j: "Nose light" if j in (0, 1, 2) else "Nose edge", first="Nose", last="Nose"
    )
    if fine:
        stem = Shell("philtrum")
        stem.taper([on(0, -32, 0.8), on(0, -42, 1.1)], [1.45, 1.3], 4, "Mouth", Y)
        result.append(stem)
        line = [(6, -46), (12, -47), (20, -45), (24, -41)]
        coords = [(-x, z) for x, z in reversed(line)] + [(0, -42)] + line
        details.taper(
            [on(x, z, 1.24) for x, z in coords],
            [0.24, 1.36, 1.55, 1.55, 1.42, 1.55, 1.55, 1.36, 0.24],
            4,
            "Mouth",
            Y,
            1,
            pi / 4,
        )
        result.append(details)
    return result + [nose]


def adorn(head):
    collar = Shell("collar")
    # Copper rails around a fired, teal enamel band, measured around the neck.
    center = V((-82, -82, 152))
    U = V((0, 0.24, 0.971)).normalized()
    D = V((0, -U.z, U.y))
    tree = head.tree()
    n = 20
    points = []
    for t in angles(n):
        d = sin(t) * X - cos(t) * U
        radius = 0
        for a in (-14, -7, 0, 7, 14):
            c = center + D * a
            hit = tree.ray_cast(c + d * 240, -d)[0]
            if hit is not None:
                radius = max(radius, (hit - c).dot(d))
        points.append((d, max(radius + 3.7, 86.0)))
    # Cross section of the strap.
    bands = [(-14, 1), (-10, 5), (-8, 4), (8, 4), (10, 5), (14, 1)]
    frames = [[center + d * (r + b) + D * a for d, r in points] for a, b in bands]
    collar.loft(
        frames,
        lambda i, j: ["Copper", "Polished", "Enamel", "Polished", "Copper", "Verdigris"][i],
        loop=True,
    )
    low = min(p.z for p in collar.v)
    hook = frames[3][-3]
    charm = Shell("bell")
    x, y, z = hook.x - 6, hook.y - 31, low - 15
    profiles = [
        (-23, 6),
        (-18, 15),
        (-10, 20),
        (-4, 21),
        (-3, 23.5),
        (1, 23.5),
        (3, 22),
        (12, 19),
        (19, 12),
        (21, 5),
        (24, 4),
    ]
    ring = [
        [(x + r * sin(t - 0.31), y - r * cos(t - 0.31), z + h) for t in angles(10)] for h, r in profiles
    ]
    charm.loft(
        ring,
        lambda i, j: (
            "Slot" if (i in (0, 1) and j in (0, 5)) else ("Polished" if i in (3, 4, 5, 9) else "Brass")
        ),
        first="Slot",
        last="Brass",
    )
    clasp = Shell("clasp")
    # Flat-oval jump link through the raised cap on the bell.
    bottom = V((x, y, z + 23))
    v = (hook - bottom) * 0.5
    middle = (hook + bottom) * 0.5
    u = V((0.89, -0.37, 0.23))
    u = (u - v * u.dot(v) / v.length_squared).normalized()
    w = u.cross(v).normalized()
    circles = []
    for t in angles(12):
        p = middle + cos(t) * v + sin(t) * u * 7
        tangent = (-sin(t) * v + cos(t) * u * 7).normalized()
        circles.append([p + 2.25 * (w * sin(a) + tangent.cross(w) * cos(a)) for a in angles(4)])
    clasp.loft(circles, "Polished", loop=True)
    print("FITTING", list(hook), low, (x, y, z))
    return [collar, charm, clasp]


def sculpt(fine=True, accessories=True):
    root = reset()
    head = cranium(fine)
    train, _ = tail(fine)
    all_parts = [trunk(fine), head, *ears(fine), *paws(fine), train, *expression(head, fine)]
    if accessories:
        all_parts.extend(adorn(head))
    for part in all_parts:
        part.commit()
    bpy.context.view_layer.update()
    print("BUDGET", count(), sum(count().values()))
    return root
