"""Independent camera plates and swept fit inspection from the sealed D02 file."""

from pathlib import Path
import json
import sys

PLATES = {
    "salon": (16, 16, (0.022, -0.077, 0.168), 0.852, 1, False),
    "loaf": (0, 6, (-0.022, -0.04, 0.203), 0.738, 1, False),
    "blink": (-12, 15, (0.013, -0.094, 0.148), 0.960, 16, True),
    "portrait": (7, 6, (0, -0.153, 0.289), 0.357, 1, False),
    "profile": (90, 12, (0, 0.01, 0.189), 0.81, 1, False),
    "plume": (-127, 26, (-0.044, 0.045, 0.171), 0.827, 1, False),
    "mittens": (-8, 8, (-0.009, -0.157, 0.079), 0.291, 1, False),
    "brass": (5, 3, (0, -0.219, 0.188), 0.154, 1, False),
    "call": (-27, 12, (-0.044, -0.046, 0.212), 0.762, 16, False),
    "porcelain": (29, 26, (0.28, -0.263, 0.05), 0.275, 1, False),
    "patisserie": (-12, 29, (-0.092, -0.392, 0.035), 0.25, 1, False),
    "zenith": (0, 86, (-0.024, 0.029, 0.152), 0.846, 1, False),
}
ROOT = "cat__root"
P = ROOT + "__"


def pose(t, blink):
    import bpy

    sc = bpy.context.scene
    rig = bpy.data.objects[P + "rig"]
    rig.animation_data.action = bpy.data.actions["Teatime" if t != 1 else "Loaf"]
    sc.frame_set(t)
    rig["Slow Blink"] = float(blink)
    rig.update_tag()
    bpy.context.view_layer.update()
    lids = [
        o.data.shape_keys.key_blocks["Slow Blink"].value
        for o in sc.objects
        if o.type == "MESH" and o.data.shape_keys
    ]
    assert len(lids) == 8 and all(abs(value - blink) < 1e-5 for value in lids)


def shoot(name, out, resolution=1024, samples=48):
    import bpy
    from math import radians, sin, cos
    from mathutils import Vector

    az, el, target, field, t, blink = PLATES[name]
    pose(t, blink)
    sc = bpy.context.scene
    cam = sc.camera
    a, b = radians(az), radians(el)
    cam.location = Vector(target) + Vector((sin(a) * cos(b), -cos(a) * cos(b), sin(b))) * (
        field * cam.data.lens / 36
    )
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    if name not in ("salon", "porcelain", "patisserie", "blink"):
        bpy.data.collections["08 • Pâtisserie"].hide_render = True
    if name in ("profile", "plume", "zenith"):
        for item in bpy.data.collections["09 • Conservatory"].objects:
            item.rotation_euler.z = a
    watch = (
        Vector((0, -0.212, 0.297))
        if name not in ("mittens", "brass", "porcelain", "patisserie", "plume", "zenith", "profile")
        else Vector(target)
    )
    cam.data.dof.focus_distance = (cam.location - watch).length
    cam.data.dof.aperture_fstop = 2.8 if name in ("portrait", "loaf", "salon", "blink", "call") else 8.0
    if name in ("salon", "blink", "call"):
        cam.data.dof.aperture_fstop = 4.8
    if name in ("brass", "mittens"):
        cam.data.dof.aperture_fstop = 18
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
    # Assembly seams are intentional. Catchlights and iris shells retract
    # under the face on closure, so only those contacts can change.
    joints = {
        "body/head",
        "body/tail",
        "bail/bell",
        "bail/collar",
        "bell/bell_keyhole",
        "bell/bell_slot",
        "bell_keyhole/bell_slot",
        "chin/head",
        "head/nose",
        "muzzle_l/muzzle_r",
        "smile_l/smile_r",
    }
    glints = set()
    optional = set()
    for side in ("l", "r"):
        joints.update({f"body/paw_{end}{side}" for end in ("f", "b")})
        joints.update(f"muzzle_{side}/whisker_{side}{j}" for j in range(5))
        joints.update(
            pattern.replace("~", side)
            for pattern in (
                "ear_~/head",
                "brow_~0/head",
                "brow_~1/head",
                "head/lid_~",
                "head/muzzle_~",
                "muzzle_~/nose",
                "muzzle_~/smile_~",
                "chin/muzzle_~",
                "nose/smile_~",
                "nose/nostril_~",
                "eye_~/lid_~",
            )
        )
        glints.update(f"eye_{side}/{dot}_{side}" for dot in ("spark", "sun"))
        glints.add(f"eye_{side}/head")
        optional.update(f"head/{dot}_{side}" for dot in ("spark", "sun"))
        optional.update(f"lid_{side}/{dot}_{side}" for dot in ("spark", "sun"))
    for label, frame in frames.items():
        hits = set(frame["crossings"])
        assert frame["triangles"] <= 8000 and not frame["self_hits"], (label, frame["self_hits"])
        assert len(frame["foot_z_m"]) == 4 and all(abs(z) < 0.00001 for z in frame["foot_z_m"].values())
        assert joints <= hits, (label, joints - hits)
        if label.startswith("blink"):
            assert hits <= joints | glints | optional, (label, hits - joints - glints - optional)
        else:
            assert hits == joints | glints, (label, hits ^ (joints | glints))
    layers = {}
    starts = {}
    for i in (1, 16):
        pose(i, False)
        dg = bpy.context.evaluated_depsgraph_get()
        for obj in root.children_recursive:
            if obj.type != "CURVES":
                continue
            key = obj.data.surface.name.removeprefix(P)
            evaluated = obj.evaluated_get(dg)
            hair = evaluated.data
            assert len(hair.curves) == len(obj.data.curves) and len(hair.points) == 4 * len(hair.curves)
            pts = [
                evaluated.matrix_world @ hair.position_data[j].vector
                for j in range(0, len(hair.position_data), 4)
            ]
            if i == 1:
                starts[key] = pts
            else:
                maximum = max((p - q).length for p, q in zip(starts[key], pts, strict=True))
                layers[key] = dict(strands=len(hair.curves), max_root_motion_m=maximum)
    assert len(layers) == 11 and all(
        layers[key]["max_root_motion_m"] > 0.01 for key in ("head", "tail", "ear_l", "ear_r")
    )
    summary = dict(
        frames=frames,
        layers=layers,
        strand_count=sum(v["strands"] for v in layers.values()),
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
