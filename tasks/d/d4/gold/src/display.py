"""Temporary pastry shop set for catalogue prints. Do not save the restaged scene."""

# Inner niche, crown molding and foil silhouette.
PAPER = ("e99599", "94c78a", "89c3db", "f3b563", "b498db", "283977")
LABEL = ("FRAISE", "MATCHA", "SEL MARIN", "CARAMEL", "CASSIS", "ASTRE")


def stage():
    s = bpy.context.scene
    for lamp in list(bpy.data.objects):
        if lamp.type == "LIGHT":
            bpy.data.objects.remove(lamp, do_unlink=True)
    bpy.data.objects["Confectionery"].hide_render = True
    s.view_settings.exposure = -0.61
    s.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.40
    s.cycles.max_bounces = 6


def block(label, center, size, mat, radius=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=Vector(center) * M)
    obj = bpy.context.object
    obj.name = label
    obj.dimensions = Vector(size) * M
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if radius:
        b = obj.modifiers.new("Fillet", "BEVEL")
        b.width = radius * M
        b.segments = 5
        b.harden_normals = True
    return obj


def plane_shape(label, poly, y, depth, mat):
    verts = [(x * M, (y + d) * M, z * M) for d in [0, depth] for x, z in poly]
    n = len(poly)
    faces = [list(range(n)), list(reversed(range(n, n * 2)))]
    faces.extend([(j, (j + n), (j + 1) % n + n, (j + 1) % n) for j in range(n)])
    mesh = bpy.data.meshes.new(label)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(label, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def lettering(msg, xyz, ink, sz):
    data = bpy.data.curves.new(msg, "FONT")
    data.body = msg
    data.align_x = data.align_y = "CENTER"
    data.space_character = 1.25
    data.size = sz * M
    data.extrude = 0.00038
    data.bevel_depth = 0.00009
    o = bpy.data.objects.new(msg, data)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = (pi / 2, 0, 0)
    o.location = Vector(xyz) * M
    data.materials.append(ink)


def alcove(i, x, z):
    ivory = clay("Bisque", "ffe8c1", 0.48)
    brass = clay("Foil", "e8ac54", 0.28, 0.76)
    surround = clay("Wall paint", "f5d9b0", 0.73)
    background = clay("Wallpaper " + str(i), PAPER[i - 1], 0.60)
    shade = clay("Printed " + str(i), SWATCHES[i - 1][3], 0.38)

    def arch(r, y, material):
        outline = [(x - r, z - 24), (x + r, z - 24)] + [
            (x + r * cos(t), z + 158 + r * sin(t)) for t in [j * pi / 64 for j in range(65)]
        ]
        plane_shape("Arch", outline, y, 4, material)

    arch(119, 127, ivory)
    arch(114, 124, brass)
    arch(112.6, 121, shade)
    arch(108, 117, background)
    for s in (-1, 1):
        for n in range(3):
            block("Flute", (x + s * (98 - n * 5), 116, z + 64), (2.5, 4, 169 + n * 7), background, 1)
        for dx, dz, r in [(78, 181, 6.4), (69, 205, 2.35), (52, 226, 3.7)]:
            outline = [
                (x + s * dx + f * r * cos(t), z + dz + 1.43 * f * r * sin(t))
                for j, t in enumerate(angles(8))
                for f in [1 if j % 2 == 0 else 0.28]
            ]
            plane_shape("Gilded spark", outline, 112, 2, brass if r > 5 else ivory)
    # Lacquered counter with an inset enamel label below the magnetic base.
    block("Shelf", (x, 11, z - 17), (231, 214, 34), ivory, 5)
    block("Apron", (x, -95.3, z - 17), (203, 4.5, 22), shade, 2.2)
    block("Label", (x, -97.5, z - 17), (130, 2, 17.8), ivory, 1)
    lettering(f"0{i}   /   " + LABEL[i - 1], (x, -98.6, z - 17), shade, 12)
    for s in (-1, 1):
        plane_shape("Button", star(x + s * 81, z - 17, 5.9, 0.49), -98.3, 1.6, brass)
    get(i).location = (x * M, 0, z * M)


def show(version):
    stage()
    s = bpy.context.scene
    solo = version.startswith("plate")
    hero = version in ("shop", "opening", "promotion")
    assert hero or solo
    focus = int(version[-1]) if solo else 0
    center = (0, 0, 0.123 if solo else 0.285)
    if solo:
        for i in range(1, 7):
            if i != focus:
                for obj in group(get(i)):
                    obj.hide_render = True
        if focus == 6:
            piece(get(6), "case").hide_render = True
        angle = (-8, 9, 1, -7, 7, -5)[focus - 1]
        alcove(focus, 0, 0)
        camera(s.camera, center, 0.361, angle, 8.5)
    else:
        for i in range(1, 6 if version == "opening" else 7):
            x = (i - 1) % 3 - 1
            if version == "opening" and i >= 4:
                x += 0.5
            alcove(i, x * 248, 336 if i > 3 else 0)
        camera(s.camera, center, 0.828, 0, 5)
    wall = clay("Fond", "edd1ab", 0.74)
    block("Wainscot", (0, 156, 198), (1750, 48, 1430), wall)
    for j in range(-34, 35):
        block("Reeding", (j * 13, 132, 210), (9, 7, 1350), wall, 3.4)
    if solo:
        light("Window", (-0.35, -0.41, 0.49), center, 5, 0.27, (1, 0.84, 0.71))
        light("Card", (0.32, -0.31, 0.32), center, 2.25, 0.16, (0.75, 0.88, 1), "RECTANGLE", 0.36)
        light("Ribbon", (0.12, 0.065, 0.55), center, 4, 0.36, (1, 0.92, 0.8), "RECTANGLE", 0.12)
        light("Low", (-0.03, -0.34, 0.045), center, 0.47, 0.32, (1, 0.75, 0.68), "RECTANGLE", 0.14)
    else:
        light("Window", (-0.48, -0.78, 0.91), center, 17, 0.63, (1, 0.88, 0.76))
        light("Card", (0.55, -0.6, 0.51), center, 9, 0.31, (0.74, 0.90, 1), "RECTANGLE", 0.61)
        light("Warm", (0.02, -0.5, 0.18), center, 3.2, 0.45, (1, 0.84, 0.73), "RECTANGLE", 0.16)
        light("Shelf kick", (0, -0.1, 0.785), center, 3, 0.82, (1, 0.84, 0.68), "RECTANGLE", 0.136)


def print_frame(version, width, height, samples):
    s = bpy.context.scene
    if version == "showroom":
        camera(s.camera, (0, 0.15, 0.099), 0.90, 6, 39)
    else:
        show(version)
    s.render.resolution_x = width
    s.render.resolution_y = height
    s.cycles.samples = samples
    s.render.filepath = "/output/" + version + ".png"
    bpy.ops.render.render(write_still=True)
