"""Untrusted Blender file -> measurements only. Never load reference data here."""

import hashlib
import json
import math
from pathlib import Path
import sys
import bmesh
import bpy as b
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).parent))
from views import geometry
from names import canon

out = Path(sys.argv[-1])
glb = sys.argv[-2] == "glb"
if glb:
    b.ops.wm.read_factory_settings(use_empty=True)
    b.ops.import_scene.gltf(filepath="exports/character.glb", merge_vertices=False)
scene = b.context.scene
objects = scene.objects
prefix = "char__root__"
root = objects.get("char__root")
rig = objects.get(prefix + "rig")
if rig and rig.type != "ARMATURE":
    rig = None
meshes = [
    o for o in objects if o.type == "MESH" and not o.hide_render and o.visible_get()
]
roles = {o.name[len(prefix) :]: o for o in meshes if o.name.startswith(prefix)}
if glb:
    data = Path("exports/character.glb").read_bytes()
    doc = json.loads(data[20 : 20 + int.from_bytes(data[12:16], "little")])
    for node in doc["nodes"]:
        name = node.get("name", "")
        if (
            name.startswith(prefix)
            and "mesh" in node
            and name[len(prefix) :] not in roles
        ):
            hits = [
                o
                for o in meshes
                if o.data.name == doc["meshes"][node["mesh"]].get("name")
            ]
            if len(hits) == 1:
                # Blender can create an animation proxy with the original name
                # and suffix the one actual mesh. Never count both aliases.
                roles = {k: obj for k, obj in roles.items() if obj != hits[0]}
                roles[name[len(prefix) :]] = hits[0]
head = roles.get("head")
keys = head.data.shape_keys if head else None
if glb:
    for obj in [rig, keys]:
        if obj:
            obj.animation_data_clear()
    if rig:
        for p in rig.pose.bones:
            p.matrix_basis = Matrix.Identity(4)
    if keys:
        for k in keys.key_blocks:
            k.value = 0
b.context.view_layer.update()


def vertices(o):
    ev = o.evaluated_get(b.context.evaluated_depsgraph_get())
    return np.array([ev.matrix_world @ p.co for p in ev.data.vertices])


def identity(m):
    return np.allclose(np.asarray(m), np.eye(4), atol=1e-6)


def finish(m):
    if m and m.use_nodes:
        output = m.node_tree.get_output_node("ALL")
        if output and output.inputs[0].links:
            node = output.inputs[0].links[0].from_node
            if node.type == "BSDF_PRINCIPLED":
                i = node.inputs

                def color(k):
                    return [
                        round(255 * min(1, max(0, v)) ** (1 / 2.2))
                        for v in i[k].default_value[:3]
                    ]

                return dict(
                    name=m.name,
                    color=color("Base Color"),
                    metal=i["Metallic"].default_value,
                    strength=i["Emission Strength"].default_value,
                    emission=color("Emission Color"),
                    linked=[
                        k
                        for k in (
                            "Metallic",
                            "Emission Strength",
                            "Base Color",
                            "Emission Color",
                        )
                        if i[k].is_linked
                    ],
                )
    return {}


def trim_support(data, v, ids, index):
    remaining = [
        t.vertices[:] for t in data.loop_triangles if t.material_index != index
    ]
    if not remaining or not ids:
        return {}
    points = v[sorted(ids)]
    if np.ptp(points[:, 2]) >= 0.13:
        return {}
    support = BVHTree.FromPolygons(v.tolist(), remaining, all_triangles=True)
    sample_points = points[:: max(1, len(points) // 512)]
    distances = [support.find_nearest(p)[3] for p in sample_points]
    cloth = v[np.unique(remaining)]
    mid = cloth[(abs(cloth[:, 0]) < 0.18) & (cloth[:, 1] < 0) & (cloth[:, 2] > 0.4)]
    return dict(
        garment_gap=float(np.percentile(distances, 95)),
        hem_z=float(mid[:, 2].min()) if len(mid) else None,
    )


def wrap_bounds(bm, world):
    """Measure the chest garment without detached arm or knee accessories."""
    seen = set()
    garment = []
    for start in bm.verts:
        if start in seen:
            continue
        todo = [start]
        seen.add(start)
        points = []
        while todo:
            v = todo.pop()
            points.append(tuple(world @ v.co))
            for edge in v.link_edges:
                other = edge.other_vert(v)
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
        pts = np.asarray(points)
        lo, hi = pts.min(0), pts.max(0)
        if lo[0] < 0.035 and hi[0] > -0.035 and hi[2] > 0.85 and lo[2] < 1.21:
            garment.append(pts)
    if not garment:
        return None
    pts = np.concatenate(garment)
    return dict(lo=pts.min(0).tolist(), hi=pts.max(0).tolist())


def mesh(o):
    ev = o.evaluated_get(b.context.evaluated_depsgraph_get())
    data = ev.data
    v = vertices(o)
    bm = bmesh.new()
    bm.from_mesh(data)
    solid = (
        bool(bm.faces)
        and all(e.is_manifold and e.is_contiguous for e in bm.edges)
        and all(x.is_manifold for x in bm.verts)
    )
    volume = bm.calc_volume(signed=True) * ev.matrix_world.determinant()
    wrap = wrap_bounds(bm, ev.matrix_world) if o.name == prefix + "inner" else None
    bm.free()
    uv = data.uv_layers.active
    valid = 0
    areas = {}
    for t in data.loop_triangles:
        areas[t.material_index] = areas.get(t.material_index, 0) + t.area
        if uv:
            a, c, d = (uv.data[i].uv for i in t.loops)
            valid += abs((c - a).cross(d - a)) > 1e-12
    materials = []
    for i in sorted(areas, key=areas.get, reverse=True):
        mat = (
            finish(ev.material_slots[i].material) if i < len(ev.material_slots) else {}
        )
        ids = {j for p in data.polygons if p.material_index == i for j in p.vertices}
        if o.name == prefix + "obi" and len(areas) <= 64:
            mat.update(trim_support(data, v, ids, i))
        materials.append(
            mat
            | dict(
                lo=v[list(ids)].min(0).tolist(),
                hi=v[list(ids)].max(0).tolist(),
                area=areas[i],
            )
        )
    weighted = False
    if rig and any(
        m.type == "ARMATURE" and m.object == rig and m.show_render and m.show_viewport
        for m in o.modifiers
    ):
        groups = {
            g.index
            for g in o.vertex_groups
            if g.name in rig.data.bones and rig.data.bones[g.name].use_deform
        }
        weighted = all(
            abs(sum(g.weight for g in x.groups if g.group in groups) - 1) < 0.01
            for x in o.data.vertices
        )
    peaks = []
    if o.name == prefix + "ears":
        for sign in (1, -1):
            half = v[sign * v[:, 0] > 0.025]
            if len(half):
                peaks.append(float(half[:, 2].max()))
    return dict(
        wrap=wrap,
        peaks=peaks,
        lo=v.min(0).tolist(),
        hi=v.max(0).tolist(),
        solid=solid and volume > 1e-9,
        volume=volume,
        uv=valid == len(data.loop_triangles) > 0,
        materials=materials,
        weighted=weighted,
        parent=bool(root and o in root.children_recursive),
        triangles=len(data.loop_triangles),
        digest=hashlib.sha256(v.round(5).tobytes()).hexdigest(),
    )


def maxdiff(o, base):
    a = vertices(o)
    return (
        float(np.linalg.norm(a - base, axis=1).max()) if a.shape == base.shape else 1e5
    )


def surface_change(before, after):
    """Symmetric distance to triangles, independent of vertex order or count."""

    def one_way(v, other):
        xyz, faces = other
        tree = BVHTree.FromPolygons(xyz.tolist(), faces.tolist(), all_triangles=True)
        return np.array([tree.find_nearest(p)[3] for p in v])

    return np.concatenate((one_way(before[0], after), one_way(after[0], before)))


def expressions():
    if not keys or "body" not in roles:
        return {}
    neutral = geometry([head])
    base = neutral[0]
    unstable = any(
        m.show_viewport and m.type in {"DECIMATE", "REMESH", "BOOLEAN", "NODES", "WELD"}
        for m in head.modifiers
    )
    body = roles["body"]
    torso = vertices(body)
    result = {}
    for name in ("blink", "smile", "mouth_a"):
        key = keys.key_blocks.get(name)
        if not key:
            continue
        start = key.value
        key.value = 1
        b.context.view_layer.update()
        current = geometry([head])
        surface_peak = None
        if unstable or len(current[0]) != len(base):
            # Use source correspondence for localization. Confirm that the effect
            # survives evaluated topology, including a decimation after skinning.
            source = np.array([head.matrix_world @ v.co for v in key.relative_key.data])
            delta = np.array([head.matrix_world @ v.co for v in key.data]) - source
            distances = surface_change(neutral, current)
            active = source[np.linalg.norm(delta, axis=1) > 0.0005]
            fraction = max(
                len(active) / len(source), float(np.mean(distances > 0.0005))
            )
            # A nearest-surface distance cannot measure tangential motion.
            # Measure the same full displacement vector, at corresponding vertices
            # before reindexing, while rejecting ineffectual or masked keys.
            surface_peak = float(distances.max())
            peak = (
                float(np.linalg.norm(delta, axis=1).max())
                if surface_peak > 1e-6 and not key.mute
                else 0
            )
        else:
            delta = current[0] - base
            moved = np.linalg.norm(delta, axis=1)
            active = base[moved > 0.0005]
            fraction = len(active) / len(base)
            peak = float(moved.max())
        result[name] = dict(
            neutral=abs(start) < 1e-5,
            peak=peak,
            surface_peak=surface_peak,
            count=len(active),
            fraction=fraction,
            location=active.mean(0).tolist() if len(active) else None,
            body=maxdiff(body, torso),
            signature=hashlib.sha256(delta.round(5).tobytes()).hexdigest(),
        )
        key.value = start
        b.context.view_layer.update()
    return result


def overlap(a, c):
    def bvh(o):
        v, f = geometry([o])
        return BVHTree.FromPolygons(v.tolist(), f.tolist(), all_triangles=True), len(f)

    m, n = bvh(a)
    k, _ = bvh(c)
    pairs = m.overlap(k)
    return len({x for x, _ in pairs}) / n


def skeleton():
    if not rig:
        return {}
    deform = [p for p in rig.pose.bones if p.bone.use_deform]
    bones = {canon(p.name): p for p in deform}
    if len(bones) != len(deform):
        return {}
    rest = {
        k: np.array(rig.matrix_world @ v.bone.matrix_local).tolist()
        for k, v in bones.items()
    }
    parents = {k: [canon(a.name) for a in v.parent_recursive] for k, v in bones.items()}
    result = dict(
        rest=rest,
        parents=parents,
        count=len(rig.data.bones),
        neutral=all(identity(p.matrix_basis) for p in bones.values()),
    )
    if glb:
        return result
    deforms = {}
    result["stretch"] = {}
    for name in ("head", "upper_arm_l", "upper_arm_r", "upper_leg_l", "upper_leg_r"):
        p = bones.get(name)
        o = roles.get("head" if name == "head" else "body")
        if not p or not o:
            continue
        before = vertices(o)
        basis = p.matrix_basis.copy()
        p.matrix_basis = basis @ Matrix.Rotation(0.18, 4, "X")
        b.context.view_layer.update()
        after = vertices(o)
        if len(before) != len(after):
            result["torn"] = True
            d = np.zeros(1)
        else:
            d = np.linalg.norm(after - before, axis=1)
        if len(before) == len(after) == len(o.data.vertices):
            edges = np.array([e.vertices[:] for e in o.data.edges])

            def lengths(v):
                return np.linalg.norm(v[edges[:, 0]] - v[edges[:, 1]], axis=1)

            extension = lengths(after) - lengths(before) if len(edges) else np.zeros(1)
            result["stretch"][name] = [
                int((extension > 0.04).sum()),
                float(extension.max()),
            ]
            if extension.max() > 0.04:
                result["torn"] = True
        deforms[name] = [int((d > 0.001).sum()), float(d.max())]
        p.matrix_basis = basis
        b.context.view_layer.update()
    result["deforms"] = deforms
    if (
        "POSE_SHOWCASE" in b.data.actions
        and {"head", "hand_r", "lower_arm_r"} <= bones.keys()
    ):

        def point(n):
            return rig.matrix_world @ bones[n].head

        start = point("hand_r").z
        rig.animation_data_create().action = b.data.actions["POSE_SHOWCASE"]
        if keys and "POSE_SHOWCASE_face" in b.data.actions:
            keys.animation_data_create().action = b.data.actions["POSE_SHOWCASE_face"]
        scene.frame_set(1)
        smile = keys.key_blocks.get("smile") if keys else None
        p = bones["head"]
        hand = point("hand_r")
        arm_clear = True
        body = roles.get("body")
        if body and len(body.data.vertices) == len(vertices(body)):
            arm_groups = {
                g.index
                for g in body.vertex_groups
                if canon(g.name).startswith(("lower_arm_", "hand_"))
            }
            points = vertices(body)
            for vertex in body.data.vertices:
                if any(g.group in arm_groups and g.weight > 0.5 for g in vertex.groups):
                    x, y, z = points[vertex.index]
                    if 0.76 < z < 1.22 and (x / 0.115) ** 2 + (y / 0.075) ** 2 < 1:
                        arm_clear = False
        result["pose"] = dict(
            rise=hand.z - start,
            above=hand.z - point("lower_arm_r").z,
            tilt=math.degrees(
                p.matrix.to_quaternion()
                .rotation_difference(p.bone.matrix_local.to_quaternion())
                .angle
            ),
            smile=smile.value if smile else 0,
            arm_clear=arm_clear
            and abs(hand.x) > 0.17
            and abs(point("lower_arm_r").x) > 0.145,
            hair_overlap=overlap(roles["hair"], head)
            if head and "hair" in roles
            else 1,
        )
    return result


if not meshes:
    raise ValueError("Empty")
v, f = geometry(meshes)
if len(f) > 500000 or not np.isfinite(v).all():
    raise ValueError("Invalid surface")
np.savez(out / "surface.npz", v=v, f=f)
height = float(np.ptp(v[:, 2]))
v[:, 2] -= v[:, 2].min()

cams = {c.name for o in objects if o.type == "CAMERA" for c in o.users_collection}
lights = {c.name for o in objects if o.type == "LIGHT" for c in o.users_collection}
shoe = roles.get("shoes")
soles = []
if shoe:
    points = vertices(shoe)
    soles = [
        float(p[:, 2].min())
        for p in (points[points[:, 0] < -0.01], points[points[:, 0] > 0.01])
        if len(p)
    ]
consistent = all(
    all(
        m.show_viewport == m.show_render
        and (m.type != "SUBSURF" or m.render_levels == m.levels)
        for m in o.modifiers
    )
    for o in meshes
)
result = dict(
    consistent=consistent,
    soles=soles,
    root=bool(root and root.type == "EMPTY" and identity(root.matrix_world)),
    count=len(meshes),
    triangles=len(f),
    height=height,
    roles={k: mesh(o) for k, o in roles.items()},
    packed=all(
        i.packed_file or i.source in ("GENERATED", "VIEWER") for i in b.data.images
    ),
    studio=bool(
        cams and lights and cams.isdisjoint(lights) and scene.render.engine == "CYCLES"
    ),
    actions=[a.name for a in b.data.actions],
    keys=expressions(),
    rig=skeleton(),
)
(out / "report.json").write_text(json.dumps(result, allow_nan=False))
