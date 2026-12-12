"""Rest skeleton, arc-length skinning and a saved, reversible listening gesture."""


def character():
    return sorted(
        (
            o
            for o in bpy.data.objects[ROOT].children_recursive
            if o.type == "MESH" and not o.name.startswith(N + "support")
        ),
        key=lambda o: o.name,
    )


def bones():
    data = bpy.data.armatures.new("Ash | skeleton")
    rig = bpy.data.objects.new(N + "rig", data)
    rig.parent = bpy.data.objects[ROOT]
    bpy.data.collections["03   Skeleton"].objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    data.display_type = "STICK"
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(label, parent, a, b):
        joint = data.edit_bones.new(label)
        joint.head, joint.tail = world(a), world(b)
        if parent:
            joint.parent = data.edit_bones[parent]
            joint.use_connect = (joint.head - joint.parent.tail).length < 0.00001

    bone("pelvis", None, (0, 235, 160), (0, 101, 191))
    bone("spine", "pelvis", (0, 101, 191), (0, -32, 204))
    bone("chest", "spine", (0, -32, 204), (0, -119, 218))
    bone("neck", "chest", (0, -119, 218), (0, -189, 372))
    bone("head", "neck", (0, -189, 372), (0, -364, 372))
    for side, s in SIDES:
        bone("ear_" + side, "head", (s * 80, -217, 468), (s * 142, -178, 626))
        bone("upper_" + side, "chest", (s * 71, -87, 241), (s * 92, -144, 92))
        bone("forearm_" + side, "upper_" + side, (s * 92, -144, 92), (s * 71, -349, 37))
        bone("front_" + side, "forearm_" + side, (s * 71, -349, 37), (s * 65, -438, 26))
        bone("femur_" + side, "pelvis", (s * 83, 223, 226), (s * 131, 99, 111))
        bone("tibia_" + side, "femur_" + side, (s * 131, 99, 111), (s * 101, 249, 64))
        bone("hock_" + side, "tibia_" + side, (s * 101, 249, 64), (s * 137, 75, 34))
        bone("hind_" + side, "hock_" + side, (s * 137, 75, 34), (s * 130, 7, 28))
    for i, (a, b) in enumerate(zip(BRUSH, BRUSH[1:])):
        bone(link(i), link(i - 1) if i else "pelvis", a[:3], b[:3])
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def link(i):
    return "tail" if i == 0 else "tail.%02d" % i


def weights(name, v):
    x, y, z = v.co * 1000
    z -= DECK

    def curve(driver, *nodes):
        for (a, n), (b, m) in zip(nodes, nodes[1:]):
            if driver <= b:
                if n == m:
                    return {n: 1}
                t = max(0, (driver - a) / (b - a))
                t = t * t * (3 - 2 * t)
                return {n: 1 - t, m: t}
        return {nodes[-1][1]: 1}

    if name == "tail":
        # Fourteen vertices on each section at half-joint intervals.
        return curve((v.index // 14) * 0.5, *[(i + 0.5, link(i)) for i in range(len(BRUSH) - 1)])
    if name == "body":
        if v.index >= len(TRUNK) * 16:
            # Keep the compression band stationary. Let the upper neck follow the skull.
            h = THROAT[v.index // 16 - len(TRUNK)][0]
            return curve(h, (-151, "chest"), (-36, "neck"), (34, "neck"), (127, "head"))
        return curve(y, (-98, "chest"), (47, "spine"), (196, "pelvis"))
    if name in ("collar", "bell", "ruff"):
        return {"neck": 1}
    if name.startswith(("tuft_", "ear_")):
        return {"ear_" + name[-1]: 1}
    k = name[-1]
    if name.startswith("paw_f"):
        return curve(
            y + 0.32 * (z - 50),
            (-400, "front_" + k),
            (-278, "forearm_" + k),
            (-169, "forearm_" + k),
            (-59, "upper_" + k),
        )
    if name.startswith("paw_b"):
        return curve(y, (30, "hind_" + k), (133, "hock_" + k), (227, "hock_" + k), (317, "tibia_" + k))
    if name.startswith("haunch_"):
        return curve(z, (21, "tibia_" + k), (122, "femur_" + k), (238, "femur_" + k), (328, "pelvis"))
    return {"head": 1}


def bind(o, rig):
    o.parent = rig
    groups = {}
    for v in o.data.vertices:
        w = weights(o.name[len(N) :], v)
        assert abs(sum(w.values()) - 1) < 1e-6 and set(w) <= set(rig.data.bones.keys())
        for joint, amount in w.items():
            if amount <= 0:
                continue
            if joint not in groups:
                groups[joint] = o.vertex_groups.new(name=joint)
            groups[joint].add([v.index], amount, "REPLACE")
    mod = o.modifiers.new("Skin", "ARMATURE")
    mod.object = rig


def rigging():
    rig = bones()
    for obj in character():
        bind(obj, rig)

    def sample():
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        return {
            o.name[len(N) :]: np.array([o.matrix_world @ v.co for v in o.evaluated_get(deps).data.vertices])
            for o in character()
        }

    start = sample()

    def turn(name, rot):
        p = rig.pose.bones[name]
        axes = p.bone.matrix_local.to_3x3()
        p.rotation_mode = "QUATERNION"
        p.rotation_quaternion = (axes.inverted() @ rot @ axes).to_quaternion()
        p.keyframe_insert("rotation_quaternion", frame=1, group=name)

    turn(
        "head",
        Matrix.Rotation(0.285, 3, "Z") @ Matrix.Rotation(0.075, 3, "Y") @ Matrix.Rotation(-0.042, 3, "X"),
    )
    for side, s in SIDES:
        turn("ear_" + side, Matrix.Rotation(0.085 * s, 3, "Y") @ Matrix.Rotation(-0.16 * s, 3, "Z"))
    for i, d in [(6, -0.045), (7, -0.12), (8, -0.21), (9, -0.17), (10, -0.10)]:
        turn(link(i), Matrix.Rotation(d, 3, "X") @ Matrix.Rotation(-0.15 * d, 3, "Y"))
    action = rig.animation_data.action
    action.name = "Listening"
    action.use_fake_user = True
    bpy.context.scene.frame_set(1)
    now = sample()
    motion = {k: round(float(np.linalg.norm(now[k] - v, axis=1).max() * 1000), 4) for k, v in start.items()}
    assert min(motion["head"], motion["tail"]) > 10
    assert all(motion[k] < 0.01 for k in motion if k.startswith("paw_"))
    assert now["tail"][:, 2].min() >= DECK * 0.001 - 0.00001
    rotations = {p.name: p.rotation_quaternion.copy() for p in rig.pose.bones}
    rig.animation_data_clear()
    contacts = clearance_sweep(rig, rotations)
    for p in rig.pose.bones:
        p.matrix_basis = Matrix.Identity(4)
    neutral = sample()
    residual = max(float(np.linalg.norm(neutral[k] - v, axis=1).max()) for k, v in start.items())
    assert residual < 1e-6
    receipt = dict(
        action=action.name,
        displacement_mm=motion,
        clearance=contacts,
        neutral_error_m=residual,
        bones=list(rig.data.bones.keys()),
    )
    Path("/workspace/exports/pose.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print("D06 POSE", json.dumps(receipt))


def clearance_sweep(rig, rotations):
    """Check both poses and in-betweens on the actually deformed triangular surfaces."""
    from mathutils import Quaternion
    from mathutils.bvhtree import BVHTree

    parts = {o.name[len(N) :]: o for o in character()}
    result = []
    for k in range(11):
        for p in rig.pose.bones:
            p.rotation_quaternion = Quaternion().slerp(rotations[p.name], k / 10)
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        trees = {key: BVHTree.FromObject(o, deps) for key, o in parts.items()}
        # The bail must connect. Only the base of the tail enters the torso.
        joined = trees["collar"].overlap(trees["bell"])
        assert joined
        for name in ("collar", "bell", "tail"):
            for other, tree in trees.items():
                if name == other or {name, other} == {"collar", "bell"}:
                    continue
                hits = trees[name].overlap(tree)
                if name == "tail" and other == "body":
                    assert hits and all(i < 14 * 6 for i, _ in hits)
                else:
                    assert not hits, (k, name, other, len(hits))
        result.append(dict(t=k / 10, bail_contacts=len(joined), unwanted_hits=0))
    return result
