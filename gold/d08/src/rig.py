"""One axis-projected UV atlas and a mechanical four-second character performance."""

from collections import defaultdict
from math import sqrt
from mathutils import Quaternion
from grid import *


def unwrap():
    charts = []
    gap = 0.0016
    for ob in meshes():
        me = ob.data
        layer = me.uv_layers.new(name="Pip • Voxel atlas")
        neighbors = defaultdict(list)
        for poly in me.polygons:
            for e in poly.edge_keys:
                neighbors[e].append(poly.index)
        unseen = set(range(len(me.polygons)))
        for face in me.polygons:
            k = face.index
            if k not in unseen:
                continue
            unseen.remove(k)
            axis = max(range(3), key=lambda i: abs(face.normal[i]))
            u, v = (axis + 1) % 3, (axis + 2) % 3
            if face.normal[axis] < 0:
                u, v = v, u
            flat = {}
            queue = [k]
            # Projection is exact for one connected sheet of coplanar voxels.
            while queue:
                f = me.polygons[queue.pop()]
                for loop in f.loop_indices:
                    pt = me.vertices[me.loops[loop].vertex_index].co
                    flat[loop] = (pt[u], pt[v])
                for e in f.edge_keys:
                    for j in neighbors[e]:
                        if j in unseen and me.polygons[j].normal.dot(face.normal) > 0.9999:
                            queue.append(j)
                            unseen.remove(j)
            x, y = zip(*flat.values())
            left, bottom = min(x), min(y)
            width, height = max(x) - left, max(y) - bottom
            charts.append(
                (
                    width + 2 * gap,
                    height + 2 * gap,
                    layer,
                    [(i, x - left, y - bottom) for i, (x, y) in flat.items()],
                )
            )
        for edge in me.edges:
            a, b = (me.polygons[i].normal for i in neighbors[edge.key])
            edge.use_seam = a.dot(b) < 0.99
    charts.sort(key=lambda q: (-q[1], -q[0]))
    ideal = sqrt(sum(w * h for w, h, _, _ in charts))

    def pack(width):
        shelves = []
        height = 0.0
        placements = []
        for w, h, *_ in charts:
            shelf = next((q for q in shelves if q[0] + w <= width), None)
            if shelf is None:
                shelf = [0.0, height]
                shelves.append(shelf)
                height += h
            placements.append(tuple(shelf))
            shelf[0] += w
        return max(height, width), placements

    span, placement = min((pack(ideal * i / 100) for i in range(100, 145, 2)), key=lambda p: p[0])
    for (_, _, layer, chart), (x, y) in zip(charts, placement):
        for idx, u, v in chart:
            layer.data[idx].uv = ((u + x + gap) / span, (v + y + gap) / span)
    for ob in meshes():
        me = ob.data
        me.calc_loop_triangles()
        for f in me.loop_triangles:
            a, b, c = [me.uv_layers.active.data[i].uv for i in f.loops]
            assert (b - a).cross(c - a) > 1e-12, (ob.name, f.index)


def bind():
    sc = bpy.context.scene
    data = bpy.data.armatures.new("Pip • Articulation")
    rig = bpy.data.objects.new(ROOT + "__rig", data)
    group(CAT).objects.link(rig)
    rig.parent = bpy.data.objects[ROOT]
    data.display_type = "STICK"
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def link(name, a, b, parent=None):
        bone = data.edit_bones.new(name)
        if parent:
            bone.parent = data.edit_bones[parent]
        bone.head = V(a) * 0.001
        bone.tail = V(b) * 0.001

    link("pelvis", (0, 95, 43), (0, 95, 112))
    link("spine", (0, 95, 112), (0, 28, 180), "pelvis")
    link("chest", (0, 28, 180), (0, -43, 232), "spine")
    link("neck", (0, -43, 232), (0, -43, 306), "chest")
    link("head", (0, -47, 309), (0, -165, 309), "neck")
    link("pendant", (0, -139, 258), (0, -151, 206), "neck")
    for s, k in [(-1, "l"), (1, "r")]:
        link("ear." + k, (s * 94, -86, 530), (s * 141, -103, 635), "head")
        link("eye." + k, (s * 81, -229, 433), (s * 81, -252, 433), "head")
        for fore, x, y, z, parent in [("f", s * 56, -116, 156, "chest"), ("b", s * 122, 59, 136, "pelvis")]:
            limb = ("fore." if fore == "f" else "hind.") + k
            link(limb, (x, y, z), (x, y, 42), parent)
            link("paw." + fore + k, (x, y, 42), (x, y - 53, 22), limb)
    path = [
        (71, 166, 78),
        (146, 166, 79),
        (206, 153, 99),
        (259, 118, 142),
        (300, 99, 205),
        (301, 92, 281),
        (275, 88, 344),
        (236, 86, 398),
    ]
    chain = ["tail"] + ["tail.%02d" % i for i in range(1, 7)]
    for i, k in enumerate(chain):
        link(k, path[i], path[i + 1], chain[i - 1] if i else "pelvis")
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in meshes():
        o.parent = rig
        groups = {}
        name = o.name.split("__")[-1]

        def weights(x, y, z):
            if name == "body":
                t = max(0, min(2, (z - 57) / 82))
                return {"pelvis": max(0, 1 - t), "spine": 1 - abs(t - 1), "chest": max(0, t - 1)}
            if name in ("collar", "clasp"):
                return {"neck": 1}
            if name == "bell":
                return {"pendant": 1}
            if name.startswith("eye_"):
                return {"eye." + name[-1]: 1}
            if name.startswith("ear_"):
                return {"ear." + name[-1]: 1}
            if name.startswith("paw_"):
                w = max(0, min(1, (z - 37) / 46))
                return {"paw." + name[-2:]: 1 - w, ("fore." if name[-2] == "f" else "hind.") + name[-1]: w}
            if name == "tail":
                # Normalise along the bent centre line, blending two bones at each joint.
                p = V((x, y, z))

                def nearest(i):
                    a, b = V(path[i]), V(path[i + 1])
                    d = b - a
                    k = max(0, min(1, (p - a).dot(d) / d.length_squared))
                    return (p - a - d * k).length, i + k

                t = max(0, min(6, min(nearest(i) for i in range(7))[1] - 0.5))
                i = int(t)
                if i == 6:
                    return {chain[i]: 1}
                return {chain[i]: 1 - t + i, chain[i + 1]: t - i}
            return {"head": 1}

        for vert in o.data.vertices:
            for bone, w in weights(*(vert.co * 1000)).items():
                if w < 1e-7:
                    continue
                if bone not in groups:
                    groups[bone] = o.vertex_groups.new(name=bone)
                groups[bone].add([vert.index], w, "REPLACE")
        o.modifiers.new("Pip • Skin", "ARMATURE").object = rig
    sc.frame_start = 1
    sc.frame_end = 97
    sc.render.fps = 24

    def rotate(key, f, steps):
        pb = rig.pose.bones[key]
        pb.rotation_mode = "QUATERNION"
        q = Quaternion()
        for axis, degrees in steps:
            direction = pb.bone.matrix_local.to_3x3().inverted() @ axis
            q = q @ Quaternion(direction.normalized(), radians(degrees))
        pb.rotation_quaternion = q
        pb.keyframe_insert(data_path="rotation_quaternion", frame=f, group=key)

    for f, a, b in [
        (1, 0, 0),
        (13, 0, 0.4),
        (26, 0.63, 0.85),
        (40, 1, 1),
        (55, 0.96, 0.36),
        (70, -0.25, -0.56),
        (88, 0, -0.27),
        (97, 0, 0),
    ]:
        rotate("head", f, [(Z, 12 * a), (Y, -5 * a), (X, -2 * a)])
        for i, k in enumerate(chain[2:]):
            rotate(k, f, [(Y, [1, 3, 4, 3, 1][i] * b), (X, [1, 1, 2, 1, 1][i] * a)])
        rotate("pendant", f, [(Y, -6 * b)])
    for f, k in [(1, 0), (25, 0), (29, 1), (35, -0.16), (39, 0), (55, 0), (59, 0.9), (64, 0), (97, 0)]:
        rotate("ear.r", f, [(X, k * 7), (Y, k * 2)])
        rotate("ear.l", f, [(X, k * 2)])
    for f, k in [
        (1, 1),
        (11, 1),
        (14, 0.0625),
        (15, 0.0625),
        (18, 1),
        (67, 1),
        (70, 0.0625),
        (73, 1),
        (97, 1),
    ]:
        for key in ["eye.l", "eye.r"]:
            pb = rig.pose.bones[key]
            pb.scale = (1, 1, k)
            pb.keyframe_insert(data_path="scale", frame=f, group=key)
    action = rig.animation_data.action
    action.name = "Pip | Curious"
    action.use_fake_user = True
    for curve in action.fcurves:
        for key in curve.keyframe_points:
            key.handle_left_type = key.handle_right_type = "AUTO_CLAMPED"
    for label, f in [("Sit", 1), ("Blink", 14), ("Listen", 29), ("What was that?", 40), ("Reset", 97)]:
        sc.timeline_markers.new(label, frame=f)
    sc.frame_set(1)
    rig.select_set(False)
    bpy.context.view_layer.update()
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
