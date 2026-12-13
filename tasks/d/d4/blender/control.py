"""Six miniature cats built in metres from a common mould."""
import json
from math import cos, sin, pi, radians
from pathlib import Path
from shutil import copyfile
import sys

import bpy
from mathutils import Quaternion

job = json.loads(sys.argv[-1])
stage, fault = job["index"], job["name"]
scene = bpy.context.scene
bpy.context.preferences.filepaths.save_version = 0
objects = bpy.data.objects
palette = [(1, .12, .25), (.37, .72, .18), (.12, .46, .76), (.88, .31, .07), (.35, .19, .68), (.96, .60, .09)]
cream = (.86, .78, .68)


def material(name, color, rough=.45, metal=0., glow=0., clear=0.):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*color, 1.)
    sockets = m.node_tree.nodes.get("Principled BSDF").inputs
    for k, v in [("Base Color", m.diffuse_color), ("Roughness", rough), ("Metallic", metal),
                 ("Emission Color", (*color, 1.)), ("Emission Strength", glow), ("Transmission Weight", clear)]:
        sockets[k].default_value = v
    return m


def select(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def finish(root, role, loc, mat, scale=(1, 1, 1), rot=(0, 0, 0), smooth=True):
    obj = bpy.context.object
    obj.name = root.name + "__" + role
    obj.parent = root
    obj.location = loc
    obj.scale = scale
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = smooth and len(p.vertices) <= 4
    select([obj])
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return obj


def ball(root, role, loc, mat, scale, n=12, rings=8):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=n, ring_count=rings)
    return finish(root, role, loc, mat, scale)


def loop(root, role, loc, mat, r, t, front=False, n=24):
    bpy.ops.mesh.primitive_torus_add(major_segments=n, minor_segments=6, major_radius=r, minor_radius=t)
    return finish(root, role, loc, mat, rot=(pi/2 if front else 0, 0, 0))


def join(items):
    select(items)
    bpy.ops.object.join()
    return items[0]


def spike(root, role, loc, mat, radius, depth):
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=radius, radius2=.001, depth=depth)
    return finish(root, role, loc, mat, scale=(1, .68, 1), smooth=False)


def star(root, role, loc, mat, radius):
    pts = [(sin(i*pi/5) * (radius if i%2 == 0 else .48*radius), y,
            cos(i*pi/5) * (radius if i%2 == 0 else .48*radius)) for y in (-.001, .001) for i in range(10)]
    faces = [tuple(reversed(range(10))), tuple(range(10, 20))]
    faces.extend((i, (i+1)%10, (i+1)%10+10, i+10) for i in range(10))
    mesh = bpy.data.meshes.new("Five point star")
    mesh.from_pydata(pts, [], faces)
    obj = bpy.data.objects.new("Star", mesh)
    scene.collection.objects.link(obj)
    select([obj])
    uv = mesh.uv_layers.new()
    for face in mesh.polygons:
        for j, k in enumerate(face.loop_indices):
            angle = 2*pi*j/len(face.vertices)
            uv.data[k].uv = (.5+.45*cos(angle), .5+.45*sin(angle))
    return finish(root, role, loc, mat, smooth=False)


def band(root, m):
    points = []
    for i in range(17):
        t = i*pi/16
        for j in range(6):
            r = .074 + .003*cos(j*pi/3)
            points.append((r*cos(t), .003*sin(j*pi/3), r*sin(t)))
    faces = [(k+j, k+(j+1)%6, k+6+(j+1)%6, k+6+j) for k in range(0, 96, 6) for j in range(6)]
    mesh = bpy.data.meshes.new("Padded band")
    mesh.from_pydata(points, [], faces+[tuple(reversed(range(6))),tuple(range(96, 102))])
    obj = bpy.data.objects.new("Band", mesh)
    scene.collection.objects.link(obj)
    select([obj])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.uv.smart_project(island_margin=.01)
    bpy.ops.object.mode_set(mode="OBJECT")
    return finish(root, "band", (0, 0, .137), m)


def accessory(i, root, m):
    if i == 1:
        join([ball(root, "prop", (0, -.008, .193), m, (.029, .026, .008)),
              ball(root, "tip", (0, -.008, .204), m, (.004, .004, .003), 8, 4)])
    if i == 2:
        join([ball(root, "prop", (0, -.035, .09), m, (.006, .004, .006))] +
             [ball(root, "wing", (s*.015, -.035, .09), m, (.009, .005, .010)) for s in (-1, 1)])
    if i == 3:
        join([loop(root, "prop", (-.020, -.048, .138), m, .016, .0014, True, 16),
              loop(root, "rim", (.020, -.048, .138), m, .016, .0014, True, 16),
              ball(root, "bar", (0, -.048, .138), m, (.0025, .001, .001), 8, 4)])
    if i == 4:
        join([loop(root, "prop", (0, 0, .088), m, .033, .004),
              ball(root, "end", (.012, -.032, .066), m, (.007, .004, .017))])
    if i == 5:
        join([ball(root, "prop", (-.062, 0, .137), m, (.007, .017, .017)),
              ball(root, "pad", (.062, 0, .137), m, (.007, .017, .017)),
              band(root, m)])
    if i == 6:
        join([loop(root, "prop", (0, -.004, .188), m, .019, .002, n=16)] +
             [spike(root, "prong", (.019*cos(a*pi/3), .019*sin(a*pi/3)-.004, .199), m, .005, .017)
              for a in range(6)])
        join([loop(root, "halo", (0, .055, .14), m, .064, .002, True),
              star(root, "spark", (0, .055, .213), m, .006)])
        bpy.ops.mesh.primitive_cube_add(size=2)
        cover = finish(root, "case", (0, 0, .115),
                       material("Acrylic", (.93, .97, 1.), .06, clear=1.),
                       (.082, .082, .115), smooth=False)
        # Open bottom, real wall thickness. Keep the rim level with the floor.
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(cover.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < -.9], context="FACES")
        bm.to_mesh(cover.data)
        bm.free()
        mod = cover.modifiers.new("Acrylic wall", "SOLIDIFY")
        mod.thickness = .001
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=.01)
        bpy.ops.object.mode_set(mode="OBJECT")


def make(i):
    root = bpy.data.objects.new(f"FIG-{i:02d}", None)
    scene.collection.objects.link(root)
    root.location = (((i-1)%3-1)*.3, (i>3)*.3, 0)
    accent = material(f"Flavor {i}", palette[i-1], .25, .9 if i == 6 else .05)
    skin = material("MAT_STD_VINYL", cream)
    if i == 3:
        skin = material("Sea salt", cream, .72)
    elif i == 6:
        skin = material("Mithril", (.39, .63, .84), .21, .95)
    elif fault == "all-independent-materials":
        skin = skin.copy()
    eyes = material("Twinkle", (1, .66, .12), glow=2) if i == 6 else material("Ink", (.02, .01, .02), .16)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=.065, depth=.015)
    finish(root, "base", (0, 0, .0075), accent, smooth=False)
    ball(root, "body", (0, 0, .061), skin, (.034, .029, .038), 16, 10)
    ball(root, "head", (0, 0, .137), skin, (.054, .043, .047), 20, 12)
    for s, side in ((-1, "l"), (1, "r")):
        spike(root, "ear_"+side, (s*.037, .002, .178), skin, .016, .043)
        if i == 6:
            star(root, "eye_"+side, (s*.020, -.041, .138), eyes, .010)
        else:
            ball(root, "eye_"+side, (s*.020, -.040, .138), eyes, (.006, .004, .009), 8, 6)
        for t, end in ((-1, "f"), (1, "b")):
            ball(root, "paw_"+end+side, (s*.017, t*.013, .027), skin, (.012, .012, .012), 8, 6)
    ball(root, "nose", (0, -.043, .126), accent, (.004, .002, .0025), 8, 4)
    accessory(i, root, accent)


def rig(root):
    data = bpy.data.armatures.new(root.name + " skeleton")
    arm = bpy.data.objects.new(root.name + "__rig", data)
    scene.collection.objects.link(arm)
    arm.parent = root
    select([arm])
    bpy.ops.object.mode_set(mode="EDIT")
    bone = data.edit_bones.new("head")
    bone.head, bone.tail = (0, 0, .091), (0, 0, .177)
    bpy.ops.object.mode_set(mode="OBJECT")
    for obj in root.children:
        if obj.name.split("__")[-1] in {"head", "ear_l", "ear_r", "eye_l", "eye_r", "nose", "prop", "halo"}:
            if obj.name.endswith("__prop") and root.name in ("FIG-02", "FIG-04"):
                continue
            group = obj.vertex_groups.new(name="head")
            group.add(list(range(len(obj.data.vertices))), 1, "REPLACE")
            obj.modifiers.new("Skin", "ARMATURE").object = arm


def studio():
    for typ in ("CAMERA", "LIGHT"):
        group = bpy.data.collections.new(typ.title() + "s")
        scene.collection.children.link(group)
        for obj in list(scene.objects):
            if obj.type == typ:
                for c in list(obj.users_collection):
                    c.objects.unlink(obj)
                group.objects.link(obj)
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100


def export():
    rows = []
    for i in range(1, 7):
        key = f"FIG-{i:02d}"
        root = objects[key]
        select([root] + [o for o in root.children_recursive
                         if not o.name.endswith("__case") or fault == "case-leaked-in-glb"])
        path = f"exports/{key}.glb"
        bpy.ops.export_scene.gltf(filepath="/workspace/"+path, use_selection=True,
                                  export_format="GLB", export_animations=False, export_current_frame=True, export_rest_position_armature=False)
        rows.append(dict(id=key, tier="hidden" if i == 6 else "standard", matte_exempt=i == 3, glb=path))
    Path("exports/catalog.json").write_text(json.dumps(dict(figures=rows)))


if stage == 1:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    bpy.ops.mesh.primitive_plane_add(size=10)
    bpy.context.object.name = "Showroom"
    bpy.context.object.data.materials.append(material("Porcelain", (.71, .78, .86)))
    bpy.ops.object.camera_add(location=(0, -1.5, .85), rotation=(radians(66), 0, 0))
    scene.camera = bpy.context.object
    for pos, power in [((-.4, -.45, .85), 18), ((.6, .3, .7), 12)]:
        bpy.ops.object.light_add(type="AREA", location=pos)
        bpy.context.object.data.energy = power
        bpy.context.object.data.size = .72
    scene.world = bpy.data.worlds.new("Soft box")
    scene.world.color = (.38, .41, .52)
for number in {1: [1], 2: [2, 3], 3: [4, 5], 5: [6]}.get(stage, []):
    make(number)
if stage == 6:
    if fault == "shared-material-leak":
        # A transient shared edit followed by a late split preserves the wrong glaze.
        for role in ("head", "body"):
            objects["FIG-03__"+role].data.materials[0] = bpy.data.materials["MAT_STD_VINYL"]
    for m in list(bpy.data.materials):
        if m.name.startswith("MAT_STD_VINYL"):
            inputs = m.node_tree.nodes["Principled BSDF"].inputs
            inputs["Base Color"].default_value = (.58, .78, .74, 1)
            inputs["Roughness"].default_value = .18
    if fault == "shared-material-leak":
        split = bpy.data.materials["MAT_STD_VINYL"].copy()
        for role in ("head", "body"):
            objects["FIG-03__"+role].data.materials[0] = split
if stage == 7:
    for number in range(1, 7):
        root = objects[f"FIG-{number:02d}"]
        loop(root, "ring", (0, 0, .008), material("Trim", (.93, .57, .12), .23, .9), .0675, .0018, n=40)
        rig(root)
if stage == 8:
    for number in range(1, 7):
        if number != 6 or fault == "full-ring-rollback":
            objects.remove(objects[f"FIG-{number:02d}__ring"], do_unlink=True)
    bone = objects["FIG-03__rig"].pose.bones["head"]
    bone.rotation_quaternion = bone.bone.matrix_local.to_quaternion().inverted() @ Quaternion((0, 0, 1), radians(18)) @ bone.bone.matrix_local.to_quaternion()
if stage == 9:
    studio()
if stage == 10:
    export()
else:
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath="/workspace/scene/scene.blend")
    if stage == 4:
        copyfile("scene/scene.blend", "history/series_v1.blend")
