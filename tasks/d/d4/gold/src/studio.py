"""Large diffuse sources give the three vinyl finishes different highlights."""


def point_at(o, target):
    o.rotation_euler = (Vector(target) - o.location).to_track_quat("-Z", "Y").to_euler()


def camera(cam, center, width, angle, elevation):
    t, h = radians(angle), radians(elevation)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = width
    cam.data.clip_start = 0.002
    cam.location = Vector(center) + Vector((sin(t) * cos(h), -cos(t) * cos(h), sin(h))) * 2.6
    point_at(cam, center)


def light(name, point, at, power, size, color, shape="DISK", height=0.5):
    lamp = bpy.data.lights.new(name, "AREA")
    lamp.shape = shape
    lamp.color = color
    lamp.energy = power
    lamp.size = size
    if shape == "RECTANGLE":
        lamp.size_y = height
    o = bpy.data.objects.new(name, lamp)
    bpy.data.collections["Lights"].objects.link(o)
    o.location = point
    point_at(o, at)
    return o


def start():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = 1
    for c in ("Cameras", "Lights", "Counter"):
        s.collection.children.link(bpy.data.collections.new(c))
    data = bpy.data.cameras.new("Catalogue")
    s.camera = bpy.data.objects.new("Shop window", data)
    bpy.data.collections["Cameras"].objects.link(s.camera)
    camera(s.camera, (0, 0.15, 0.099), 0.89, 5, 39)
    bpy.ops.mesh.primitive_plane_add(size=15)
    o = bpy.context.object
    o.name = "Confectionery"
    o.data.materials.append(clay("Worktop", "8ba8b7", 0.49))
    for c in list(o.users_collection):
        c.objects.unlink(o)
    bpy.data.collections["Counter"].objects.link(o)
    env = bpy.data.worlds.new("Rice paper")
    env.use_nodes = True
    bg = env.node_tree.nodes["Background"].inputs
    bg["Color"].default_value = (0.65, 0.77, 1, 1)
    bg["Strength"].default_value = 0.34
    s.world = env
    s.render.engine = "CYCLES"
    s.cycles.samples = 36
    s.cycles.seed = 1226
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.022
    s.cycles.max_bounces = 6
    s.cycles.transparent_max_bounces = 12
    s.cycles.use_denoising = True
    s.render.resolution_percentage = 100
    s.render.resolution_x = 1440
    s.render.resolution_y = 1200
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - High Contrast"
    s.view_settings.exposure = -0.55
    lights()


def lights():
    center = (0, 0.14, 0.107)
    light("Daylight", (-0.56, -0.54, 0.92), center, 20, 0.64, (1, 0.86, 0.73))
    light("Softbox", (0.58, -0.42, 0.56), center, 9, 0.3, (0.69, 0.91, 1), "RECTANGLE", 0.62)
    # Keep the reflected source outside the clear lid in the fixed family view.
    light("Strip", (-0.20, 0.81, 0.65), center, 14, 0.56, (1, 0.82, 0.68), "RECTANGLE", 0.26)
    light("Rim", (-0.61, 0.48, 0.48), center, 9, 0.15, (0.65, 0.82, 1), "RECTANGLE", 0.66)
    light("Bounce", (0, -0.61, 0.17), center, 1.65, 0.65, (1, 0.78, 0.76), "RECTANGLE", 0.18)
