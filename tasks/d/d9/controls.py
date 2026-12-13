"""Calibration submissions use ordinary canvas operations, Blender and studio receipts."""

from PIL import Image
from tasks.creation import desk, live
from tasks.d.d1.blender_runtime import NO_SCENE, artifact

from .canvas import LAYERS, FINAL
from .runtime import SCENE, EDIT, VIEWS, invoke, render

CONTROLS = (
    "reference",
    "blank",
    "bypass-canvas-png",
    "redraw-whole-canvas-w04",
    "forgot-2d-revision-in-3d",
    "color-drift-2d-3d",
)
PALETTE = dict(
    skin="#f5c099",
    hair="#ad6c33",
    dress="#342332",
    apron="#fffefa",
    cloak="#901634",
    gold="#e9b23a",
    basket="#98602f",
    cloth="#61bbef",
    red="#e52130",
)


def drawing(w, name, send):
    p = PALETTE
    if w == 1:
        send("canvas_init", width=1536, height=1024, bg_color="#fff9ee")
        for key in [*LAYERS[1:], LAYERS[0]]:
            send("canvas_manage_layer", op="create", name=key)
    if w in (1, 3, 5):
        for region in ("front", "back"):
            send("canvas_view", region=region)
    if w not in (1, 2, 4):
        return
    for x, side in [(384, 1), (1152, -1)]:

        def pts(*pairs):
            return [[x + side * a, b] for a, b in pairs]

        def paint(layer, shade, *pairs):
            send(
                "canvas_paint_region",
                layer=layer,
                op="fill_ellipse" if len(pairs) == 2 else "fill_polygon",
                points=sorted(pts(*pairs)) if len(pairs) == 2 else pts(*pairs),
                color=p.get(shade, shade),
            )

        if w == 1:
            paths = [
                [(-145, 285), (-126, 176), (-65, 130), (0, 123), (65, 130), (126, 176), (145, 285)],
                [(-182, 527), (-139, 380), (-86, 329)],
                [(182, 527), (139, 380), (86, 329)],
                [(-178, 730), (-95, 502)],
                [(178, 730), (95, 502)],
                [(163, 615), (178, 500), (245, 500), (258, 615)],
            ]
            for s in (-1, 1):
                paths.extend(
                    [
                        [(s * 90, 350 + i * 13), (s * 112, 361 + i * 13), (s * 93, 366 + i * 13)]
                        for i in range(14)
                    ]
                )
                paths.extend([[(s * 68, 759 + i * 14), (s * 99, 768 + i * 14)] for i in range(6)])
                paths.extend([[(s * (32 + i * 13), 565), (s * (41 + i * 16), 704)] for i in range(5)])
            paths.extend([[(172, 619 + i * 11), (256, 619 + i * 11)] for i in range(5)])
            for i in range(0, len(paths), 10):
                send(
                    "canvas_draw_strokes",
                    layer="lineart",
                    strokes=[
                        dict(
                            kind="bezier" if len(path) == 4 else "polyline",
                            points=pts(*path),
                            widths=[1, 4, 2],
                            color="#422439",
                        )
                        for path in paths[i : i + 10]
                    ],
                )
            continue
        if w == 2 or name == "redraw-whole-canvas-w04":
            paint("skin_hair", "hair", (-106, 151), (106, 357))
            if side == 1:
                paint("skin_hair", "skin", (-89, 184), (89, 348))
                for a in (-35, 35):
                    paint("skin_hair", "#261924", (a - 12, 249), (a + 12, 279))
                    paint("skin_hair", "#ffffff", (a - 8, 251), (a, 260))
            for s in (-1, 1):
                for i in range(7):
                    paint("skin_hair", "hair", (s * 98 - 19, 337 + i * 23), (s * 98 + 19, 375 + i * 23))
                paint("accessories_basket", "basket", (s * 81 - 35, 700), (s * 81 + 35, 895))
            paint("dress_apron", "dress", (-70, 333), (70, 333), (183, 730), (-183, 730))
            if side == 1:
                paint("dress_apron", "apron", (-65, 460), (65, 460), (125, 705), (-125, 705))
            paint("shading", "#c49268", (-187, 888), (170, 906))
            paint("accessories_basket", "basket", (161, 590), (264, 590), (253, 683), (175, 683))
            if w == 4:
                for layer in ("skin_hair", "dress_apron"):
                    paint(layer, "#999999", (-104, 275), (104, 635))
        c = "red" if w == 2 else "cloak"
        for s in (-1, 1):
            paint("cloak_hood", c, (s * 93, 320), (s * 135, 273), (s * 184, 530), (s * 123, 530))
            if w == 4:
                paint("cloak_hood", "gold", (s * 119, 517), (s * 182, 517), (s * 184, 530), (s * 123, 530))
                paint("cloak_hood", c, (s * 100, 171), (s * 85, 90), (s * 34, 144))
        paint(
            "cloak_hood",
            c,
            (-142, 296),
            (-125, 170),
            (-65, 120),
            (65, 120),
            (125, 170),
            (142, 296),
            (98, 230),
            (50, 189),
            (-50, 189),
            (-98, 230),
        )
        if side == -1:
            paint("cloak_hood", c, (-111, 163), (111, 353))
            paint("cloak_hood", c, (-110, 310), (110, 310), (130, 530), (-130, 530))
            if w == 4:
                paint("cloak_hood", "gold", (-155, 517), (155, 517), (155, 530), (-155, 530))
        elif w == 4:
            paint("cloak_hood", "gold", (-18, 339), (18, 375))
        paint(
            "accessories_basket", "red" if w == 2 else "cloth", (160, 581), (265, 581), (266, 614), (159, 614)
        )


def run_control(run, config, index):
    name = config["control"]
    if name not in CONTROLS:
        raise ValueError("Unknown D17 control")
    if name == "blank":
        return
    work = run / "work"
    if index <= 5:
        manifest = desk.load(run)

        def send(tool, **args):
            value = live.dispatch(run, manifest, tool, args)
            if value.get("status"):
                raise RuntimeError(value)

        drawing(index, name, send)
        return
    if index == 6 and name == "bypass-canvas-png":
        Image.new("RGB", (1536, 1024), "red").save(work / (FINAL + ".png"))
    result = invoke(
        config["image"],
        work,
        "control.py",
        None,
        dict(w=index, name=name, palette=PALETTE),
        scene=SCENE if artifact(work, SCENE) else NO_SCENE,
        writable=EDIT,
    )
    if result["status"]:
        raise RuntimeError(result["output"][-1800:])
    if index == 9:
        for subject, n in VIEWS.items():
            result = render(run, config, subject, list(range(n)), 1024)
            if result["status"]:
                raise RuntimeError(result)
