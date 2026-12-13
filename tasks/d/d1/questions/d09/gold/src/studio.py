import bpy
from math import tau, cos, sin, atan2
from mathutils import Vector

if __name__ != "__main__":
    from .sculpt import collection, material
    from .paint import shader


def look(o, p):
    o.rotation_euler = (Vector(p) - o.location).to_track_quat("-Z", "Y").to_euler()


def studio():
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("Gallery")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.082, 0.127, 0.23, 1)
    bg.inputs[1].default_value = 0.45
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.cycles.adaptive_threshold = 0.024
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    for name, p, watts, w, h, col in [
        ("Key", (-0.59, -0.75, 0.86), 21, 0.37, 0.64, (1, 0.83, 0.69)),
        ("Soft front", (0.25, -0.97, 0.42), 6, 0.63, 0.52, (0.42, 0.68, 1)),
        ("Top", (0.31, -0.02, 1.17), 23, 0.64, 0.23, (0.77, 0.87, 1)),
        ("Cyan edge", (-0.63, 0.21, 0.54), 23, 0.19, 0.84, (0.073, 0.69, 1)),
        ("Sunset", (0.50, 0.57, 0.68), 36, 0.24, 0.64, (1, 0.32, 0.12)),
        ("Kicker", (0.89, -0.30, 0.42), 10, 0.11, 0.73, (0.52, 0.72, 1)),
    ]:
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.energy = watts
        lamp.shape = "RECTANGLE"
        lamp.size = w
        lamp.size_y = h
        lamp.color = col
        o = bpy.data.objects.new(name, lamp)
        collection("03  |  Strips").objects.link(o)
        o.location = p
        look(o, (0, -0.04, 0.265))
    camera = bpy.data.cameras.new("Nocturne 77")
    c = bpy.data.objects.new("Exhibit camera", camera)
    collection("02  |  Optics").objects.link(c)
    scene.camera = c
    c.data.lens = 66
    c.data.clip_start = 0.005
    c.location = (0.60, -1.57, 0.515)
    look(c, (0.007, 0, 0.26))
    exhibit()
    frame_gate()


def rail(name, vertices, faces, paint, group="04  |  Plinth", smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    collection(group).objects.link(obj)
    obj.data.materials.append(material(paint))
    for p in mesh.polygons:
        p.use_smooth = smooth
    return obj


def exhibit():
    # The light sculpture belongs to the gallery, outside the exported asset tree.
    shader("Mirror", (0.023, 0.034, 0.051), 0.36, 0.52)
    shader("Machined", (0.066, 0.102, 0.14), 0.28, 0.86)
    shader("Deck", (0.012, 0.020, 0.037), 0.37, 0.38)
    shader("Inlay", (0.11, 0.28, 0.33), 0.29, 0.60, (0.02, 0.51, 0.79), 1.28)
    shader("Brass", (0.52, 0.21, 0.07), 0.24, 0.76, (1, 0.315, 0.065), 0.6)
    shader("Gnomon", (0.02, 0.08, 0.13), 0.36, 0.53, (0.12, 0.42, 0.59), 0.27)
    shader("Amber neon", (0.22, 0.072, 0.022), 0.4, 0.2, (1, 0.344, 0.094), 2.2)
    shader("Backdrop", (0.006, 0.013, 0.028), 0.68, 0.12, (0.012, 0.031, 0.067), 0.39)

    def cylinder(name, r, top, h, paint):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=160, radius=r, depth=h, location=(0, 0, top - h / 2)
        )
        o = bpy.context.object
        o.name = name
        for coll in list(o.users_collection):
            coll.objects.unlink(o)
        collection("04  |  Plinth").objects.link(o)
        o.data.materials.append(material(paint))
        mod = o.modifiers.new("Edge chamfer", "BEVEL")
        mod.width = min(0.002, h * 0.19)
        mod.segments = 3
        o.modifiers.new("Normals", "WEIGHTED_NORMAL")

    cylinder("Porcelain podium", 0.340, -0.00004, 0.018, "Mirror")
    cylinder("Light pipe", 0.336, -0.018, 0.003, "Inlay")
    cylinder("Turntable", 0.342, -0.021, 0.039, "Machined")

    def strip(name, r0, r1, z, paint, n=1, f=1):
        points, faces = [], []
        steps = max(1, round(192 * f / n))
        for k in range(n):
            for i in range(steps + 1):
                a = tau * (k + i * f / steps) / n
                if i:
                    j = len(points)
                    faces.append((j - 2, j - 1, j + 1, j))
                points.extend([(r * cos(a), r * sin(a), z) for r in (r0, r1)])
        rail(name, points, faces, paint)

    strip("Tracker", 0.313, 0.315, 0, "Gnomon")
    strip("Index", 0.318, 0.325, 0, "Machined", 144, 0.48)
    strip("Sectors", 0.332, 0.334, 0, "Inlay", 12, 0.68)
    strip("Intervals", 0.316, 0.329, 0.000012, "Brass", 24, 0.06)
    # A seamless dark blue wall catches bounced light from the rim.
    profile = [(0.15, -0.06), (0.48, -0.06), (1.38, -0.06)]
    profile.extend(
        [(1.38 + 0.77 * sin(i * tau / 96), 0.71 - 0.77 * cos(i * tau / 96)) for i in range(1, 25)]
    )
    profile.extend([(2.15, 1.54), (2.15, 3.5)])
    pts = [(r * cos(i * tau / 128), r * sin(i * tau / 128), z) for r, z in profile for i in range(128)]
    faces = []
    for j in range(len(profile) - 1):
        for i in range(128):
            a = j * 128 + i
            b = j * 128 + (i + 1) % 128
            faces.append((a, b, b + 128, a + 128))
    rail("Atrium", pts, faces, "Backdrop", smooth=True)
    gate = "05  |  Observatory"
    o = bpy.data.objects.new("Meridian", None)
    collection(gate).objects.link(o)

    def arc(name, r, thickness, paint, sectors=1, fraction=1, phase=0):
        vs, faces = [], []
        steps = max(1, int(fraction * 256 / sectors))
        for k in range(sectors):
            for i in range(steps + 1):
                a = tau * (k + phase + fraction * i / steps) / sectors
                if i:
                    j = len(vs)
                    faces.append((j - 2, j - 1, j + 1, j))
                vs.extend([(rad * cos(a), 0.512, 0.315 + rad * sin(a)) for rad in [r, r + thickness]])
        part = rail(name, vs, faces, paint, gate)
        part.parent = o
        part.visible_shadow = False

    arc("Hours", 0.369, 0.016, "Brass", 24, 0.019)
    arc("Minutes", 0.378, 0.007, "Gnomon", 144, 0.078)
    arc("Dial", 0.39, 0.0018, "Gnomon")
    arc("Eclipse", 0.357, 0.0032, "Amber neon", 4, 0.75, 0.125)
    arc("Ecliptic", 0.35, 0.001, "Brass")
    arc("Aperture", 0.415, 0.001, "Inlay", 18, 0.35, 0.325)


def frame_gate(enabled=True):
    s = bpy.context.scene
    v = s.camera.location
    bpy.data.objects["Meridian"].rotation_euler.z = atan2(v.x, -v.y)
    collection("05  |  Observatory").hide_render = not enabled
