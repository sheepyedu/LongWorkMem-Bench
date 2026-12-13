"""The Rowan Courier. Local coordinates measured from each figure's centreline."""


def paint(w, send):
    L, S, D, C, A, H = (
        "lineart skin_hair dress_apron cloak_hood accessories_basket shading".split()
    )
    ink = "#432238"
    if w == 1:
        send("canvas_init", width=1536, height=1024, bg_color="#fff6e5")
        for layer in [D, C, S, A, H, L]:
            send("canvas_manage_layer", op="create", name=layer)
    for front, x0, d in [(True, 345, 1), (False, 1191, -1)]:
        queue = {k: [] for k in [D, C, S, A, H, L]}

        def pts(p):
            return [[x0 + d * x, y] for x, y in zip(p[::2], p[1::2])]

        def line(p, c=ink, b=3, l=L, curve=False):
            queue[l].append(
                dict(
                    points=pts(p),
                    color=c,
                    widths=[max(1, b * 0.55), b, max(1, b * 0.45)],
                    kind="bezier" if curve else "polyline",
                )
            )

        def fill(l, c, p, outline=True):
            if w in (2, 4):
                send(
                    "canvas_paint_region",
                    layer=l,
                    color=c,
                    op="fill_polygon",
                    points=pts(p),
                )
            if outline and w == 1:
                line(p + p[:2], b=3.4, l=D if l == D else C if l == C else L)
            if outline and w in (2, 4) and l in (D, C):
                line(p + p[:2], b=3.4, l=l)

        def dot(x, y, b, c, l=L):
            line([x, y, x + 3, y], c, b, l)

        def mir(p):
            return [a * s if i % 2 == 0 else a for i, a in enumerate(p)]

        def pair(p):
            return p + [
                -v if i % 2 == 0 else v
                for i, v in enumerate(sum(list(zip(p[::2], p[1::2]))[::-1], ()))
            ]

        wine = "#931739" if w == 4 else "#e22638"
        gold = "#f6bf4f"
        skin = "#ffd1af"
        hair = "#ab632a"
        white = "#fffdf6"
        if w in (1, 2):
            fill(
                D,
                "#30273e",
                pair(
                    [
                        62,
                        350,
                        69,
                        453,
                        84,
                        489,
                        132,
                        580,
                        162,
                        682,
                        136,
                        696,
                        96,
                        693,
                        68,
                        705,
                        31,
                        701,
                        0,
                        708,
                    ]
                ),
            )
            if front:
                fill(
                    D,
                    white,
                    pair(
                        [
                            37,
                            368,
                            45,
                            457,
                            75,
                            512,
                            109,
                            651,
                            84,
                            660,
                            57,
                            657,
                            27,
                            667,
                            0,
                            661,
                        ]
                    ),
                )
                fill(D, "#efd9c2", [-63, 444, 63, 444, 65, 465, -65, 465])
            for s in [-1, 1]:

                def f(l, c, p):
                    fill(l, c, mir(p))

                def q(p, *args):
                    line(mir(p), *args)

                f(D, "#f4e5cf", [39, 704, 97, 695, 86, 829, 48, 829])
                f(
                    A,
                    "#703c31",
                    [
                        37,
                        811,
                        99,
                        804,
                        96,
                        863,
                        117,
                        895,
                        117,
                        918,
                        99,
                        926,
                        39,
                        926,
                        29,
                        914,
                        37,
                        872,
                    ],
                )
                f(
                    A,
                    "#402535",
                    [30, 906, 116, 902, 117, 918, 100, 926, 39, 926, 29, 914],
                )
                f(D, white, [136, 421, 164, 407, 205, 480, 195, 501, 172, 501])
                f(S, skin, [179, 496, 200, 489, 221, 513, 218, 532, 205, 539, 188, 528])
                if w == 1:
                    for i in range(4):
                        y = 832 + i * 15
                        q([51, y, 84, y + 9], "#e1a868", 3)
                        q([84, y, 51, y + 9], "#e1a868", 3)
                    q([39, 821, 97, 816], ink, 2)
                    for j in range(3):
                        a = 53 + 17 * j
                        q(
                            [a, 510, a + 15, 594, a + 32, 652],
                            "#a28a96" if front and not j else "#57425c",
                            2,
                        )
        if w in (1, 2, 4):
            if not front:
                fill(
                    C,
                    wine,
                    pair(
                        [
                            70,
                            307,
                            122,
                            348,
                            187,
                            447,
                            153,
                            472,
                            135,
                            466,
                            147,
                            504,
                            109,
                            515,
                            70,
                            512,
                            32,
                            523,
                            0,
                            520,
                        ]
                    ),
                )
            else:
                for s in [-1, 1]:
                    fill(
                        C,
                        wine,
                        mir(
                            [
                                0,
                                329,
                                92,
                                307,
                                132,
                                349,
                                187,
                                447,
                                146,
                                471,
                                125,
                                464,
                                133,
                                492,
                                98,
                                505,
                                65,
                                416,
                                0,
                                363,
                            ]
                        ),
                    )
            hood = [
                0,
                123,
                46,
                128,
                92,
                151,
                120,
                189,
                133,
                244,
                127,
                296,
                102,
                328,
                58,
                345,
                0,
                351,
            ]
            if front:
                hood += [0, 324, 63, 297, 87, 240, 61, 193, 0, 180]
            fill(C, wine, pair(hood), False)
            if w == 1:
                for s in [-1, 1]:
                    line(mir(hood[:18]), b=5, l=C)
                    line(
                        mir([109, 333, 125, 392, 149, 414, 166, 449]),
                        "#701d38",
                        3,
                        L,
                        True,
                    )
            if w in (2, 4):
                if not front:
                    line([-71, 307, 0, 307, 71, 307], wine, 12, C)
                for s in [-1, 1]:
                    line(mir(hood[:18]), b=5, l=C)
            if w == 2 and front:
                fill(
                    S,
                    hair,
                    pair([0, 174, 62, 183, 95, 220, 94, 290, 75, 324, 0, 311]),
                    False,
                )
        if w in (1, 2) and front:
            fill(
                S,
                skin,
                pair([0, 200, 60, 203, 78, 242, 71, 281, 53, 306, 22, 321, 0, 326]),
            )
            fill(
                S,
                hair,
                [
                    -90,
                    243,
                    -74,
                    195,
                    -40,
                    176,
                    12,
                    168,
                    64,
                    182,
                    90,
                    220,
                    78,
                    277,
                    53,
                    219,
                    43,
                    236,
                    8,
                    203,
                    15,
                    231,
                    -24,
                    215,
                    -64,
                    246,
                    -57,
                    220,
                    -81,
                    270,
                ],
            )
            for s in [-1, 1]:
                for j in range(6):
                    y = 309 + j * 21
                    x = 79 + 3 * j
                    fill(
                        S,
                        hair,
                        mir(
                            [
                                x - 13,
                                y,
                                x + 9,
                                y - 8,
                                x + 20,
                                y + 8,
                                x + 8,
                                y + 27,
                                x - 8,
                                y + 28,
                                x - 18,
                                y + 13,
                            ]
                        ),
                    )
                fill(S, hair, mir([90, 430, 104, 432, 115, 459, 92, 467]))
                if w == 1:
                    line(mir([17, 256, 32, 246, 53, 250, 60, 246]), ink, 6)
                    line(mir([23, 239, 35, 234, 48, 236]), "#763c28", 3)
            if w == 1:
                line([-11, 295, -2, 299, 8, 297, 14, 292], ink, 3, L, True)
        if w in (1, 2):
            fill(
                A,
                "#ac6a35",
                [156, 602, 289, 602, 274, 686, 253, 694, 186, 694, 170, 686],
            )
            if w == 1:
                p = [
                    163,
                    612,
                    169,
                    548,
                    191,
                    520,
                    208,
                    518,
                    245,
                    519,
                    276,
                    548,
                    282,
                    612,
                ]
                line(p, ink, 11, A)
                line(p, "#bb8039", 6, A)
                for j in range(8):
                    a = 170 + j * 15
                    line([a, 615, 182 + j * 12, 689], "#653528", 3)
                for j in range(6):
                    y = 622 + j * 11
                    line([161 + j * 2, y, 214, y + 10, 286 - j * 2, y], "#e9a953", 4)
        if w in (1, 2, 4):
            fill(
                A,
                "#62bdea" if w == 4 else "#e22638",
                [
                    151,
                    615,
                    164,
                    591,
                    198,
                    586,
                    223,
                    592,
                    259,
                    584,
                    282,
                    593,
                    295,
                    616,
                    272,
                    610,
                    241,
                    618,
                    212,
                    610,
                    184,
                    619,
                ],
            )
        if w == 2:
            for s in [-1, 1]:

                def t(p, c, b, l=H):
                    line(mir(p), c, b, l, True)

                t(
                    [23, 486, 51, 543, 45, 575, 72, 644],
                    "#ded4d5" if front else "#503953",
                    13,
                )
                t([103, 544, 126, 610, 116, 622, 135, 675], "#241c34", 14)
                t([51, 715, 51, 759, 50, 764, 55, 804], "#d9bec0", 8)
                t([39, 710, 54, 721, 81, 722, 96, 710], "#ccb6b4", 11)
                t([46, 888, 51, 898, 86, 899, 99, 888], "#ac6042", 6)
                t([87, 328, 134, 367, 113, 418, 146, 442], "#751531", 10, C)
                t([70, 153, 101, 163, 116, 193, 119, 224], "#ff7360", 6, C)
                if front:
                    t([59, 296, 66, 277, 67, 270, 64, 255], "#efa28e", 8, S)
                    t([13, 187, 40, 185, 58, 196, 68, 219], "#eeac49", 9, S)
                    t([28, 190, 52, 198, 61, 206, 64, 218], "#ffe18d", 3, S)
                    for j in range(6):
                        a = 79 + 3 * j
                        y = 310 + j * 21
                        t(
                            [a - 11, y + 1, a - 11, y + 8, a + 8, y + 9, a + 8, y + 18],
                            "#edaa50",
                            8,
                            S,
                        )
                        t(
                            [a + 7, y, a + 10, y + 3, a + 13, y + 5, a + 10, y + 9],
                            "#733424",
                            6,
                            S,
                        )
                    t([84, 433, 95, 438, 101, 438, 110, 430], "#17655e", 10)
                    t([20, 258, 33, 248, 46, 249, 53, 255], white, 15, S)
                    line(mir([37, 255, 37, 265, 37, 270]), ink, 25, S)
                    line(mir([37, 260, 37, 265, 37, 270]), "#206362", 19, S)
                    line(mir([37, 256, 37, 260, 37, 263]), "#291e33", 13, S)
                    dot(s * 33, 255, 8, white)
                    dot(s * 41, 269, 4, "#a2f7d7")
                    t([40, 280, 46, 278, 53, 279, 58, 276], "#fd9585", 7, S)
                else:
                    t([20, 357, 19, 420, 42, 457, 50, 505], "#761634", 13, C)
                    t([44, 322, 77, 303, 100, 304, 111, 272], "#761634", 12, C)
        if w == 3:
            send("canvas_view", bounds=[x0 - 155, 98, x0 + 155, 408])
            for s in (-1, 1):
                for j in range(6):
                    a = 21 + j * 21
                    line(
                        mir([a, 678, a + 4, 672, a + 8, 678, a + 4, 683, a, 678]),
                        "#e6ae68",
                        2,
                    )
                for j in range(3):
                    line(mir([48 + j * 6, 738, 49 + j * 6, 796]), "#ccaf9b", 2)
                line(mir([176, 484, 192, 481, 201, 473]), "#aa7962", 2)
                if front:
                    line(mir([52, 251, 61, 239]), ink, 3)
                    line(mir([57, 253, 65, 247]), ink, 2)
                    for i in range(3):
                        line(mir([44 + 5 * i, 279, 46 + 5 * i, 275]), "#bf605b", 1)
            for i in range(7):
                for j in range(3):
                    u = 173 + i * 16 + j * 2
                    v = 631 + 22 * j
                    line([u, v, u + 9, v + 1], "#ffe29a", 3)
            if front:
                line([-1, 279, 2, 281, -1, 282], "#c47457", 2)
                line([-5, 302, 3, 303], "#e88a80", 2)
        if w == 4:
            for s in (-1, 1):

                def edge(p, c, b, l=C):
                    line(mir(p), c, b, l, True)

                fill(
                    C,
                    wine,
                    mir([43, 135, 97, 75, 110, 88, 116, 157, 104, 168, 80, 147]),
                    False,
                )
                line(mir([43, 135, 97, 75, 110, 88, 116, 157]), ink, 4)
                fill(
                    C,
                    "#ed9570",
                    mir([64, 132, 96, 93, 106, 152, 92, 140, 88, 147, 77, 131]),
                    False,
                )
                edge([96, 94, 98, 114, 96, 123, 102, 141], "#ffe0ae", 5)
                edge([41, 133, 87, 140, 113, 175, 122, 220], "#ce4053", 7)
                edge([88, 332, 124, 360, 123, 414, 147, 448], "#65122f", 14)
                edge([112, 332, 142, 379, 156, 389, 178, 442], "#c63547", 6)
                edge([138, 450, 144, 457, 161, 450, 180, 436], gold, 8)
                if front:
                    edge([97, 492, 110, 491, 119, 488, 132, 481], gold, 8)
                    edge([103, 485, 121, 469, 99, 422, 117, 408], "#68102e", 8)
                else:
                    edge([0, 510, 54, 517, 91, 507, 144, 494], gold, 9)
                    edge([12, 356, 51, 413, 28, 479, 62, 500], "#62142e", 14)
                    edge([18, 361, 65, 393, 54, 442, 85, 493], "#bd2547", 6)
                    edge([25, 330, 79, 315, 95, 305, 116, 272], "#68112b", 14)
                    for j in range(6):
                        a = 12 + j * 21
                        y = 493 - j * j * 0.54
                        line(
                            mir([a - 5, y, a, y - 7, a + 5, y, a, y + 6, a - 5, y]),
                            gold,
                            3,
                            C,
                        )
                edge([0, 345, 32, 342, 63, 340, 83, 326], gold, 4)
            if front:
                for b, c in [(52, ink), (46, gold), (35, "#935525"), (30, "#185757")]:
                    dot(-1, 350, b, c, C)
                line([-1, 362, -1, 340], gold, 3, C)
                for s in (-1, 1):
                    for j in (0, 6):
                        line(mir([0, 342 + j, 9, 351 + j, 0, 349 + j]), gold, 3, C)
                dot(-7, 337, 4, white, C)
            for i in range(6):
                a = 169 + i * 21
                line([a, 595, a + 6, 608], "#bcf2ff", 4, A)
            line([163, 601, 193, 596, 227, 608, 281, 597], "#d9fbff", 3, A)
        for l, st in queue.items():
            for j in range(0, len(st), 10):
                send("canvas_draw_strokes", layer=l, strokes=st[j : j + 10])
        send("canvas_view", region="front" if front else "back")
