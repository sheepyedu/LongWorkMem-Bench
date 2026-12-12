import bpy
from math import radians
from mathutils import Vector

if __name__ != "__main__":
    from .sculpt import ANIMAL, ROOT, OUT, SIDE, collection

# Keep the prop in the Blender hierarchy but never in the skin or in the glTF.
BAND = {"bell", "collar", "jump_ring", "keep"}


def pieces():
    return [
        o
        for o in bpy.data.objects[ROOT].children_recursive
        if o.type == "MESH" and not o.name.startswith(ROOT + "__support")
    ]


def rigging():
    rig = bpy.data.objects.new("Sora • skeleton", bpy.data.armatures.new("Sora"))
    collection(ANIMAL).objects.link(rig)
    rig.parent = bpy.data.objects[ROOT]
    rig.data.display_type = "STICK"
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, start, end, parent=None):
        b = rig.data.edit_bones.new(name)
        b.head = Vector(start) * 0.001
        b.tail = Vector(end) * 0.001
        if parent:
            b.parent = rig.data.edit_bones[parent]

    bone("pelvis", (0, 146, 78), (0, 62, 103))
    bone("spine", (0, 62, 103), (0, -49, 152), "pelvis")
    bone("sternum", (0, -49, 152), (0, -110, 239), "spine")
    bone("neck", (0, -110, 239), (0, -140, 313), "sternum")
    bone("head", (0, -140, 313), (0, -249, 313), "neck")
    bone("chime", (0, -185, 272), (0, -198, 227), "neck")
    for s, side in SIDE:
        bone("pinna." + side, (s * 66, -151, 419), (s * 130, -140, 511), "head")
        bone("upper." + side, (s * 48, -81, 206), (s * 47, -125, 114), "sternum")
        bone("forearm." + side, (s * 47, -125, 114), (s * 45, -144, 31), "upper." + side)
        bone("front." + side, (s * 45, -144, 31), (s * 45, -201, 14), "forearm." + side)
        bone("hip." + side, (s * 65, 124, 122), (s * 76, 43, 78), "pelvis")
        bone("hock." + side, (s * 76, 43, 78), (s * 76, 56, 26), "hip." + side)
        bone("back." + side, (s * 76, 56, 26), (s * 76, -23, 15), "hock." + side)
    tail = [
        (0, 181, 86),
        (44, 228, 139),
        (111, 125, 224),
        (210, 43, 250),
        (251, -22, 159),
        (241, -120, 79),
        (247, -203, 141),
    ]
    names = ["tail"] + ["tail.%02d" % i for i in range(1, len(tail) - 1)]
    for i, name in enumerate(names):
        bone(name, tail[i], tail[i + 1], names[i - 1] if i else "pelvis")
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)

    def blend(t, stops):
        t = min(max(t, stops[0][0]), stops[-1][0])
        for (start, first), (end, second) in zip(stops, stops[1:]):
            if t <= end:
                u = (t - start) / (end - start)
                u = u * u * (3 - 2 * u)
                return {first: 1 - u, second: u}

    def influence(role, v):
        x, y, z = v.co * 1000
        side = role[-1]
        if role in BAND:
            return {"chime" if role in ("bell", "jump_ring") else "neck": 1}
        if role.startswith("ear_"):
            return blend(z, [(414, "head"), (458, "pinna." + side)])
        if role == "tail":
            k = v.index // 13 if v.index < 27 * 13 else (0 if v.index == 27 * 13 else 26)
            return blend(k, list(zip([1, 6, 10, 14, 18, 24], names)))
        if role == "body":
            if z > 248:
                return blend(z, [(248, "sternum"), (292, "neck"), (368, "head")])
            return blend(z - y, [(0, "pelvis"), (120, "spine"), (256, "sternum")])
        if role.startswith("paw_"):
            return {("front." if role[4] == "f" else "back.") + side: 1}
        if role.startswith("foreleg_"):
            return blend(
                z,
                [
                    (26, "front." + side),
                    (66, "forearm." + side),
                    (170, "upper." + side),
                    (224, "sternum"),
                ],
            )
        if role.startswith("thigh_"):
            return blend(
                z, [(14, "back." + side), (42, "hock." + side), (100, "hip." + side), (173, "pelvis")]
            )
        return {"head": 1}

    for part in pieces():
        role = part.name[len(ROOT) + 2 :]
        part.parent = rig
        groups = {}
        for v in part.data.vertices:
            weights = influence(role, v)
            for key, w in weights.items():
                if w < 0.00001:
                    continue
                if key not in groups:
                    groups[key] = part.vertex_groups.new(name=key)
                groups[key].add([v.index], w, "REPLACE")
        part.modifiers.new("Sora | skin", "ARMATURE").object = rig
    bpy.context.view_layer.update()

    # Flick just the free end, keeping the part passing over the rim at rest.
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 49
    scene.render.fps = 24
    for frame, yaw, tilt, flick in [
        (1, 0, 0, 0),
        (13, 12, 5, -11),
        (25, 17, 7, 7),
        (37, 6, 2, 14),
        (49, 0, 0, 0),
    ]:
        scene.frame_set(frame)
        for name, values in [
            ("head", (0, tilt, yaw)),
            ("pinna.l", (tilt * 0.8, 0, tilt * 0.5)),
            ("pinna.r", (-tilt * 0.35, 0, 0)),
            ("tail.05", (0, flick * 0.5, flick)),
            ("tail.04", (flick * 0.2, 0, flick * 0.25)),
        ]:
            pb = rig.pose.bones[name]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = tuple(map(radians, values))
            pb.keyframe_insert("rotation_euler", frame=frame, group=name)
    rig.animation_data.action.name = "A distant footstep"
    scene.timeline_markers.new("Neutral", frame=1)
    scene.timeline_markers.new("Listening", frame=25)
    scene.frame_set(1)
    bpy.context.view_layer.update()


def export():
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects[ROOT]
    targets = [root, *pieces(), bpy.data.objects["Sora • skeleton"]]
    for ob in targets:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = root
    assert set(bpy.context.selected_objects) == set(targets)
    target = OUT / "exports/cat.glb"
    result = bpy.ops.export_scene.gltf(
        filepath=str(target),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_skins=True,
        export_animation_mode="ACTIONS",
        export_force_sampling=True,
    )
    assert "FINISHED" in result
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(target), disable_bone_shape=True)
    root = bpy.data.objects[ROOT]
    assert all(o.parent or o == root for o in bpy.context.scene.objects)
    assert all(not o.name.startswith(ROOT + "__support") for o in bpy.context.scene.objects)
    print("GLB import:", len(pieces()), "parts,", len(bpy.data.images), "textures")
