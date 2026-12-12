"""Blender armature and motion for the independent Nocturne asset."""

import bpy
from math import radians
from mathutils import Vector

if __name__ != "__main__":
    from .sculpt import ROOT, SIDE, OUT, ANIMAL, TRACK, collection

BAND = {"collar", "link", "bell"}
RIG = "Nox | chassis"


def pieces():
    return [o for o in bpy.data.objects[ROOT].children_recursive if o.type == "MESH"]


def rigging():
    rig = bpy.data.objects.new(RIG, bpy.data.armatures.new("Nox"))
    collection(ANIMAL).objects.link(rig)
    rig.parent = bpy.data.objects[ROOT]
    rig.data.display_type = "STICK"
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, p, q, parent=None):
        b = rig.data.edit_bones.new(name)
        b.head = Vector(p) * 0.001
        b.tail = Vector(q) * 0.001
        if parent:
            b.parent = rig.data.edit_bones[parent]

    bone("pelvis", (0, 163, 83), (0, 61, 110))
    bone("spine", (0, 61, 110), (0, -39, 161), "pelvis")
    bone("chest", (0, -39, 161), (0, -82, 252), "spine")
    bone("neck", (0, -82, 252), (0, -101, 310), "chest")
    bone("head", (0, -101, 310), (0, -212, 310), "neck")
    bone("chime", (0, -159, 270), (0, -179, 228), "neck")
    for s, k in SIDE:
        bone("scanner." + k, (79 * s, -106, 425), (129 * s, -80, 548), "head")
        bone("shoulder." + k, (58 * s, -90, 211), (55 * s, -107, 144), "chest")
        bone("bracer." + k, (55 * s, -107, 144), (51 * s, -134, 32), "shoulder." + k)
        bone("front." + k, (51 * s, -134, 32), (51 * s, -186, 18), "bracer." + k)
        bone("haunch." + k, (92 * s, 67, 102), (98 * s, 8, 35), "pelvis")
        bone("rear." + k, (98 * s, 8, 35), (102 * s, -72, 16), "haunch." + k)
    names = ["tail"] + ["tail.%02d" % i for i in range(1, len(TRACK) - 1)]
    for i, name in enumerate(names):
        bone(name, TRACK[i], TRACK[i + 1], names[i - 1] if i else "pelvis")
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)

    def blend(t, stops):
        t = min(max(t, stops[0][0]), stops[-1][0])
        for (start, first), (end, second) in zip(stops, stops[1:]):
            if t <= end:
                u = (t - start) / (end - start)
                u = u * u * (3 - 2 * u)
                return {first: 1 - u, second: u}

    def weights(role, v):
        x, y, z = v.co * 1000
        k = role[-1]
        if role == "tail":
            # Each three-ring bay follows a rigid link except its narrow flexible boot.
            station = v.index // 8
            if v.index >= 48 * 8:
                station = 0 if v.index == 48 * 8 else 47
            j = min(station // 3, len(names) - 1)
            return (
                {names[j - 1]: 0.5, names[j]: 0.5}
                if 0 < station < 45 and not station % 3
                else {names[j]: 1}
            )
        if role in BAND:
            return {"neck" if role == "collar" else "chime": 1}
        if role == "body":
            if z > 245:
                return blend(z, [(245, "chest"), (266, "neck")])
            return blend(z - y, [(-18, "pelvis"), (120, "spine"), (265, "chest")])
        if role == "service":
            return {"spine": 1}
        if role == "bib":
            return {"chest": 1}
        if role in ("ear_l", "ear_r"):
            return {"scanner." + k: 1}
        if role.startswith(("mantle_", "rotor_")):
            return {"shoulder." + k: 1}
        if role.startswith("foreleg_"):
            return (
                blend(z, [(26, "front." + k), (50, "bracer." + k)])
                if z < 80
                else blend(z, [(135, "bracer." + k), (149, "shoulder." + k)])
            )
        if role.startswith("shin_"):
            return {"bracer." + k: 1}
        if role.startswith(("thigh_", "hip_drive_")):
            return {"haunch." + k: 1}
        if role.startswith("paw_"):
            return {("front." if role[4] == "f" else "rear.") + k: 1}
        return {"head": 1}

    for o in pieces():
        o.parent = rig
        role = o.name[len(ROOT) + 2 :]
        groups = {}
        for v in o.data.vertices:
            for label, w in weights(role, v).items():
                if w < 1e-7:
                    continue
                if label not in groups:
                    groups[label] = o.vertex_groups.new(name=label)
                groups[label].add([v.index], w, "REPLACE")
            assert abs(sum(g.weight for g in v.groups) - 1) < 1e-5, (role, v.index)
        o.modifiers.new("Patrol | skin", "ARMATURE").object = rig
    bpy.context.view_layer.update()

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 61
    scene.render.fps = 24
    # The head scans, pauses on a signal, then re-centres. A wave runs up the last links.
    for frame, yaw, roll, pitch, ear, swing in [
        (1, 0, 0, 0, 0, 0),
        (11, -9, -2, 2, 4, -3),
        (23, 18, 4, -2, 1, 4),
        (31, 22, 7, -4, -6, 7),
        (41, 21, 6, -2, 3, 0),
        (53, 4, -2, 1, 1, -6),
        (61, 0, 0, 0, 0, 0),
    ]:
        scene.frame_set(frame)
        for label, angles in [
            ("head", (pitch, roll, yaw)),
            ("scanner.l", (ear, ear * 0.67, 0)),
            ("scanner.r", (-ear * 0.42, -ear, ear * 0.3)),
            ("tail.10", (0, 0, swing * 0.64)),
            ("tail.11", (swing * 0.47, 0, swing * 0.58)),
            ("tail.12", (swing * 0.55, 0, swing)),
            ("tail.13", (swing * 0.51, 0, swing)),
            ("tail.14", (0, 0, swing * 0.77)),
        ]:
            p = rig.pose.bones[label]
            p.rotation_mode = "XYZ"
            p.rotation_euler = tuple(map(radians, angles))
            p.keyframe_insert("rotation_euler", frame=frame, group=label)
    rig.animation_data.action.name = "N09 | Perimeter sweep"
    scene.timeline_markers.new("Home", frame=1)
    scene.timeline_markers.new("Acquired", frame=31)
    scene.frame_set(1)
    bpy.context.view_layer.update()


def export():
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects[ROOT]
    targets = [root, *pieces(), bpy.data.objects[RIG]]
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
