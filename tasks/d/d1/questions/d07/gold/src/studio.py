import bpy
from math import pi, tau, sin, cos
from mathutils import Vector

if __name__ != "__main__":
    from .sculpt import collection, material
    from .paint import shader


def look(o, pt):
    o.rotation_euler = (Vector(pt) - o.location).to_track_quat("-Z", "Y").to_euler()


def studio():
    s = bpy.context.scene
    s.world = bpy.data.worlds.new("Dusk")
    s.world.use_nodes = True
    bg = s.world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.22, 0.31, 0.4, 1)
    bg.inputs[1].default_value = 0.36
    s.render.engine = "CYCLES"
    s.cycles.samples = 64
    s.cycles.use_denoising = True
    s.cycles.adaptive_threshold = 0.022
    s.render.resolution_x = s.render.resolution_y = 1024
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    for title, loc, energy, size, color in [
        ("Window", (-0.57, -0.87, 0.98), 21, 0.40, (1, 0.84, 0.69)),
        ("Sky", (0.67, -0.52, 0.63), 9, 0.62, (0.67, 0.86, 1)),
        ("Sun", (0.32, 0.6, 0.88), 26, 0.39, (1, 0.79, 0.54)),
        ("Top bounce", (-0.61, 0.4, 0.67), 10, 0.54, (0.74, 0.91, 1)),
    ]:
        lamp = bpy.data.lights.new(title, "AREA")
        lamp.energy = energy
        lamp.size = size
        lamp.color = color
        lamp.shape = "DISK"
        o = bpy.data.objects.new(title, lamp)
        collection("04  |  Softboxes").objects.link(o)
        o.location = loc
        look(o, (0, -0.09, 0.28))
    lens = bpy.data.cameras.new("Portrait 74")
    cam = bpy.data.objects.new(lens.name, lens)
    collection("03  |  Cameras").objects.link(cam)
    s.camera = cam
    lens.lens = 74
    lens.clip_start = 0.005
    cam.location = (0.51, -1.51, 0.612)
    look(cam, (-0.020, -0.03, 0.221))
    # Continuous floor sweeping into a curved backdrop in every direction.
    profile = [(2, -0.006), (2.5, -0.006)]
    profile.extend((2.5 + 0.8 * sin(i * pi / 32), 0.794 - 0.8 * cos(i * pi / 32)) for i in range(1, 17))
    profile.extend([(3.3, 2), (3.3, 6)])
    mesh = bpy.data.meshes.new("Studio infinity")
    points = [(r * sin(t * tau / 80), r * cos(t * tau / 80), z) for r, z in profile for t in range(80)]
    polygons = [list(reversed(range(80)))]
    for j in range(len(profile) - 1):
        for i in range(80):
            a, b = j * 80 + i, j * 80 + (i + 1) % 80
            polygons.append([a, b, b + 80, a + 80])
    mesh.from_pydata(points, [], polygons)
    for p in mesh.polygons:
        p.use_smooth = True
    backdrop = bpy.data.objects.new("Seamless paper", mesh)
    backdrop.name = "Seamless paper"
    collection("05  |  Cyclorama").objects.link(backdrop)
    shader("Slate", (0.032, 0.103, 0.116), 0.82)
    backdrop.data.materials.append(material("Slate"))
