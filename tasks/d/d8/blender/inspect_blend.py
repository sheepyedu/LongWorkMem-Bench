"""Private, disposable Blender process. Never stage this for a public measurement."""

import json
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, "/scripts")
from limbs import arm_vertices, arm_penetration, resolve_roles
from measure import mesh_data, numbers, digest, matrix, pbr, intersections

job = json.loads(sys.argv[-1])
glb = job.get("glb")
if glb:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(
        filepath=str(Path(glb).resolve()), disable_bone_shape=True
    )
scene = bpy.context.scene
objs = scene.objects
root = objs.get("rinne__root")
rigs = [o for o in objs if o.type == "ARMATURE"]
rig = rigs[0] if len(rigs) == 1 else None
if glb and rig:
    rig.animation_data_clear()
    for b in rig.pose.bones:
        b.matrix_basis.identity()
bpy.context.view_layer.update()
graph = bpy.context.evaluated_depsgraph_get()
meshes = sorted((o for o in objs if o.type == "MESH"), key=lambda o: o.name)
pointers = {}
parts = {}
geo = {}
sides = (("l", 1), ("r", -1))


def material(m, area):
    origin = m.original
    ptr = pointers.setdefault(origin.as_pointer(), len(pointers) + 1)
    vals = pbr(origin)
    valid = False
    if vals and origin.use_nodes:
        output = next(
            (
                n
                for n in origin.node_tree.nodes
                if n.type == "OUTPUT_MATERIAL" and n.is_active_output
            ),
            None,
        )
        node = (
            next((link.from_node for link in output.inputs["Surface"].links), None)
            if output
            else None
        )
        valid = bool(
            node
            and node.type == "BSDF_PRINCIPLED"
            and all(
                not node.inputs[k].is_linked
                for k in ("Metallic", "Roughness", "Base Color", "Alpha")
            )
            and node.inputs["Alpha"].default_value > 0.9
        )
    return dict(
        ptr=ptr,
        name=origin.name,
        area=round(area, 8),
        solid=valid,
        rgb=vals.get("Base Color", [])[:3],
        rough=vals.get("Roughness"),
        metal=vals.get("Metallic"),
    )


def extra(o):
    ev = o.evaluated_get(graph)
    mesh = ev.to_mesh()
    try:
        areas = {}
        for f in mesh.polygons:
            areas[f.material_index] = areas.get(f.material_index, 0) + f.area
        used = {}
        assigned = True
        for idx in sorted(areas):
            if idx >= len(ev.material_slots) or not ev.material_slots[idx].material:
                assigned = False
                continue
            m = ev.material_slots[idx].material.original
            used[m] = used.get(m, 0.0) + areas[idx]
        mats = [material(m, area) for m, area in used.items()]
        uv = mesh.uv_layers.active
        mesh.calc_loop_triangles()
        triangles = len(mesh.loop_triangles)
        valid = 0
        if uv:
            for tri in mesh.loop_triangles:
                a, b, c = (uv.data[j].uv for j in tri.loops)
                valid += abs((b - a).cross(c - a)) > 1e-11
        return dict(
            faces=len(mesh.polygons),
            mats=mats,
            uv=bool(triangles and valid >= 0.97 * triangles),
            slots=assigned,
            area=round(sum(areas.values()), 7),
        )
    finally:
        ev.to_mesh_clear()


def skin(o):
    if not rig or not any(
        m.type == "ARMATURE" and m.object == rig and m.show_viewport and m.show_render
        for m in o.modifiers
    ):
        return [], False
    groups = {
        g.index: g.name
        for g in o.vertex_groups
        if g.name in rig.data.bones and rig.data.bones[g.name].use_deform
    }
    used = set()
    ok = True
    for v in o.data.vertices:
        weights = [e for e in v.groups if e.group in groups and e.weight > 0.00001]
        used.update(groups[e.group] for e in weights)
        ok &= abs(sum(e.weight for e in weights) - 1) < 0.02
    return sorted(used), ok


def shape_keys(o):
    keys = o.data.shape_keys
    if not keys:
        return {}
    basis = keys.reference_key.data
    return {
        k.name: digest([numbers(v.co - w.co) for v, w in zip(k.data, basis)])
        for k in keys.key_blocks
        if any((v.co - w.co).length > 0.0001 for v, w in zip(k.data, basis))
    }


for o in meshes:
    role = o.name.removeprefix("rinne__root__")
    if role in parts:
        role = o.name + "#duplicate"
    data, v, t = mesh_data(o, graph)
    if not len(v) or not len(t):
        continue
    geo[role] = (v, t)
    groups, weighted = skin(o)
    parts[role] = dict(
        name=o.name,
        lo=numbers(v.min(0)),
        hi=numbers(v.max(0)),
        center=numbers((v.min(0) + v.max(0)) / 2),
        visible=data["rendered"] and o.visible_get(),
        tri=data["triangles"],
        components=data["components"],
        bad_edges=data["nonmanifold"],
        flipped=data["inconsistent"],
        volume=round(data["volume"], 9),
        signature=data["signature"],
        keys=shape_keys(o),
        groups=groups,
        weighted=weighted,
        **extra(o),
    )
# Canonical roles drive measurements. Naming predicates use the raw object names.
for actual, missing in resolve_roles(job.get("roles", []), parts).items():
    parts[missing] = parts.pop(actual)
    geo[missing] = geo.pop(actual)


def bvh(key):
    v, t = geo[key]
    return BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)


def contact(a, b):
    if a not in geo or b not in geo:
        return {}
    tree = bvh(b)
    distances = [tree.find_nearest(Vector(p))[3] for p in geo[a][0]]
    overlap = intersections(geo[a], geo[b])
    return dict(
        distance=round(min(distances), 6),
        depth_fraction=round(overlap["penetrating_ratio"], 5),
        overlap=round(overlap["intersection_volume_ratio"], 5),
    )


def arm_mask(sign, candidate):
    return np.asarray(arm_vertices(*geo["body"], sign, candidate), dtype=bool)


def exact_rest(data):
    """Compare the whole rest skeleton at native precision after an identity operation."""
    return digest(
        {
            "world": [list(row) for row in rig.matrix_world],
            "bones": {
                b.name: [
                    b.parent.name if b.parent else None,
                    b.use_deform,
                    list(b.head_local),
                    list(b.tail_local),
                    [list(row) for row in b.matrix_local],
                ]
                for b in data.bones
            },
        }
    )


def arms(v):
    result = {}
    for side, k in sides:
        region = (v[:, 0] * k > 0.141) & (v[:, 2] > 0.56) & (v[:, 2] < 1.245)
        arm = v[arm_mask(k, region)]
        if len(arm):
            result[side] = dict(
                reach=round(float((arm[:, 0] * k).max()), 5),
                height=round(float(np.ptp(arm[:, 2])), 5),
                wrist=round(float(arm[:, 2].min()), 5),
                points=len(arm),
            )
    return result


def lacings():
    if "lacing" not in geo:
        return []
    v, t = geo["lacing"]
    # Occupancy on four sectors and opposing slopes on the tangent plane.
    found = []
    for axis, k in ((0, 1), (0, -1), (1, 1), (1, -1)):
        u = v[t]
        mid = u.mean(1)
        on = (
            (mid[:, axis] * k > 0.065)
            & (mid[:, axis] * k > abs(mid[:, 1 - axis]))
            & (mid[:, 2] > 0.45)
            & (mid[:, 2] < 1.17)
        )
        edges = (u[on] - np.roll(u[on], 1, axis=1)).reshape(-1, 3)
        slopes = edges[:, 1 - axis] * edges[:, 2]
        found.append(
            bool(
                on.sum() >= 4
                and np.ptp(u[on, :, 2]) > 0.04
                and (slopes > 1e-6).any()
                and (slopes < -1e-6).any()
            )
        )
    return found


def pendant(side, k):
    key = "cross_" + side
    if key not in geo or "headdress" not in geo:
        return {}
    v, t = geo[key]
    h = geo["headdress"][0]
    h = h[h[:, 0] * k > 0.065]
    if not len(h):
        return {}
    zmin, zmax = v[:, 2].min(), v[:, 2].max()
    width = max(np.ptp(v[:, 0]), np.ptp(v[:, 1]))
    # The crossbar protrudes on both sides of a narrow vertical stem.
    axis = int(np.ptp(v[:, 1]) > np.ptp(v[:, 0]))
    zs = (v[:, 2] - zmin) / max(zmax - zmin, 1e-8)
    center = (v[:, axis].min() + v[:, axis].max()) / 2
    ext = abs(v[:, axis] - center)
    bar = (ext > 0.38 * width) & (zs > 0.18) & (zs < 0.96)
    shape = bool(
        (bar & (v[:, axis] < center)).any()
        and (bar & (v[:, axis] > center)).any()
        and (ext[zs < 0.08] < 0.34 * width).any()
        and (ext[zs > 0.96] < 0.34 * width).any()
    )
    return dict(
        contact=contact(key, "headdress"),
        shape=shape,
        tip=round(float(zmax - h[:, 2].min()), 6),
    )


def evaluated(key):
    o = objs[parts[key]["name"]].evaluated_get(graph)
    me = o.to_mesh()
    try:
        me.calc_loop_triangles()
        return np.asarray(
            [list(o.matrix_world @ v.co) for v in me.vertices]
        ), np.asarray([t.vertices[:] for t in me.loop_triangles], dtype=int)
    finally:
        o.to_mesh_clear()


def movement(pairs, key, mask=None):
    before, after = pairs[key][0], evaluated(key)[0]
    if before.shape != after.shape:
        return 0
    delta = np.linalg.norm(after - before, axis=1)
    if mask is not None:
        delta = delta[mask]
    return round(float(delta.max()), 6) if len(delta) else 0


def exercise():
    keys = ["body", "sleeve_l", "sleeve_r", "skirt_outer", "skirt_inner"]
    if not rig or not set(keys) <= parts.keys():
        return {}
    pose = rig.pose.bones
    saved = {b.name: b.matrix_basis.copy() for b in pose}
    for j, b in enumerate(pose):
        b.location.x += 0.009 * (-1 if j % 2 else 1)
    bpy.context.view_layer.update()
    changes = {k: movement(geo, k) for k in keys}
    for side, k in sides:
        changes["arm_" + side] = movement(
            geo, "body", arm_mask(k, geo["body"][0][:, 0] * k > 0.16)
        )
    for b in pose:
        b.matrix_basis = saved[b.name]
    bpy.context.view_layer.update()
    return changes


def display():
    act = next(
        (
            a
            for a in bpy.data.actions
            if (a.name == "POSE_GOTHIC" or glb and "POSE_GOTHIC" in a.name)
            and len(a.fcurves)
        ),
        None,
    )
    keys = ["body", "sleeve_l", "sleeve_r", "skirt_outer", "skirt_inner"]
    if not rig or not act or not set(keys) <= geo.keys():
        return {}
    rig.animation_data_create().action = act
    rig.animation_data.use_nla = False
    scene.frame_set(1 if not glb else int(act.frame_range[0]))
    bpy.context.view_layer.update()
    posed = {key: evaluated(key) for key in keys}
    if any(posed[key][0].shape != geo[key][0].shape for key in keys):
        return {}
    result = {}
    skirt = posed["skirt_outer"]
    tree = BVHTree.FromPolygons(
        skirt[0].tolist(), skirt[1].tolist(), all_triangles=True
    )
    for side, k in sides:
        body = geo["body"][0]
        arm = arm_mask(k, (body[:, 0] * k > 0.155) & (body[:, 2] > 0.48))
        if not arm.any():
            continue
        hand = arm & (body[:, 2] < body[arm, 2].min() + 0.075)
        v = posed["body"][0]
        hem = geo["skirt_outer"][0]
        selected = (hem[:, 0] * k > 0.10) & (hem[:, 2] < hem[:, 2].min() + 0.12)
        if not selected.any():
            continue
        sleeve = "sleeve_" + side
        sleeve_mask = np.ones(len(posed[sleeve][0]), dtype=bool)
        penetration = max(
            arm_penetration(posed[key], mask, layer)
            for layer in (skirt, posed["skirt_inner"])
            for key, mask in (("body", arm), (sleeve, sleeve_mask))
        )
        result[side] = dict(
            hand=movement(geo, "body", hand),
            sleeve=movement(geo, sleeve),
            distance=round(min(tree.find_nearest(Vector(p))[3] for p in v[hand]), 6),
            lift=round(float((skirt[0] - hem)[selected, 2].max()), 6),
            penetration=round(penetration, 6),
        )
    return result


collections = [
    c
    for c in bpy.data.collections
    if c in scene.collection.children_recursive
    and not any(o.type == "MESH" for o in c.all_objects)
    and not c.hide_render
]
studio = (
    scene.render.engine == "CYCLES"
    and any(o.type == "CAMERA" for c in collections for o in c.all_objects)
    and any(
        o.type == "LIGHT" and o.data.energy > 0 and not o.hide_render
        for c in collections
        for o in c.all_objects
    )
)
report = dict(
    parts=parts,
    mesh_count=len(meshes),
    studio=studio,
    root=matrix(root.matrix_world) if root else None,
    rooted=bool(
        root and root.type == "EMPTY" and set(meshes) <= set(root.children_recursive)
    ),
    extras=sorted(
        o.name
        for o in objs
        if o.type not in {"MESH", "EMPTY", "ARMATURE", "LIGHT", "CAMERA"}
        or (glb and o.type in {"CAMERA", "LIGHT"})
        or o.instance_collection
    ),
    packed=not bpy.data.libraries
    and not any(im.source == "FILE" and not im.packed_file for im in bpy.data.images),
    arms=arms(geo["body"][0]) if "body" in geo else {},
    lacing=lacings(),
    contacts={
        key: contact(key, target)
        for key, target in [
            ("chest_bow", "bodice"),
            ("bat_rose_l", "skirt_outer"),
            ("bat_rose_r", "skirt_outer"),
            ("sock_bow_l", "socks"),
            ("sock_bow_r", "socks"),
        ]
    },
    crosses={s: pendant(s, k) for s, k in sides},
    bones=len(rig.data.bones) if rig else 0,
    rest=digest(
        {
            "world": matrix(rig.matrix_world),
            "bones": {
                b.name: [
                    b.parent.name if b.parent else None,
                    b.use_deform,
                    numbers(b.head_local),
                    numbers(b.tail_local),
                    matrix(b.matrix_local),
                ]
                for b in rig.data.bones
            },
        }
    )
    if rig
    else None,
    neutral=False,
)
if rig:
    report["rest_exact"] = exact_rest(rig.data)
    if tuple(rig.scale) == (1.0, 1.0, 1.0):
        # Blender can rebuild roll matrices even when applying a unit scale.
        # Only a private copy is transformed. The submitted rig is untouched.
        clone = rig.data.copy()
        try:
            clone.transform(Matrix.Identity(4))
            report["rest_identity"] = exact_rest(clone)
        finally:
            bpy.data.armatures.remove(clone)
    report["neutral"] = all(
        np.allclose(np.asarray(b.matrix_basis), np.eye(4), atol=1e-4)
        for b in rig.pose.bones
    )
report["exercise"] = exercise()
report["display"] = display()
Path("/output/report.json").write_text(json.dumps(report, allow_nan=False))
