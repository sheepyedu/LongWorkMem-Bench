"""Rigid vinyl assemblies. A joint test checks every part of the face."""


def joint(i, part):
    if part in ("case", "base", "halo", "ring"):
        return "plinth"
    if part in ("tail", "arm_l", "arm_r"):
        return part
    if part.startswith("paw_") or part in ("body", "treat") or (part == "prop" and i in (2, 4)):
        return "torso"
    return "head"


def setup_rig(i):
    r = get(i)
    data = bpy.data.armatures.new(r.name + " hinges")
    arm = post(r, bpy.data.objects.new(r.name + "__rig", data))
    data.display_type = "STICK"
    select([arm])
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(name, lo, hi, parent=None):
        b = data.edit_bones.new(name)
        b.head = Vector(lo) * M
        b.tail = Vector(hi) * M
        if parent:
            b.parent = data.edit_bones[parent]

    bone("plinth", (0, 0, 0), (0, 0, 15))
    bone("torso", (0, 0, 15), (0, 0, 90), "plinth")
    bone("head", (0, 0, 90), (0, 0, 167), "torso")
    bone("arm_l", (-23, -15, 65), (-25, -44, 51), "torso")
    bone("arm_r", (23, -15, 65), (25, -44, 51), "torso")
    s = -1 if i in (2, 5) else 1
    bone("tail", (15 * s, 21, 35), (48 * s, 10, 39), "torso")
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.select_set(False)
    for obj in group(r):
        part = obj.name.split("__")[1]
        if part == "case":
            continue
        vg = obj.vertex_groups.new(name=joint(i, part))
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        obj.modifiers.new("Articulate", "ARMATURE").object = arm


def yaw(i, degrees):
    b = piece(get(i), "rig").pose.bones["head"]
    q = b.bone.matrix_local.to_quaternion()
    b.rotation_mode = "QUATERNION"
    b.rotation_quaternion = q.inverted() @ Quaternion((0, 0, 1), radians(degrees)) @ q


def sampling(i):
    r = get(i)
    objects = {o.name.split("__")[1]: o for o in group(r)}
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    pts = {k: [v.co.copy() for v in o.evaluated_get(graph).data.vertices] for k, o in objects.items()}
    trees = {k: BVHTree.FromObject(o, graph) for k, o in objects.items()}
    gaps = {}
    for k in ("prop", "case", "halo", "ring", "treat"):
        if k not in trees:
            continue
        for other, tree in trees.items():
            if k != other:
                assert not trees[k].overlap(tree), (r.name, k, other)
        if k in ("prop", "treat"):
            seats = ["arm_l", "arm_r"] if k == "treat" else ["body" if i in (2, 4) else "head"]
            for seat in seats:
                gap = min(
                    min(trees[x].find_nearest(v)[3] for v in pts[y]) for x, y in ((k, seat), (seat, k))
                )
                assert gap < 0.00035, (r.name, k, seat, gap)
                gaps[k + " to " + seat] = round(1000 * gap, 6)
    return pts, gaps


def test_turn(i):
    r = get(i)
    initial, gaps = sampling(i)
    error = displacement = 0.0
    angles_deg = [-12, -6, 0, 6, 12, 18, 0]
    for deg in angles_deg:
        yaw(i, deg)
        current, _ = sampling(i)
        spin = Matrix.Rotation(radians(deg), 3, "Z")
        for k, vs in initial.items():
            rotates = joint(i, k) == "head"
            for old, new in zip(vs, current[k], strict=True):
                target = spin @ old if rotates else old
                error = max(error, (target - new).length)
                if k == "head":
                    displacement = max(displacement, (new - old).length)
    assert error < 0.000001 and displacement > 0.015, (r.name, error, displacement)
    return dict(
        samples=angles_deg,
        max_transform_error_m=error,
        travel_m=displacement,
        gaps_mm=gaps,
        triangles=triangles(group(r)),
        head_parts=sorted(k for k in initial if joint(i, k) == "head"),
    )


def promote():
    for i in range(1, 7):
        r = get(i)
        unwrap([promotion(r)])
        assert triangles(group(r)) <= 3500
        setup_rig(i)
    stats = {get(i).name: test_turn(i) for i in range(1, 7)}
    Path("/workspace/notes/fit.json").write_text(json.dumps(stats, indent=2) + "\n")
    save()


def withdraw():
    for i in range(1, 6):
        ring = piece(get(i), "ring")
        data = ring.data
        bpy.data.objects.remove(ring, do_unlink=True)
        bpy.data.meshes.remove(data)
    yaw(3, 18)
    sampling(3)
    save()
