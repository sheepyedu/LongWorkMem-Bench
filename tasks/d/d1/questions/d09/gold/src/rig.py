"""Nox | jointed neck, bearing mounts, folding legs and ten tail drivers."""

from mathutils import Quaternion
from mathutils.bvhtree import BVHTree


def link(i):
    return "tail" if i == 0 else "tail.%02d" % i


def armature():
    data = bpy.data.armatures.new("Nox / skeleton")
    rig = bpy.data.objects.new(N + "rig", data)
    rig.parent = bpy.data.objects[ROOT]
    bpy.data.collections["03   Skeleton"].objects.link(rig)
    data.display_type = "STICK"
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def joint(name, parent, start, end):
        b = data.edit_bones.new(name)
        b.head, b.tail = world(start), world(end)
        if parent:
            b.parent = data.edit_bones[parent]
            b.use_connect = (b.head - b.parent.tail).length < 0.000001

    joint("pelvis", None, (0, 102, 58), (0, 70, 120))
    joint("spine", "pelvis", (0, 70, 120), (0, -14, 174))
    joint("ribs", "spine", (0, -14, 174), (0, -81, 241))
    joint("neck", "ribs", (0, -81, 241), (0, -97, 307))
    joint("head", "neck", (0, -97, 307), (0, -210, 307))
    for side, s in SIDES:
        joint("ear_" + side, "head", (s * 72, -116, 422), (s * 109, -92, 531))
        joint("upper_" + side, "ribs", (s * 67, -94, 186), (s * 49, -96, 128))
        joint("forearm_" + side, "upper_" + side, (s * 49, -96, 128), (s * 42, -123, 38))
        joint("front_" + side, "forearm_" + side, (s * 42, -123, 38), (s * 42, -170, 16))
        joint("thigh_" + side, "pelvis", (s * 106, 62, 108), (s * 93, -11, 100))
        joint("tibia_" + side, "thigh_" + side, (s * 93, -11, 100), (s * 88, 78, 48))
        joint("hock_" + side, "tibia_" + side, (s * 88, 78, 48), (s * 85, 12, 25))
        joint("hind_" + side, "hock_" + side, (s * 85, 12, 25), (s * 85, -42, 11))
    for i, (p, q) in enumerate(zip(CABLE, CABLE[1:])):
        joint(link(i), link(i - 1) if i else "pelvis", p[:3], q[:3])
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def influence(key, vertex):
    x, y, z = vertex.co * 1000

    def blend(value, *stops):
        for (a, b), (c, d) in zip(stops, stops[1:]):
            if value <= c:
                if b == d:
                    return {b: 1.0}
                t = max(0, (value - a) / (c - a))
                t = t * t * (3 - 2 * t)
                return {b: 1 - t, d: t}
        return {stops[-1][1]: 1.0}

    if key == "body":
        return blend(
            z, (87, "pelvis"), (155, "spine"), (215, "ribs"), (265, "neck"), (295, "neck"), (315, "head")
        )
    if key == "tail":
        # Keep the centres of the links rigid and blend at the narrow black sleeves.
        stops = [(0, link(0))]
        for i in range(1, len(CABLE) - 1):
            stops.extend([(5 * i - 1, link(i - 1)), (5 * i + 1, link(i))])
        return blend(vertex.index // 8, *stops)
    if key == "chest":
        return {"ribs": 1}
    if key in ("collar", "bell"):
        return {"neck": 1}
    s = key[-1]
    if key.startswith("ear_"):
        return {key: 1}
    if key.startswith("shoulder_"):
        return {"upper_" + s: 1}
    if key.startswith("paw_f"):
        return blend(
            z, (28, "front_" + s), (48, "forearm_" + s), (118, "forearm_" + s), (145, "upper_" + s)
        )
    if key.startswith("paw_b"):
        return blend(y, (1, "hind_" + s), (30, "hock_" + s), (58, "hock_" + s), (84, "tibia_" + s))
    if key.startswith("haunch_"):
        return blend(z, (15, "tibia_" + s), (84, "thigh_" + s), (154, "thigh_" + s), (197, "pelvis"))
    if key.startswith("hip_"):
        return {"thigh_" + s: 1}
    return {"head": 1}


def bind(rig, parts):
    for key, obj in parts.items():
        obj.parent = rig
        groups = {}
        for v in obj.data.vertices:
            w = influence(key, v)
            assert abs(sum(w.values()) - 1) < 1e-6
            for bone, weight in w.items():
                if weight <= 0:
                    continue
                if bone not in groups:
                    assert bone in rig.data.bones
                    groups[bone] = obj.vertex_groups.new(name=bone)
                groups[bone].add([v.index], weight, "REPLACE")
        mod = obj.modifiers.new("Joint drive", "ARMATURE")
        mod.object = rig


def clearance(parts, t):
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    trees = {k: BVHTree.FromObject(o, deps) for k, o in parts.items()}
    for a, b in (
        ("collar", "bell"),
        ("nose", "muzzle"),
        ("whiskers_l", "muzzle"),
        ("whiskers_r", "muzzle"),
        ("ear_l", "head"),
        ("ear_r", "head"),
        ("head", "body"),
    ):
        assert trees[a].overlap(trees[b]), (t, a, b, "disconnected")
    for key in ["collar", "bell", "tail"]:
        for other, tree in trees.items():
            if other == key or {other, key} == {"collar", "bell"}:
                continue
            hits = trees[key].overlap(tree)
            if key == "tail" and other == "body":
                assert hits and max(i for i, _ in hits) < 8 * 7
            else:
                assert not hits, (t, key, other, len(hits))
    return dict(t=t, bail_contacts=len(trees["bell"].overlap(trees["collar"])), unwanted_hits=0)


def rigging():
    parts = {o.name[len(N) :]: o for o in bpy.data.objects[ROOT].children_recursive if o.type == "MESH"}
    rig = armature()
    bind(rig, parts)

    def sample():
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        return {
            k: np.asarray([obj.matrix_world @ v.co for v in obj.evaluated_get(deps).data.vertices])
            for k, obj in parts.items()
        }

    rest = sample()

    def turn(name, rotation):
        b = rig.pose.bones[name]
        axis = b.bone.matrix_local.to_3x3()
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = (axis.inverted() @ rotation @ axis).to_quaternion()
        b.keyframe_insert("rotation_quaternion", frame=1, group=name)

    turn(
        "head",
        Matrix.Rotation(0.48, 3, "Z") @ Matrix.Rotation(-0.14, 3, "X") @ Matrix.Rotation(0.064, 3, "Y"),
    )
    for side, s in SIDES:
        turn("ear_" + side, Matrix.Rotation(0.085 * s, 3, "Y") @ Matrix.Rotation(-0.26 * s, 3, "Z"))
    for i, theta in [(5, -0.065), (6, -0.15), (7, -0.16), (8, -0.10), (9, 0.05)]:
        turn(link(i), Matrix.Rotation(theta, 3, "X") @ Matrix.Rotation(-0.095 if i > 6 else 0, 3, "Y"))
    action = rig.animation_data.action
    action.name = "Alert"
    action.use_fake_user = True
    bpy.context.scene.frame_set(1)
    alert = sample()
    displacement = {
        k: round(float(np.linalg.norm(v - alert[k], axis=1).max() * 1000), 5) for k, v in rest.items()
    }
    assert min(displacement[k] for k in ("tail", "head")) > 10
    transforms = {p.name: p.rotation_quaternion.copy() for p in rig.pose.bones}
    rig.animation_data_clear()
    sweep = []
    for step in range(11):
        t = step / 10
        for p in rig.pose.bones:
            p.rotation_quaternion = Quaternion().slerp(transforms[p.name], t)
        sweep.append(clearance(parts, t))
        coords = sample()
        assert min(x[:, 2].min() for x in coords.values()) >= -0.00001
        assert all(np.allclose(coords[k], rest[k], atol=1.0e-7) for k in rest if k.startswith("paw_"))
    for p in rig.pose.bones:
        p.matrix_basis = Matrix.Identity(4)
    final = sample()
    residual = max(float(np.linalg.norm(v - final[k], axis=1).max()) for k, v in rest.items())
    assert residual < 1e-6
    info = dict(
        action=action.name,
        bones=list(rig.data.bones.keys()),
        displacement_mm=displacement,
        neutral_error_m=residual,
        clearance=sweep,
    )
    Path("/workspace/exports/pose.json").write_text(json.dumps(info, indent=2) + "\n")
    print("D09 MOTION", displacement, residual)
