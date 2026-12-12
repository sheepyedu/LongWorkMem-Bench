"""After hours | exhibition plinth, engraved index, studio lighting and cameras.

All staging is in separate collections outside the exported hierarchy.
"""

CAMERAS = {
    # azimuth, elevation, subject, frame width at subject, lens
    "hero": (-23, 11, (2, -14, 209), 836, 77),
    "portrait": (12, 1, (0, -129, 382), 389, 99),
    "listening": (29, 13, (16, -15, 209), 828, 79),
    "rest": (1, 7, (21, -38, 215), 810, 80),
    "reverse": (141, 18, (12, 0, 205), 839, 82),
    "overhead": (-30, 51, (12, 8, 165), 860, 82),
    "profile": (83, 10, (22, -4, 211), 834, 89),
    "detail": (42, 1, (45, -84, 165), 389, 96),
    "night": (13, 10, (18, -20, 217), 784, 81),
    "study": (-56, 9, (-32, -88, 318), 515, 92),
}


def aim(obj, point):
    obj.rotation_euler = (point - obj.location).to_track_quat("-Z", "Y").to_euler()


def frame(name):
    angle, elevation, target, width, lens = CAMERAS[name]
    cam = bpy.context.scene.camera
    cam.data.lens = lens
    a, b = angle * pi / 180, elevation * pi / 180
    focus = world(target)
    cam.location = focus + Vector((sin(a) * cos(b), -cos(a) * cos(b), sin(b))) * width * 0.001 * lens / 36
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (cam.location - focus).length
    cam.data.dof.aperture_fstop = 24 if name in ("portrait", "detail", "study") else 18
    cam.data.dof.aperture_blades = 8
    aim(cam, focus)


def exhibition():
    stage = bpy.data.collections["06   Night gallery"]
    palette = {}

    def enamel(name, rgb, rough, metal=0, emission=0):
        m = material("Exhibit / " + name)
        p = m.node_tree.nodes["Principled BSDF"].inputs
        p["Base Color"].default_value = (*rgb, 1)
        p["Roughness"].default_value = rough
        p["Metallic"].default_value = metal
        if emission:
            p["Emission Color"].default_value = (*rgb, 1)
            p["Emission Strength"].default_value = emission
        palette[name] = m

    enamel("Granite", (0.028, 0.048, 0.073), 0.28, 0.38)
    enamel("Anodized", (0.023, 0.046, 0.072), 0.32, 0.87)
    enamel("Index", (0.13, 0.26, 0.32), 0.31, 0.75)
    enamel("Bronze", (0.61, 0.254, 0.063), 0.25, 0.83)
    enamel("Void", (0.005, 0.010, 0.019), 0.75)
    enamel("Ribbon", (0.004, 0.64, 0.87), 0.34, 0.2, 2.85)
    enamel("Pilot", (1, 0.262, 0.026), 0.29, 0.1, 3.8)
    enamel("Screen", (0.006, 0.018, 0.037), 0.55, 0, 0.48)
    enamel("Pillar", (0.009, 0.075, 0.115), 0.46, 0.1, 0.23)
    enamel("Warm pillar", (0.08, 0.025, 0.021), 0.46, 0, 0.23)

    def build(name, V, F, M, smooth=False):
        data = bpy.data.meshes.new(name)
        data.from_pydata([world(q) for q in V], [], F)
        for m in palette.values():
            data.materials.append(m)
        for face, mat in zip(data.polygons, M):
            face.material_index = list(palette).index(mat)
            face.use_smooth = smooth
        obj = bpy.data.objects.new(name, data)
        stage.objects.link(obj)
        return obj

    section = [
        (0, -51, "Void"),
        (285, -51, "Anodized"),
        (288, -48, "Bronze"),
        (288, -45, "Void"),
        (297, -44, "Void"),
        (307, -37, "Anodized"),
        (307, -34, "Index"),
        (309, -33, "Anodized"),
        (309, -18, "Index"),
        (311, -17, "Void"),
        (311, -12, "Ribbon"),
        (311, -10, "Anodized"),
        (312, -8, "Anodized"),
        (311, -5, "Bronze"),
        (307, -1, "Anodized"),
        (302, 0, "Granite"),
        (299, 0, "Index"),
        (298.5, 0, "Granite"),
        (288, 0, "Anodized"),
        (286, -1, "Bronze"),
        (285, 0, "Granite"),
        (274, 0, "Index"),
        (273.6, 0, "Granite"),
        (1, 0, "Granite"),
    ]
    V, F, M = [], [], []
    n = 192
    for i in range(n):
        a = tau * i / n
        for r, z, _ in section:
            V.append((r * sin(a), -r * cos(a), z))
    k = len(section)
    for i in range(n):
        j = (i + 1) % n
        for h in range(k - 1):
            F.append((k * i + h, k * j + h, k * j + h + 1, k * i + h + 1))
            m = section[h][2]
            if m == "Ribbon":
                if i % 24 in (0, 1, 2, 5, 6):
                    m = "Void"
                if i % 24 in (3, 4):
                    m = "Pilot"
            M.append(m)
    F.append(tuple(i * k + k - 1 for i in range(n)))
    M.append("Granite")
    build("Rotary plinth", V, F, M)
    V, F, M = [], [], []
    for i in range(240):
        a = i * tau / 240
        d = 0.003 if i % 5 else 0.005
        width = 4 if i % 5 else 8
        j = len(V)
        V.extend(
            [
                (r * sin(t), -r * cos(t), 0.18)
                for t, r in [(a - d, 289), (a + d, 289), (a + d, 289 + width), (a - d, 289 + width)]
            ]
        )
        F.append((j, j + 1, j + 2, j + 3))
        M.append("Index" if i % 20 else "Pilot")
    build("Engraved scale", V, F, M)
    # Continuous dark surround, with distant vertical light boxes.
    V, F, M = [], [], []
    for i in range(n):
        a = tau * i / n
        for r, z in [(0, -51.2), (2150, -51.2), (2620, 50), (2870, 425), (2910, 2400)]:
            V.append((r * sin(a), -r * cos(a), z))
    for i in range(n):
        j = (i + 1) % n
        for h in range(4):
            F.append((5 * i + h, 5 * i + h + 1, 5 * j + h + 1, 5 * j + h))
            M.append("Screen")
    build("Cyclorama", V, F, M, True)
    V, F, M = [], [], []
    for i in range(11):
        angle = tau * (i + 0.135) / 11
        for offset, w in [(0, 0.004), (0.012, 0.0016)]:
            j = len(V)
            V.extend(
                [
                    (2380 * sin(a), -2380 * cos(a), z)
                    for a, z in [
                        (angle + offset - w, -24),
                        (angle + offset - w, 1920),
                        (angle + offset + w, 1920),
                        (angle + offset + w, -24),
                    ]
                ]
            )
            F.append((j, j + 1, j + 2, j + 3))
            M.append("Pillar" if i % 4 else "Warm pillar")
    build("Light boxes", V, F, M)


def studio():
    s = bpy.context.scene
    if "Exhibition camera" in bpy.data.objects:
        return
    for name in ("04   Cameras", "05   Softboxes", "06   Night gallery"):
        s.collection.children.link(bpy.data.collections.new(name))
    lens = bpy.data.cameras.new("Exhibition camera")
    cam = bpy.data.objects.new("Exhibition camera", lens)
    bpy.data.collections["04   Cameras"].objects.link(cam)
    s.camera = cam
    s.render.engine = "CYCLES"
    s.render.resolution_x = s.render.resolution_y = 1024
    s.render.resolution_percentage = 100
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.cycles.samples = 48
    s.cycles.seed = 1909
    s.cycles.max_bounces = 6
    s.cycles.use_denoising = True
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.018
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    env = bpy.data.worlds.new("Last light")
    env.use_nodes = True
    env.node_tree.nodes["Background"].inputs["Color"].default_value = (0.2, 0.32, 0.5, 1)
    env.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.34
    s.world = env

    def light(name, location, target, color, watts, w, h):
        light = bpy.data.lights.new(name, "AREA")
        light.shape = "RECTANGLE"
        light.size = w
        light.size_y = h
        light.energy = watts
        light.color = color
        obj = bpy.data.objects.new(name, light)
        bpy.data.collections["05   Softboxes"].objects.link(obj)
        obj.location = world(location)
        aim(obj, world(target))

    light("Winter window", (-620, -570, 840), (0, 0, 220), (0.65, 0.81, 1), 14, 0.54, 0.86)
    light("Strip key", (490, -620, 540), (0, -90, 302), (0.86, 0.93, 1), 8, 0.26, 0.72)
    light("Amber rim", (470, 390, 540), (0, 0, 283), (1, 0.33, 0.075), 11, 0.25, 0.64)
    light("Turquoise rim", (-590, 270, 470), (0, 0, 290), (0.045, 0.68, 1), 13, 0.16, 0.82)
    light("Crown", (-25, 99, 990), (0, 0, 311), (0.59, 0.75, 1), 9, 0.7, 0.21)
    light("Warm card", (25, -630, 156), (0, -130, 258), (1, 0.63, 0.36), 1.1, 0.51, 0.201)
    s.use_nodes = True
    nodes = s.node_tree.nodes
    nodes.clear()
    view = nodes.new("CompositorNodeRLayers")
    glow = nodes.new("CompositorNodeGlare")
    glow.glare_type = "FOG_GLOW"
    glow.quality = "HIGH"
    glow.threshold = 1.45
    glow.size = 7
    glow.mix = -0.72
    glow.location = (245, 0)
    output = nodes.new("CompositorNodeComposite")
    output.location = (490, 0)
    s.node_tree.links.new(view.outputs["Image"], glow.inputs["Image"])
    s.node_tree.links.new(glow.outputs["Image"], output.inputs["Image"])
    exhibition()
    frame("hero")


def photo(names, size, samples, out):
    s = bpy.context.scene
    s.render.resolution_x = s.render.resolution_y = size
    s.cycles.samples = samples
    power = {o: o.data.energy for o in s.objects if o.type == "LIGHT"}
    background = s.world.node_tree.nodes["Background"].inputs["Strength"]
    for name in names:
        bpy.data.objects["Light boxes"].hide_render = name in (
            "night",
            "portrait",
            "study",
            "detail",
            "overhead",
        )
        for lamp, energy in power.items():
            lamp.data.energy = energy * (0.048 if name == "night" else 1.0)
        background.default_value = 0.016 if name == "night" else 0.34
        if "Alert" in bpy.data.actions:
            rig = bpy.data.objects[N + "rig"]
            rig.animation_data_create().action = bpy.data.actions["Alert"] if name == "listening" else None
            if name != "listening":
                for p in rig.pose.bones:
                    p.matrix_basis = Matrix.Identity(4)
            s.frame_set(1)
        frame(name)
        s.render.filepath = str(Path(out) / (name + ".png"))
        bpy.ops.render.render(write_still=True)
