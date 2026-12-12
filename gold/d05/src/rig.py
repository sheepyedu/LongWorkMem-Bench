"""The sleeping pose, one texture atlas and the non-destructive dozing loop."""

import bpy
from math import floor, radians
from mathutils import Quaternion
from calico import ROOT, C, V, X, Y, Z, obj, face, tail, group


def meshes():
    return sorted(
        [o for o in bpy.data.objects[ROOT].children_recursive if o.type == "MESH"], key=lambda o: o.name
    )


def unwrap():
    # The atlas is shared. Smart projection follows sharp creases in the facets.
    bpy.ops.object.select_all(action="DESELECT")
    parts = meshes()
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obj("body")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=radians(57), island_margin=0.0025, area_weight=0.5, scale_to_bounds=False
    )
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, margin=0.0025, margin_method="SCALED", shape_method="CONVEX")
    bpy.ops.uv.seams_from_islands()
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in parts:
        mesh = o.data
        mesh.uv_layers.active.name = "Yuzu • Coat atlas"
        mesh.calc_loop_triangles()
        uv = mesh.uv_layers.active.data
        for f in mesh.loop_triangles:
            a, b, c = [uv[k].uv for k in f.loops]
            assert abs((b - a).cross(c - a)) > 1e-12, (o.name, f.index)
    bpy.ops.object.select_all(action="DESELECT")


def bind():
    sc = bpy.context.scene
    arm = bpy.data.armatures.new("Yuzu • Skeleton")
    rig = bpy.data.objects.new(ROOT + "__rig", arm)
    group("01   Yuzu   /   Calico").objects.link(rig)
    rig.parent = bpy.data.objects[ROOT]
    arm.display_type = "STICK"
    rig.show_in_front = False
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, a, b, parent=None):
        e = arm.edit_bones.new(name)
        if parent:
            e.parent = arm.edit_bones[parent]
        e.head = V(a) * 0.001
        e.tail = V(b) * 0.001
        return e

    bone("pelvis", (98, 70, 92), (90, 101, 133))
    bone("spine", (90, 101, 133), (8, 73, 159), "pelvis")
    bone("chest", (8, 73, 159), (-74, -8, 154), "spine")
    bone("neck", (-74, -8, 154), (-82, -81, 152), "chest")
    bone("head", (-82, -81, 152), (-82, -223, 152), "neck")
    for s, k in ((-1, "l"), (1, "r")):
        bone("ear." + k, face(V((88 * s, -35, 65))), face(V((115 * s, -11, 137))), "head")
    bone("pendant", (-184, -107, 82), (-190, -138, 32), "head")
    for name, x, y, limb, parent in [
        ("fl", -119, -155, "fore.L", "chest"),
        ("fr", -36, -153, "fore.R", "chest"),
        ("bl", 49, -132, "hind.L", "pelvis"),
        ("br", 138, -105, "hind.R", "pelvis"),
    ]:
        upper = (x, -35 if parent == "chest" else -5, 102 if parent == "chest" else 129)
        ankle = (x, y + 51, 23)
        bone(limb, upper, ankle, parent)
        bone("paw." + name, ankle, (x, y - 41, 18), limb)
    route = tail(True)[1]
    chain = [V(p[:3]) for p in route]
    stems = [0, 2, 4, 6, 8, 10, 12, 14, 16, 17]
    segment = ["tail"] + [f"tail.{i:02}" for i in range(1, len(stems) - 1)]
    for i, name in enumerate(segment):
        bone(name, chain[stems[i]], chain[stems[i + 1]], segment[i - 1] if i else "pelvis")
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in meshes():
        o.parent = rig
        role = o.name.removeprefix(ROOT + "__")
        groups = {}
        for v in o.data.vertices:
            x, y, z = v.co * 1000
            weights = {"head": 1.0}
            if role == "tail":
                ring = v.index // 9
                u = max(0, min(len(segment) - 1, (ring - 1) * 0.5))
                i = floor(u)
                weights = {segment[i]: 1 - (u - i)}
                if u - i > 0:
                    weights[segment[i + 1]] = u - i
            if role == "body":
                # Shoulder wrap and haunch are independent of the face controls.
                def hump(q):
                    return 1 / (0.18 + sum(t * t for t in q)) ** 2

                weights = {
                    "neck": hump(((x + 85) / 106, (y + 70) / 67, (z - 140) / 91)),
                    "chest": hump(((x + 90) / 136, (y - 18) / 99, (z - 136) / 122)),
                    "spine": hump(((x - 8) / 142, (y - 123) / 111, (z - 165) / 151)),
                    "pelvis": hump(((x - 119) / 164, (y - 56) / 112, (z - 104) / 124)),
                }
                if x > 0 and y < -45:
                    weights["hind.L" if x < 103 else "hind.R"] = hump(
                        ((x - 130) / 114, (y + 120) / 100, (z - 72) / 98)
                    )
            if role.startswith("ear_"):
                ear = max(0, min(1, (z - 202) / 46))
                weights = {"head": 1 - ear, "ear." + role[-1]: ear}
            if role in ("bell", "clasp"):
                weights = {"pendant": 1}
            if role.startswith("paw_"):
                end = role[-2:]
                limb = {"fl": "fore.L", "fr": "fore.R", "bl": "hind.L", "br": "hind.R"}[end]
                w = min(0.7, max(0, (y + 134) * 0.009))
                weights = {limb: w, "paw." + end: 1 - w}
            weights = dict(sorted(weights.items(), key=lambda pair: -pair[1])[:4])
            total = sum(weights.values())
            for field, w in weights.items():
                if w < 1e-7:
                    continue
                if field not in groups:
                    groups[field] = o.vertex_groups.new(name=field)
                groups[field].add([v.index], w / total, "REPLACE")
        mod = o.modifiers.new("Yuzu | Weights", "ARMATURE")
        mod.object = rig
    sc.render.fps = 24
    sc.frame_start = 1
    sc.frame_end = 97

    def turn(name, axis, angle, f):
        pb = rig.pose.bones[name]
        pb.rotation_mode = "QUATERNION"
        local = pb.bone.matrix_local.to_3x3().inverted() @ axis
        pb.rotation_quaternion = Quaternion(local.normalized(), radians(angle))
        pb.keyframe_insert(data_path="rotation_quaternion", frame=f, group=name)

    # Quiet lift, ear flick, slow curl of just the end of the tail. No root motion.
    for frame, k in [(1, 0), (18, 0.36), (40, 1), (60, 0.46), (81, 0.08), (97, 0)]:
        turn("head", X, -4.1 * k, frame)
        turn("pendant", X, 4.1 * k, frame)
        turn("tail.05", Y, 2.6 * k, frame)
        turn("tail.06", Y, 4.7 * k, frame)
        turn("tail.07", Y, 6.1 * k, frame)
        turn("tail.08", Y, 2.4 * k, frame)
    for frame, k in [(1, 0), (29, 0), (35, 1), (42, -0.2), (51, 0), (97, 0)]:
        turn("ear.r", X, 5 * k, frame)
        turn("ear.l", Y, 3 * k, frame)
    action = rig.animation_data.action
    action.name = "Yuzu | Afternoon doze"
    action.use_fake_user = True
    for curve in action.fcurves:
        for pt in curve.keyframe_points:
            pt.handle_left_type = pt.handle_right_type = "AUTO_CLAMPED"
    sc.timeline_markers.new("Neutral", frame=1)
    sc.timeline_markers.new("Ear flick", frame=35)
    sc.timeline_markers.new("Tail curl", frame=40)
    sc.frame_set(1)
    bpy.context.view_layer.update()
    rig.select_set(False)
    return rig


def sample():
    from quality import contacts

    sc = bpy.context.scene

    def coords(role):
        o = obj(role).evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [o.matrix_world @ v.co for v in o.data.vertices]

    sc.frame_set(1)
    at_rest = {k: coords(k) for k in ("head", "tail")}
    seen = set()
    minimum = 1
    rejected = {}
    self_hits = {}
    for f in range(1, 98):
        sc.frame_set(f)
        if f == 40:
            moves = {
                k: round(1000 * max((a - b).length for a, b in zip(at_rest[k], coords(k))), 3)
                for k in at_rest
            }
        probe = contacts()
        if probe["intersecting_faces"]:
            self_hits[str(f)] = probe["intersecting_faces"]
        for key in probe["contacts"]:
            seen.add(key)
            if any(x in key.split(" / ") for x in ("bell", "collar", "clasp")) and key not in (
                "bell / clasp",
                "clasp / collar",
            ):
                rejected.setdefault(key, []).append(f)
        minimum = min(minimum, min(p.z for p in coords("tail")))
    sc.frame_set(1)
    return dict(
        samples=97,
        motion_mm=moves,
        min_tail_height_mm=round(1000 * minimum, 5),
        contacts=sorted(seen),
        self_contacts=self_hits,
        accessory_intrusions=rejected,
    )
