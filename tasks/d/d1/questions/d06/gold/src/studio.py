"""Portrait lens, broad silk key, soft window, warm kicker and a slate cyclorama."""

CAMERAS = {
    # yaw, elevation, target, width, focal length
    "hero": (28, 13, (23, -25, 147), 1450, 78),
    "portrait": (9, 5, (0, -224, 393), 682, 102),
    "study": (-43, 9, (-15, -185, 350), 844, 95),
    "profile": (83, 12, (12, -25, 174), 1440, 90),
    "reverse": (143, 24, (38, -36, 177), 1375, 80),
    "overhead": (22, 52, (35, -32, 155), 1380, 85),
    "detail": (-30, 12, (-26, -274, 195), 638, 95),
    "rest": (-24, 8, (0, -45, 155), 1440, 80),
    "listening": (24, 14, (29, -20, 146), 1460, 80),
}


def aim(o, target):
    o.rotation_euler = (target - o.location).to_track_quat("-Z", "Y").to_euler()


def studio():
    scene = bpy.context.scene
    if "Portrait" in bpy.data.objects:
        return
    s = scene.render
    s.engine = "CYCLES"
    s.resolution_x = s.resolution_y = 1024
    s.resolution_percentage = 100
    s.image_settings.file_format = "PNG"
    s.image_settings.color_mode = "RGB"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.max_bounces = 6
    scene.cycles.seed = 17217
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.018
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    for name in ("04   Cameras", "05   Softboxes", "06   Stage"):
        scene.collection.children.link(bpy.data.collections.new(name))
    world_env = bpy.data.worlds.new("Nightfall")
    world_env.use_nodes = True
    world_env.node_tree.nodes["Background"].inputs[0].default_value = (0.29, 0.375, 0.49, 1)
    world_env.node_tree.nodes["Background"].inputs[1].default_value = 0.38
    scene.world = world_env
    lens = bpy.data.cameras.new("Portrait")
    cam = bpy.data.objects.new("Portrait", lens)
    bpy.data.collections["04   Cameras"].objects.link(cam)
    scene.camera = cam

    def light(name, p, watts, size, tint, focus=(0, -100, 320)):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = watts
        data.shape = "DISK"
        data.size = size
        data.color = tint
        o = bpy.data.objects.new(name, data)
        bpy.data.collections["05   Softboxes"].objects.link(o)
        o.location = world(p)
        aim(o, world(focus))

    light("Linen key", (-930, -1250, 1570), 56, 1.10, (1, 0.84, 0.68))
    light("Blue silk", (1130, -760, 960), 35, 1.32, (0.63, 0.82, 1))
    light("Amber rim", (660, 650, 1210), 64, 0.82, (1, 0.74, 0.46))
    light("Skylight", (-780, 510, 1150), 38, 0.95, (0.64, 0.85, 1))
    light("Eye card", (-180, -1040, 690), 3, 0.30, (1, 0.96, 0.9))
    light("Halo", (-200, 950, 922), 64, 1.4, (0.48, 0.69, 1), (0, 1400, -334))
    # The studio is intentionally outside the cat hierarchy.
    mesh = bpy.data.meshes.new("Shadow ground")
    section = (
        [(2.0, -0.0002)]
        + [(2.0 + 2.9 * sin(t), 2.9 * (1 - cos(t)) - 0.0002) for t in np.linspace(0, pi / 2, 24)[1:]]
        + [(4.9, 9)]
    )
    points = [(r * cos(a), r * sin(a), z) for r, z in section for a in loop(60)]
    faces = [tuple(range(60))]
    for j in range(len(section) - 1):
        for i in range(60):
            a = j * 60 + i
            b = j * 60 + (i + 1) % 60
            faces.append((b, a, a + 60, b + 60))
    mesh.from_pydata(points, [], faces)
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    obj = bpy.data.objects.new("Velour floor", mesh)
    bpy.data.collections["06   Stage"].objects.link(obj)
    m = material("Slate")
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.035, 0.060, 0.092, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.89
    mesh.materials.append(m)
    frame("hero")


def frame(name):
    yaw, pitch, target, width, lens = CAMERAS[name]
    cam = bpy.context.scene.camera
    cam.data.lens = lens
    az, el = yaw * pi / 180, pitch * pi / 180
    cam.location = (
        world(target) + Vector((sin(az) * cos(el), -cos(az) * cos(el), sin(el))) * width * 0.001 * lens / 36
    )
    aim(cam, world(target))


def photo(names, size, samples, out):
    s = bpy.context.scene
    s.render.resolution_x = s.render.resolution_y = size
    s.cycles.samples = samples
    for name in names:
        if "Listening" in bpy.data.actions:
            rig = bpy.data.objects[N + "rig"]
            rig.animation_data_create().action = (
                bpy.data.actions["Listening"] if name == "listening" else None
            )
            if name != "listening":
                for p in rig.pose.bones:
                    p.matrix_basis = Matrix.Identity(4)
            s.frame_set(1)
        frame(name)
        s.render.filepath = str(Path(out) / (name + ".png"))
        bpy.ops.render.render(write_still=True)
