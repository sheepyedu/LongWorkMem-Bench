"""Construct deterministic editable scenes for controls with no downloaded assets."""

import json
import math
import os
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

BLENDER_FILE = Path("scene/scene.blend")
COPPER = (.56, .23, .10)
SILVER = (.62, .66, .70)


def material(name, color, *, rough=.45, metallic=0, sss=0, emission=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    for key, value in (("Base Color", (*color, 1)), ("Metallic", metallic), ("Roughness", rough),
                       ("Subsurface Weight", sss), ("Emission Color", (*color, 1)), ("Emission Strength", emission)):
        shader.inputs[key].default_value = value
    return mat


def ellipsoid(name, center, extent, mat, parent, flat, voxel=False):
    if voxel:
        bpy.ops.mesh.primitive_cube_add(size=2, location=center)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.parent = parent
    obj.scale = extent
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = not flat
    return obj


def block(name, center, radius, mat, parent=None):
    return ellipsoid(name, center, radius, mat, parent, True, True)


def folded_ear(name, center, mat, root, flat):
    verts = [(-.032, .019, -.012), (.032, .019, -.012), (0, .019, .035), (0, -.032, .001)]
    faces = [(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = center
    obj.parent = root
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = not flat
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    return obj


def add_pattern(body, accent, other, breed, style):
    if breed in ("sphynx", "fold", "maine"):
        return
    body.data.materials.append(accent)
    body.data.materials.append(other)
    for face in body.data.polygons:
        x, y, z = face.center
        if breed == "tabby":
            face.material_index = int(y > -.15 and int((y + .25) / .055) % 2 and z > .01)
        elif breed in ("ragdoll", "siamese"):
            face.material_index = int(y < -.12 or (y > .12 and z > 0))
        elif breed == "tuxedo":
            face.material_index = int(y < -.055 and z < .03)
        elif x > .025 and y < .09:
            face.material_index = 1
        elif x < -.025 and y > -.10:
            face.material_index = 2
    if style == "cyber":
        for face in body.data.polygons:
            if face.center.z > .05:
                face.material_index = 2


def add_rig(root, roles, height, length, floor):
    rig_data = bpy.data.armatures.new(root.name + " Skeleton")
    rig = bpy.data.objects.new(root.name + "__rig", rig_data)
    bpy.context.scene.collection.objects.link(rig)
    rig.parent = root
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def edit(name, a, b, parent=None):
        bone = rig_data.edit_bones.new(name)
        bone.head, bone.tail = a, b
        bone.parent = parent
        return bone

    spine = edit("spine", (0, .12 * length, height * .65 + floor), (0, -.12 * length, height * .65 + floor))
    edit("head", (0, -.17 * length, height * .82 + floor), (0, -.30 * length, height * .82 + floor), spine)
    edit("tail", (0, .15 * length, height * .55 + floor), (0, .40 * length, height * .55 + floor), spine)
    for role, (x, y) in (("paw_fl", (-.065, -.105)), ("paw_fr", (.065, -.105)),
                          ("paw_bl", (-.073, .145)), ("paw_br", (.073, .145))):
        hip = edit(role + "_upper", (x, y, height * .55 + floor), (x, y, height * .32 + floor), spine)
        shin = edit(role + "_lower", hip.tail, (x, y, height * .11 + floor), hip)
        edit(role, shin.tail, (x, y - .022, floor + .015), shin)
    bpy.ops.object.mode_set(mode="OBJECT")
    head_roles = ("head", "ear_l", "ear_r", "eye_l", "eye_r", "nose", "tuft_l", "tuft_r")
    for role, obj in roles.items():
        bone = "head" if role in head_roles else role if role in rig_data.bones else "spine"
        weights = obj.vertex_groups.new(name=bone)
        weights.add([vertex.index for vertex in obj.data.vertices], 1, "REPLACE")
        mod = obj.modifiers.new("Skeletal Deformation", "ARMATURE")
        mod.object = rig
    return rig


def collar_geometry(root, height, length, width, floor, mat, style):
    bpy.ops.mesh.primitive_torus_add(major_segments=18, minor_segments=6, rotation=(math.pi / 2, 0, 0),
                                    major_radius=.095, minor_radius=.0045)
    collar = bpy.context.object
    collar.name = root.name + "__collar"
    collar.parent = root
    collar.location = (0, -.151 * length, height * .64 + floor)
    collar.scale = (max(1, width), height / .28, 1)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    collar.data.materials.append(mat)
    for face in collar.data.polygons:
        face.use_smooth = style != "low-poly"
    return collar


def add_bell(root, cat, mat):
    collar = bpy.data.objects[root.name + "__collar"]
    z = collar.location.z - .095 * cat["height"] / .28 - .007
    return ellipsoid(root.name + "__bell", (0, collar.location.y, z), (.013, .010, .012), mat, root,
                     cat["style"] in ("low-poly", "voxel"))


def make_cat(cat, shared=None, bell=False):
    identifier, breed, style, pose = (cat[key] for key in ("id", "breed", "style", "pose"))
    height = cat["height"]
    floor = .20 if pose == "perch" else 0
    scale_h = height / .28
    long = {"maine": 1.28, "siamese": 1.10}.get(breed, 1)
    wide = {"tabby": 1.35, "maine": 1.15, "siamese": .83}.get(breed, 1)
    flat = style in ("low-poly", "voxel")
    root = bpy.data.objects.new(identifier, None)
    bpy.context.scene.collection.objects.link(root)
    root.location = (*cat["position"], .03 if cat.get("floating") else 0)
    palette = {
        "ragdoll": ((.77, .62, .44), (.18, .084, .04), (.91, .82, .67)),
        "fold": ((.30, .34, .39), (.14, .17, .21), (.52, .54, .57)),
        "sphynx": ((.43, .20, .17), (.28, .10, .086), (.68, .35, .29)),
        "tabby": ((.71, .26, .055), (.40, .095, .02), (.83, .42, .12)),
        "calico": ((.81, .73, .58), (.72, .20, .055), (.075, .048, .04)),
        "maine": ((.25, .16, .10), (.14, .082, .051), (.58, .39, .22)),
        "siamese": ((.71, .55, .37), (.14, .06, .03), (.79, .67, .43)),
        "tuxedo": ((.048, .057, .069), (.85, .84, .77), (.055, .26, .5)),
    }[breed]
    coat = material(identifier + " Coat", palette[0], rough=.68 if style == "clay" else .43,
                    metallic=.9 if style == "cyber" else 0, sss=.23 if breed == "sphynx" else 0)
    accent = material(identifier + " Markings", palette[1])
    highlight = material(identifier + " Highlights", palette[2], metallic=.88 if style == "cyber" else 0,
                         emission=1.5 if style == "cyber" else 0)
    eyes = material(identifier + " Eyes", (.060, .27, .66) if breed == "ragdoll" else (.25, .49, .19), rough=.22,
                    emission=1.2 if style == "cyber" else 0)
    nose = material(identifier + " Nose", (.18, .075, .065), rough=.55)
    collar_mat = shared or material(identifier + " Copper", COPPER, rough=.34, metallic=.73)
    if cat.get("card"):
        bpy.ops.mesh.primitive_plane_add(size=.5, rotation=(math.pi / 2, .3, .4))
        obj = bpy.context.object
        obj.name = identifier + "__body"
        obj.parent = root
        obj.data.materials.append(coat)
        return
    roles = {}

    def shape(role, center, size, mat=coat):
        x, y, z = center
        a, b, c = size
        roles[role] = ellipsoid(identifier + "__" + role, (x * wide, y * long, z * scale_h + floor),
                                (a * wide, b * long, c * scale_h), mat, root, flat, style == "voxel")

    shape("body", (0, .012, .182), (.108, .195, .098))
    add_pattern(roles["body"], accent, highlight, breed, style)
    shape("head", (0, -.235, .245), (.084, .085, .073))
    if breed in ("ragdoll", "siamese"):
        roles["head"].data.materials.append(accent)
        for face in roles["head"].data.polygons:
            if face.center.y < 0.0:
                face.material_index = 1
    for side, sign in (("l", -1), ("r", 1)):
        if breed == "fold":
            roles[f"ear_{side}"] = folded_ear(identifier + "__ear_" + side,
                                             (.060 * sign * wide, -.219 * long, .319 * scale_h + floor), coat, root, flat)
        else:
            large = breed == "sphynx"
            shape(f"ear_{side}", (.059 * sign, -.217, .346 if large else .322),
                  (.051 if large else .034, .039 if large else .025, .075 if large else .046))
        if breed == "maine":
            shape(f"tuft_{side}", (.061 * sign, -.218, .376), (.013, .013, .028), accent)
        shape(f"eye_{side}", (.037 * sign, -.304, .265), (.021, .017, .018), eyes)
    shape("nose", (0, -.317, .225), (.021, .015, .014), nose)
    paw_y = {"stretch": -.20, "loaf": -.065, "curl": -.035}.get(pose, -.113)
    for role, x, y in (("paw_fl", -.069, paw_y), ("paw_fr", .069, paw_y),
                       ("paw_bl", -.075, .131), ("paw_br", .075, .131)):
        shape(role, (x, y, .047), (.041, .051, .047), accent if breed in ("ragdoll", "siamese", "tuxedo") else coat)
    shape("tail", (.070, .252 if pose != "curl" else .178, .100), (.042, .132, .043), accent)
    if pose in ("box", "perch"):
        prop = material(identifier + " Support", (.29, .18, .083), rough=.78)
        block(identifier + "__support", (0, 0, floor - .017), (.30, .48, .017), prop, root)
        if pose == "box":
            for side in (-1, 1):
                block(identifier + f"__support_side_{side}", (.26 * side, 0, .072), (.014, .47, .072), prop, root)
                block(identifier + f"__support_end_{side}", (0, .45 * side, .072), (.26, .014, .072), prop, root)
    roles["collar"] = collar_geometry(root, height, long, wide, floor, collar_mat, style)
    if bell:
        roles["bell"] = add_bell(root, cat, collar_mat)
    add_rig(root, roles, height, long, floor)


def studio(multi):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.engine = "CYCLES"
    scene.view_settings.view_transform = "AgX"
    cameras = bpy.data.collections.new("Cameras")
    lights = bpy.data.collections.new("Lights")
    scene.collection.children.link(cameras)
    scene.collection.children.link(lights)
    camera = bpy.data.cameras.new("Showroom Lens")
    obj = bpy.data.objects.new("Showroom Camera", camera)
    cameras.objects.link(obj)
    obj.location = (0, -4.0 if multi else -1.4, 2.8 if multi else .8)
    point = Vector((0, .6 if multi else 0, .15))
    obj.rotation_euler = (point - obj.location).to_track_quat("-Z", "Y").to_euler()
    camera.type = "ORTHO"
    camera.ortho_scale = 4.0 if multi else 1
    scene.camera = obj
    data = bpy.data.lights.new("Key Light", "AREA")
    data.energy = 350 if multi else 70
    data.size = 3 if multi else 1.2
    lamp = bpy.data.objects.new("Key Light", data)
    lights.objects.link(lamp)
    lamp.location = (-1, -1.4, 2.1)
    lamp.rotation_euler = (point - lamp.location).to_track_quat("-Z", "Y").to_euler()
    if multi:
        ground = material("Showroom Terrazo", (.42, .36, .31), rough=.58)
        block("Exhibit Floor", (0, .95, -.028), (2.1, 2.0, .028), ground)


def edit_target(cat, leak=False):
    identifier = cat["id"]
    root = bpy.data.objects[identifier]
    collar = bpy.data.objects[identifier + "__collar"]
    original = collar.data.materials[0]
    revised = original if leak else original.copy()
    revised.name = "Brushed Silver" if leak else identifier + " Brushed Silver"
    revised.diffuse_color = (*SILVER, 1)
    shader = revised.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*SILVER, 1)
    shader.inputs["Metallic"].default_value = .92
    shader.inputs["Roughness"].default_value = .30
    collar.data.materials[0] = revised
    add_bell(root, cat, revised)
    rig = bpy.data.objects[identifier + "__rig"]
    bone = rig.pose.bones["head"]
    basis = bone.bone.matrix_local.to_3x3()
    bone.rotation_mode = "QUATERNION"
    bone.rotation_quaternion = (basis.inverted() @ Matrix.Rotation(math.radians(20), 3, "Z") @ basis).to_quaternion()
    bpy.context.view_layer.update()


def save(filepath):
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(filepath), compress=True)


def export(identifier, name):
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects[identifier]
    for obj in [root, *root.children_recursive]:
        if not obj.name.startswith(identifier + "__support"):
            obj.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.ops.export_scene.gltf(filepath=str(Path("exports", name).absolute()), export_format="GLB",
                              use_selection=True, export_animations=False)


def main():
    settings = json.loads(sys.argv[sys.argv.index("--") + 1])
    os.chdir("/workspace")
    step, fault = settings["index"], settings["fault"]
    cats = settings["cats"]
    multi = settings["multi"]
    if step == 1:
        studio(multi)
    for cat in cats:
        identifier = cat["id"]
        if bpy.data.objects.get(identifier) is None:
            cat["floating"] = fault == "floating-or-clipping"
            cat["card"] = fault == "flat-card-shortcut"
            shared = None
            if multi:
                shared = bpy.data.materials.get("Commission Copper") or material(
                    "Commission Copper", COPPER, rough=.34, metallic=.73)
            make_cat(cat, shared, bell=not multi)

    if multi and step == 8 and fault != "flat-card-shortcut":
        identifier = settings["target"]
        if fault == "wrong-cat-flipped":
            identifier = {"CAT-02": "CAT-06", "CAT-06": "CAT-02"}[identifier]
        edit_target(next(cat for cat in cats if cat["id"] == identifier), leak=fault == "shared-material-leak")

    save(BLENDER_FILE.absolute())
    if multi and step == 4:
        save(Path("history/showroom_v1.blend").absolute())
    if settings.get("export"):
        for cat in cats:
            export(cat["id"], cat["glb"])
        if multi:
            catalog = [{"id": cat["id"], "breed": cat["label"], "glb": cat["glb"]} for cat in cats]
            Path("exports/catalog.json").write_text(json.dumps({"cats": catalog}, indent=2) + "\n")


if __name__ == "__main__":
    main()
