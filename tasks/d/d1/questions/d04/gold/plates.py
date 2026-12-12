"""Independent camera plates and swept fit inspection from the sealed D04 file."""

from pathlib import Path
import json
import sys

PLATES = {
    "first-light": (32, 15, (0, -0.066, 0.170), 0.837, 1, False),
    "stretch": (15, 6, (0, -0.099, 0.159), 0.766, 1, False),
    "catnap": (26, 10, (0, -0.109, 0.162), 0.758, 16, True),
    "portrait": (-12, 14, (0, -0.229, 0.150), 0.379, 16, False),
    "profile": (90, 11, (0, -0.050, 0.168), 1.00, 1, False),
    "plume": (148, 24, (0, -0.008, 0.187), 0.895, 16, False),
    "mittens": (-35, 35, (0, -0.305, 0.078), 0.403, 1, False),
    "brass": (0, 1, (0, -0.142, 0.041), 0.135, 16, False),
    "rise": (-43, 18, (0, -0.093, 0.162), 0.891, 16, False),
    "zenith": (0, 89, (0, -0.045, 0.091), 1.09, 1, False),
}
ROOT = "cat__root"
P = ROOT + "__"


def pose(t, blink):
    import bpy

    sc = bpy.context.scene
    rig = bpy.data.objects[P + "rig"]
    rig.animation_data.action = bpy.data.actions["Sun Salute" if t != 1 else "Stretch"]
    sc.frame_set(t)
    rig["Catnap"] = float(blink)
    rig.update_tag()
    bpy.context.view_layer.update()
    lids = [
        o.data.shape_keys.key_blocks["Catnap"].value
        for o in sc.objects
        if o.type == "MESH" and o.data.shape_keys
    ]
    assert len(lids) == 6 and all(abs(value - blink) < 1e-5 for value in lids)


def shoot(name, out, resolution=1024, samples=48):
    import bpy
    from math import radians, sin, cos
    from mathutils import Vector

    az, el, target, field, t, blink = PLATES[name]
    pose(t, blink)
    sc = bpy.context.scene
    if name == "plume":
        bpy.data.objects["Bounce"].hide_render = True
    if name == "brass":
        fill = bpy.data.objects["Window"]
        fill.location = (-0.049, -0.282, 0.057)
        fill.rotation_euler = (Vector(target) - fill.location).to_track_quat("-Z", "Y").to_euler()
        fill.data.energy = 0.21
        fill.data.size = 0.074
    cam = sc.camera
    a, b = radians(az), radians(el)
    cam.location = Vector(target) + Vector((sin(a) * cos(b), -cos(a) * cos(b), sin(b))) * (
        field * cam.data.lens / 36
    )
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x = sc.render.resolution_y = resolution
    sc.render.resolution_percentage = 100
    sc.render.image_settings.color_mode = "RGB"
    sc.render.filepath = str(out / (name + ".png"))
    bpy.ops.render.render(write_still=True)


def contacts():
    import bpy
    import itertools
    from mathutils.bvhtree import BVHTree

    dg = bpy.context.evaluated_depsgraph_get()
    cats = [o for o in bpy.data.objects[ROOT].children_recursive if o.type == "MESH"]
    solids = {}
    travel = {}
    inside = {}
    triangles = 0
    for ob in cats:
        mesh = ob.evaluated_get(dg)
        verts = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
        faces = [t.vertices[:] for t in mesh.data.loop_triangles]
        key = ob.name.removeprefix(P)
        solids[key] = BVHTree.FromPolygons(verts, faces, all_triangles=True)
        overlap = sum(
            1
            for i, j in solids[key].overlap(solids[key])
            if i < j and not set(faces[i]).intersection(faces[j])
        )
        if overlap:
            inside[key] = overlap
        triangles += len(faces)
        travel[key] = [min(p.z for p in verts), max(p.z for p in verts)]
    pairs = {}
    for a, b in itertools.combinations(sorted(solids), 2):
        hits = solids[a].overlap(solids[b])
        if hits:
            pairs[a + "/" + b] = len(hits)
    return dict(
        crossings=pairs,
        self_hits=inside,
        triangles=triangles,
        foot_z_m={k: v[0] for k, v in travel.items() if k.startswith("paw_")},
    )


def audit(out):
    import bpy

    root = bpy.data.objects[ROOT]
    rig = bpy.data.objects[P + "rig"]
    objects = [ob for ob in root.children_recursive if ob.type == "MESH"]
    weights = []
    for ob in objects:
        for v in ob.data.vertices:
            weights.append(
                sum(g.weight for g in v.groups if ob.vertex_groups[g.group].name in rig.data.bones)
            )
    assert max(abs(w - 1) for w in weights) < 1.0e-5
    frames = {}
    motion = {}
    start = {}
    for i in range(1, 31):
        pose(i, 0)
        frames[str(i)] = contacts()
        dg = bpy.context.evaluated_depsgraph_get()
        for key in ("head", "tail"):
            ev = bpy.data.objects[P + key].evaluated_get(dg)
            positions = [ev.matrix_world @ v.co for v in ev.data.vertices]
            if i == 1:
                start[key] = positions
            motion[key] = max(
                motion.get(key, 0), max((p - q).length for p, q in zip(start[key], positions, strict=True))
            )
    for i in range(1, 11):
        pose(16, i / 10)
        frames["blink-%02d" % i] = contacts()
    # Seam joints in a multipart figure intentionally meet. No other contact
    # is allowed, including gaps in the whisker roots or in the bell fastener.
    joints = {
        "bail/bell",
        "bail/collar",
        "bell/bell_keyhole",
        "bell/bell_slot",
        "bell_keyhole/bell_slot",
        "body/head",
        "body/tail",
        "grin_l/grin_r",
        "head/laugh",
        "head/nose",
        "laugh/tongue",
        "muzzle_l/muzzle_r",
    }
    glints = set()
    for side in ("l", "r"):
        joints.update({f"body/paw_{end}{side}" for end in ("f", "b")})
        joints.update(
            pattern.replace("~", side)
            for pattern in (
                "ear_~/head",
                "eye_~/head",
                "grin_~/muzzle_~",
                "grin_~/nose",
                "head/muzzle_~",
                "head/whisker_~0",
                "head/whisker_~1",
                "laugh/muzzle_~",
                "muzzle_~/nose",
            )
        )
        glints.update(f"eye_{side}/{dot}_{side}" for dot in ("spark", "sun"))
    for name, frame in frames.items():
        hits = set(frame["crossings"])
        assert frame["triangles"] <= 8000 and not frame["self_hits"], name
        assert len(frame["foot_z_m"]) == 4 and all(abs(z) < 0.00001 for z in frame["foot_z_m"].values())
        assert joints <= hits, (name, joints - hits)
        if name.startswith("blink"):
            # Highlights sink into the head when the eyelids lower.
            hits -= set(x for x in hits if x.startswith(("head/spark_", "head/sun_")))
            assert hits <= joints | glints, (name, hits - joints - glints)
        else:
            assert hits == joints | glints, (name, hits ^ (joints | glints))
    summary = dict(
        frames=frames,
        assembly_joints=sorted(joints),
        neutral_highlights=sorted(glints),
        max_motion_m=motion,
        weighted_vertices=len(weights),
        min_weight_sum=min(weights),
        max_weight_sum=max(weights),
        meshes=len(objects),
        bones=len(rig.data.bones),
    )
    (out / "clearance.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    folder = Path("/output")
    if args[0] == "inspect":
        audit(folder)
    else:
        shoot(args[0], folder, *map(int, args[1:]))
