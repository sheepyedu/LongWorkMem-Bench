"""Cycles catalogue cameras. A separate process opens each frozen source."""

import sys, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cafe import *

job = json.loads(sys.argv[-1])
name = job["photo"]
sc = bpy.context.scene
draft = job.get("draft", False)


def ground(z, hex):
    b = Joinery()
    b.box(0, 1000, z * 1000 - 50, 70000, 70000, 100, 500, "dark")
    o = b.out("Infinity sweep", PHOTO)
    o.data.materials[0] = paint("Sweep", hex, 0.76)


def only(names):
    for o in sc.objects:
        if o.type in ("MESH", "FONT") and not o.name.startswith(names):
            o.hide_render = True


def imported():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global sc
    sc = bpy.context.scene
    # Leave authored origins and the pose of each skeleton untouched.
    for file in sorted(Path("/workspace/exports").glob("*.glb")):
        bpy.ops.import_scene.gltf(filepath=str(file), disable_bone_shape=True)
        assert bpy.data.objects[file.stem]
    from cafe import PHOTO

    sc.world = bpy.data.worlds.new("Blue velvet")
    sc.world.color = (0.19, 0.28, 0.34)
    sc.camera = object_in("Readback", bpy.data.cameras.new("Readback"), PHOTO)
    for idx, (pos, pow, hue) in enumerate(
        [
            ((-2, -2, 3), 280, (1, 0.82, 0.7)),
            ((3, -1, 2), 200, (0.7, 0.88, 1)),
            ((0, 3, 3.2), 315, (1, 0.88, 0.72)),
        ]
    ):
        boxlight(f"Box {idx}", pos, (0, 1, 0.3), pow, 2.6, hue)
    ground(0, "47767a")
    direct(sc.camera, (0, 0.99, 0.305), 15, 34, 3.83)


if name in ("glb-lineup", "glb-back"):
    imported()
    if name == "glb-back":
        direct(sc.camera, (0, 1.12, 0.252), -171, 51, 3.84)
elif name.startswith("cat-"):
    k = int(name[-2:])
    root = bpy.data.objects[f"CAT-{k:02d}"]
    p = root.location.copy()
    size = 1.28 if k == 6 else 1
    only((root.name,))
    colors = ["568989", "627a85", "638b99", "558682", "95665f", "527377", "283756"]
    ground(0, colors[k - 1])
    for l in bpy.data.lights:
        l.energy = 0
    for n, loc, w, tint in [
        ("Key", (-0.68, -0.92, 1.25), 32, (1, 0.85, 0.74)),
        ("Fill", (0.8, -0.64, 0.6), 17, (0.77, 0.92, 1)),
        ("Rim", (-0.5, 0.6, 1.12), 45, (1, 0.81, 0.62)),
    ]:
        boxlight(n, V(loc) * size + p, p + Z * 0.33 * size, w * size**2, 0.78 * size, tint)
    if k == 7:
        boxlight("Laser", (0.73, 2.8, 0.72), p + Z * 0.3, 21, 0.55, (1, 0.13, 0.4))
        sc.world.color = (0.09, 0.12, 0.23)
    x = 0.052 if k in (1, 3, 5, 6, 7) else -0.057
    angle = [14, 4, -12, -14, 19, 11, -15][k - 1]
    direct(
        sc.camera, p + V((x, -0.019, 0.294 if k not in (3, 6) else 0.316)) * size, angle, 13, 0.762 * size
    )
else:
    night = name == "dusk"
    ground(-0.35, "142737" if night else "43716f")
    if night:
        sc.world.color = (0.063, 0.085, 0.18)
        for l in bpy.data.lights:
            if l.type == "POINT":
                l.energy = 43
            else:
                l.energy *= 0.27
                l.color = (0.34, 0.48, 1.0) if l.name in ("Skylight", "Apricot") else (1, 0.56, 0.28)
        boxlight("Rim", (-1, 2.42, 1.5), (0, 0.5, 0.3), 84, 1.8, (1, 0.36, 0.17))
    views = {
        "front": ((0, 1.135, 0.44), 0, 48, 4.18),
        "plan": ((0, 1.1, 0.0), 0, 89.9, 4.0),
        "hero": ((0, 1.11, 0.34), 12, 32, 4.53),
        "opening": ((0, 1.11, 0.34), 12, 32, 4.53),
        "arcade": ((0, 1.12, 0.19), 45, 39, 5.06),
        "reverse": ((0, 1.1, 0.33), -179, 22, 4.02),
        "service": ((-1.062, 2.246, 0.439), -22, 43, 1.60),
        "dusk": ((0, 1.1, 0.36), -14, 28, 4.50),
        "before": ((-0.55, -0.03, 0.248), -2, 13, 2.11),
        "after": ((-0.55, -0.03, 0.248), -2, 13, 2.11),
        "detail": ((0, -0.13, 0.317), 17, 5, 0.549),
        "maine": ((1.102, 1.01, 0.425), 17, 12, 0.925),
    }
    if name in ("before", "after", "detail", "maine"):
        ids = ("CAT-06",) if name == "maine" else ("CAT-02",) if name == "detail" else ("CAT-02", "CAT-01")
        for ob in sc.objects:
            if ob.name.startswith("CAT-") and not ob.name.startswith(ids):
                ob.hide_render = True
        for ob in collection(DAIS).objects:
            if not any(ob.name.startswith("Salon " + i[-2:]) or ob.name.startswith(i[-2:]) for i in ids):
                ob.hide_render = True
        for coll in (SIGN, REAR):
            for ob in collection(coll).objects:
                ob.hide_render = True
    if name == "service":
        for ob in sc.objects:
            if ob.name.startswith("CAT-"):
                ob.hide_render = True
    direct(sc.camera, *views[name])
sc.render.engine = "CYCLES"
sc.cycles.samples = 6 if draft else 72
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
sc.cycles.adaptive_threshold = 0.025
sc.cycles.seed = 492
sc.render.resolution_x = sc.render.resolution_y = 532 if draft else 1024
sc.render.resolution_percentage = 100
sc.view_settings.look = "AgX - Medium High Contrast"
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.render.image_settings.compression = 92
sc.render.filepath = "/output/" + name + ".png"
bpy.ops.render.render(write_still=True)
