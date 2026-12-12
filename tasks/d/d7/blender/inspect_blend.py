"""Private measurement process. No decisions or point weights enter the desk."""

import json
from pathlib import Path
import sys
import re

import bpy
import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, "/scripts")
from measure import digest, intersections, matrix, mesh_data, numbers

ROOT = "yukino__root"
POSE = "POSE_CURTSY"


def visible(obj):
    return (
        not obj.hide_render
        and obj.visible_get()
        and any(not c.hide_render for c in obj.users_collection)
    )


def topology(mesh, transform):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.transform(transform)
        bm.normal_update()
        if (
            not bm.faces
            or any(not v.is_manifold for v in bm.verts)
            or any(not e.is_contiguous for e in bm.edges)
        ):
            return False
        # Test signed volume component by component. A large shell must not mask an inverted one.
        remaining = set(bm.faces)
        while remaining:
            stack = [remaining.pop()]
            vol = 0.0
            origin = stack[0].verts[0].co.copy()
            while stack:
                face = stack.pop()
                area = face.calc_area()
                if area <= 0:
                    return False
                vol += area * face.normal.dot(face.calc_center_median() - origin)
                for edge in face.edges:
                    for neighbor in edge.link_faces:
                        if neighbor in remaining:
                            remaining.remove(neighbor)
                            stack.append(neighbor)
            if vol <= 0:
                return False
        return True
    finally:
        bm.free()


def shader(mat):
    if not mat or not mat.use_nodes:
        return {}
    output = mat.node_tree.get_output_node("CYCLES")
    links = output.inputs["Surface"].links if output else []
    if not links or links[0].from_node.type != "BSDF_PRINCIPLED":
        return {}
    sockets = links[0].from_node.inputs
    names = (
        "Base Color",
        "Roughness",
        "Metallic",
        "Specular IOR Level",
        "Coat Weight",
        "Transmission Weight",
        "Alpha",
    )
    return {
        k: (
            numbers(sockets[k].default_value)[:3]
            if k == "Base Color"
            else round(sockets[k].default_value, 6)
        )
        for k in names
        if not sockets[k].is_linked
    }


def ramp_samples(mat, mesh, slot, total):
    """Sample a connected vertical ColorRamp on assigned faces in object space."""

    def source(socket):
        if len(socket.links) != 1:
            return None
        link = socket.links[0]
        if not link.is_valid or link.is_muted or link.from_node.mute:
            return None
        return link.from_socket

    output = mat.node_tree.get_output_node("CYCLES")
    bsdf = source(output.inputs["Surface"]) if output else None
    if not bsdf or bsdf.node.type != "BSDF_PRINCIPLED":
        return []
    ramp = source(bsdf.node.inputs["Base Color"])
    if not ramp or ramp.node.type != "VALTORGB" or ramp.name != "Color":
        return []
    factor = source(ramp.node.inputs["Fac"])
    lo, hi, start, end, clamp = 0.0, 1.0, 0.0, 1.0, False
    if factor and factor.node.type == "MAP_RANGE":
        node = factor.node
        limits = [node.inputs[k] for k in ("From Min", "From Max", "To Min", "To Max")]
        if (
            node.data_type != "FLOAT"
            or node.interpolation_type != "LINEAR"
            or any(s.is_linked for s in limits)
        ):
            return []
        lo, hi, start, end = [s.default_value for s in limits]
        clamp = node.clamp
        factor = source(node.inputs["Value"])
    if lo == hi or not factor or factor.node.type != "SEPXYZ" or factor.name != "Z":
        return []
    coords = source(factor.node.inputs["Vector"])
    if (
        not coords
        or coords.node.type != "TEX_COORD"
        or coords.name != "Object"
        or coords.node.object is not None
        or coords.node.from_instancer
    ):
        return []
    colors = {}
    for face in mesh.polygons:
        if face.material_index != slot or face.area <= 0:
            continue
        t = (face.center.z - lo) / (hi - lo)
        if clamp:
            t = min(1.0, max(t, 0.0))
        color = ramp.node.color_ramp.evaluate(start + (end - start) * t)
        rgb = tuple(numbers(color)[:3])
        colors[rgb] = colors.get(rgb, 0.0) + face.area / max(1.0e-12, total)
    return [[c, round(area, 8)] for c, area in sorted(colors.items())]


def uv_valid(mesh):
    uv = mesh.uv_layers.active
    if not uv:
        return False
    mesh.calc_loop_triangles()
    pts = np.asarray([p.uv[:] for p in uv.data])
    ix = np.asarray([t.loops[:] for t in mesh.loop_triangles if t.area > 1e-12])
    if not len(ix) or not np.isfinite(pts).all():
        return False
    a, b, c = pts[ix].transpose(1, 0, 2)
    return bool((np.abs(np.cross(b - a, c - a)) > 1e-13).all())


def radial(vertices, triangles):
    # Intersect each XY ray with the projected edges, including separate petal tips.
    xy = vertices[:, :2]
    xy = xy - (xy.min(0) + xy.max(0)) / 2
    edges = np.concatenate(
        [triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]
    )
    a, b = xy[np.unique(np.sort(edges, axis=1), axis=0)].transpose(1, 0, 2)
    radii = []
    for t in np.arange(180) * np.pi / 90:
        x, y = np.cos(t), np.sin(t)
        u, v = a[:, 0] * y - a[:, 1] * x, b[:, 0] * y - b[:, 1] * x
        mask = (u * v <= 0) & (np.abs(u - v) > 1e-10)
        pts = a[mask] + (b[mask] - a[mask]) * (u[mask] / (u[mask] - v[mask]))[:, None]
        radii.append(max(0, float((pts @ [x, y]).max(initial=0))))
    r = np.asarray(radii)
    r = sum(np.roll(r, i) for i in range(-2, 3)) / 5
    peaks = [
        i
        for i in range(len(r))
        if r[i] > r[i - 1]
        and r[i] >= r[(i + 1) % len(r)]
        and min(
            r[i] - min(r.take(range(i - 15, i), mode="wrap")),
            r[i] - min(r.take(range(i + 1, i + 16), mode="wrap")),
        )
        > 0.05 * r.max()
    ]
    return dict(
        profile=numbers(r),
        peaks=peaks,
        gaps=np.diff(peaks + [peaks[0] + 180]).tolist() if peaks else [],
    )


def ray_hits(vertices, triangles, origin, direction):
    tree = BVHTree.FromPolygons(
        vertices.tolist(), triangles.tolist(), all_triangles=True
    )
    return sum(
        tree.ray_cast(Vector(point), Vector(direction))[0] is not None
        for point in origin
    )


def profile(v, f):
    lo, hi = v.min(0), v.max(0)
    span = hi - lo
    # Require actual rear surface area below a lowered neckline, not two side strips.
    rear = v[
        (v[:, 1] > lo[1] + 0.68 * span[1])
        & (np.abs(v[:, 0] - (lo[0] + hi[0]) / 2) < 0.20 * span[0])
    ]
    z = rear[:, 2] if len(rear) else np.array([lo[2]])
    # Cast through the central rear panel only. A front wall must not fill a hole.
    faces = f[v[f, 1].mean(axis=1) > (lo[1] + hi[1]) / 2]
    hits = 0
    if len(faces) and np.ptp(z) > 0:
        rays = [
            ((lo[0] + hi[0]) / 2 + x * span[0], hi[1] + 0.01, z.min() + t * np.ptp(z))
            for x in (-0.09, 0, 0.09)
            for t in (0.25, 0.43, 0.60)
        ]
        hits = ray_hits(v, faces, rays, (0, -1, 0))
    return dict(
        rear_hits=hits,
        rear_span=round(float(np.ptp(z)), 6),
        dip=round(float(hi[2] - z.max()), 6),
    )


def mesh_record(o, graph, ids):
    item, v, f = mesh_data(o, graph)
    if not len(f):
        return {"empty": True}, None
    ev = o.evaluated_get(graph)
    mesh = ev.data
    mats = []
    total = sum(p.area for p in mesh.polygons)
    for k in sorted({p.material_index for p in mesh.polygons}):
        mat = ev.material_slots[k].material if k < len(ev.material_slots) else None
        mat = mat.original if mat else None
        if mat and k < len(o.material_slots) and o.material_slots[k].material == mat:
            share = sum(p.area for p in mesh.polygons if p.material_index == k) / max(
                total, 1.0e-12
            )
            mats.append(
                dict(
                    slot=k,
                    id=ids[mat.as_pointer()],
                    name=mat.name,
                    area=round(share, 6),
                    values=shader(mat),
                )
            )
            values = mats[-1]["values"]
            if (
                "Base Color" not in values
                and {"Metallic", "Roughness", "Alpha"} <= values.keys()
            ):
                samples = ramp_samples(mat, mesh, k, total)
                if samples:
                    mats[-1]["ramp"] = samples
    weights = [
        [
            (o.vertex_groups[g.group].name, round(g.weight, 5))
            for g in vert.groups
            if g.group < len(o.vertex_groups)
        ]
        for vert in o.data.vertices
    ]
    keep = {
        k: item[k]
        for k in (
            "triangles",
            "components",
            "signature",
            "bounds",
            "nonmanifold",
            "inconsistent",
        )
    }
    keep.update(
        solid=topology(mesh, ev.matrix_world),
        uv=uv_valid(mesh),
        visible=visible(o),
        materials=mats,
        geo=digest([v.round(5).tolist(), f.tolist()]),
        skin=digest(weights),
        mesh_id=o.data.name,
        volume=round(float(item["volume"]), 8),
    )
    if o.name == ROOT + "__bodice" or o.data.name in {"bodice", ROOT + "__bodice"}:
        # Match the signed panel even if metal edging has been joined to it.
        # Preserve face multiplicity and world geometry independently of index order.
        points = np.rint(v * 100000).astype(np.int64).tolist()
        keep["panel"] = [
            [digest(sorted(points[j] for j in face.vertices)), face.material_index]
            for face in mesh.polygons
        ]
    return keep, (v, f)


def keys_info(o):
    keys = o.data.shape_keys
    if not keys or len(keys.key_blocks) < 2:
        return {}

    def coords(k):
        return np.asarray([p.co[:] for p in k.data])

    base = coords(keys.key_blocks[0])
    result = {}
    for k in keys.key_blocks[1:]:
        delta = coords(k) - base
        changed = np.linalg.norm(delta, axis=1) > 1.0e-5
        result[k.name] = dict(
            hash=digest(delta.round(6).tolist()),
            fraction=round(float(changed.mean()), 6),
            value=round(k.value, 6),
        )
    return result


def vertices(o, graph):
    ev = o.evaluated_get(graph)
    return np.asarray([list(ev.matrix_world @ v.co) for v in ev.data.vertices])


def rig_info(rig, objs, graph):
    if not rig:
        return {}
    bones = rig.data.bones
    rest = {
        b.name: [
            b.parent.name if b.parent else None,
            matrix(rig.matrix_world @ b.matrix_local),
            numbers(b.tail_local),
        ]
        for b in bones
    }
    neutral = all(
        max(abs(v) for row in (b.matrix_basis - Matrix.Identity(4)) for v in row) < 1e-4
        for b in rig.pose.bones
    )
    skin = {}
    for role, o in objs.items():
        groups = {
            g.index: g.name
            for g in o.vertex_groups
            if g.name in bones and bones[g.name].use_deform
        }
        if any(
            m.type == "ARMATURE"
            and m.object == rig
            and m.show_viewport
            and m.show_render
            for m in o.modifiers
        ):
            influence = set()
            for v in o.data.vertices:
                used = [g for g in v.groups if g.group in groups and g.weight > 1.0e-5]
                if abs(sum(g.weight for g in used) - 1) > 0.015:
                    break
                influence.update(groups[g.group] for g in used)
            else:
                skin[role] = sorted(influence)
    moved = {}
    for role in ("head", "underskirt", "back_bow", "hair_bun_l", "hair_bun_r"):
        o = objs.get(role)
        for name in skin.get(role, []):
            b = rig.pose.bones[name]
            old = b.matrix_basis.copy()
            v = vertices(o, graph)
            try:
                b.matrix_basis = old @ Matrix.Rotation(0.16, 4, "X")
                bpy.context.view_layer.update()
                w = vertices(o, graph)
                if (
                    len(v)
                    and w.shape == v.shape
                    and np.max(np.linalg.norm(w - v, axis=1)) > 0.0005
                ):
                    ix = np.asarray(
                        [e.vertices[:] for e in o.evaluated_get(graph).data.edges]
                    )
                    if len(ix):

                        def length(a):
                            return np.linalg.norm(a[ix[:, 0]] - a[ix[:, 1]], axis=1)

                        if (
                            np.percentile(
                                np.abs(length(w) - length(v))
                                / np.maximum(0.0001, length(v)),
                                99,
                            )
                            < 0.6
                        ):
                            moved.setdefault(role, []).append(name)
            finally:
                b.matrix_basis = old
                bpy.context.view_layer.update()
    return dict(
        name=rig.name,
        rest=digest(rest),
        bones=sorted(rest),
        parented=sum(bool(b.parent) for b in bones),
        neutral=neutral,
        skin=skin,
        moved=moved,
    )


def inspect_pose(rig, objs, graph, imported):
    if not rig:
        return {}

    def match(a):
        return a.name == POSE or imported and POSE in a.name

    action = next(
        (a for a in bpy.data.actions if match(a) and a.id_root == "OBJECT"), None
    )
    if not action:
        return {}
    head = objs.get("head")
    keys = head.data.shape_keys if head else None
    face = next(
        (a for a in bpy.data.actions if a.name.startswith(POSE) and a.id_root == "KEY"),
        None,
    )
    rig.animation_data_create().action = None
    if keys:
        keys.animation_data_create().action = None
        for key in keys.key_blocks:
            key.value = 0
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    before = {k: vertices(o, graph) for k, o in objs.items()}
    rig.animation_data.action = action
    if face and keys:
        keys.animation_data.action = face
    bpy.context.scene.frame_set(int(action.frame_range[0]) if imported else 1)
    moved = {}
    for k, o in objs.items():
        w = vertices(o, graph)
        if w.shape == before[k].shape and len(w):
            delta = w - before[k]
            moved[k] = [
                round(float(np.linalg.norm(delta, axis=1).max()), 6),
                round(float(delta[:, 2].max()), 6),
            ]
    bend = [
        b.name
        for b in rig.pose.bones
        if b.matrix_basis.to_quaternion().angle > 0.015
        and re.search(r"shin|knee|calf|leg|thigh", b.name, re.I)
    ]
    smile = keys.key_blocks.get("smile") if keys else None
    # Evaluate a keyed smile from zero, independent of any static slider.
    driven = bool(smile and face)
    driven = driven and any(
        f.data_path == smile.path_from_id("value")
        and not f.mute
        and f.is_valid
        and (f.keyframe_points or f.sampled_points)
        for f in face.fcurves
    )
    sides = set()
    for name in bend:
        # Two rotations in one leg are not evidence for the other knee.
        bone = rig.data.bones[name]
        x = (bone.head_local.x + bone.tail_local.x) * 0.5
        if abs(x) > 1e-5:
            sides.add(1 if x > 0 else -1)
        elif re.search(r"(^|[._ -])(l|left)($|[._ -])", name, re.I):
            sides.add(1)
        elif re.search(r"(^|[._ -])(r|right)($|[._ -])", name, re.I):
            sides.add(-1)
    clear = False
    if "body" in objs and "underskirt" in objs:
        skirt = vertices(objs["underskirt"], graph)
        body = vertices(objs["body"], graph)
        mesh = objs["body"].evaluated_get(graph).data
        groups = objs["body"].vertex_groups

        # The commissioned body includes both arms and legs. Keep unlabelled
        # vertices, excluding only positive upper-limb assignments.
        def upper_limb(v):
            g = max(v.groups, key=lambda group: group.weight, default=None)
            if not g or g.group >= len(groups) or g.weight <= 0:
                return False
            return bool(
                re.search(
                    "arm|hand|finger|wrist|thumb|palm", groups[g.group].name, re.I
                )
            )

        mask = np.array([not upper_limb(v) for v in mesh.vertices], dtype=bool)
        others = [
            vertices(o, graph)
            for k, o in objs.items()
            if re.search("leg|thigh|calf|shin", k, re.I)
        ]
        legs = np.vstack([body[mask], *others])
        low, high = skirt[:, 2].min(), skirt[:, 2].max()
        clear = True
        for z in np.linspace(low + 0.02, high - 0.05, 10):
            ring = skirt[np.abs(skirt[:, 2] - z) < 0.075]
            leg = legs[(np.abs(legs[:, 2] - z) < 0.025) & (legs[:, 2] < 0.83)]
            if len(leg) and len(ring):
                clear &= bool(
                    np.all(leg[:, :2] >= ring[:, :2].min(0) - 0.004)
                    and np.all(leg[:, :2] <= ring[:, :2].max(0) + 0.004)
                )

        # Intersect actual posed leg triangles with the skirt below the hips.
        def surface(o):
            mesh = o.evaluated_get(graph).data
            mesh.calc_loop_triangles()
            return vertices(o, graph), np.array(
                [t.vertices[:] for t in mesh.loop_triangles], dtype=int
            )

        shell, fs = surface(objs["underskirt"])
        tree = BVHTree.FromPolygons(shell.tolist(), fs.tolist(), all_triangles=True)
        for k, o in objs.items():
            if k != "body" and not re.search("leg|thigh|calf|shin", k, re.I):
                continue
            v, f = surface(o)
            if k == "body" and len(f):
                f = f[mask[f].any(axis=1)]
            if not len(f):
                continue
            f = f[v[f, 2].max(axis=1) < min(0.83, high - 0.025)]
            if len(f):
                # A closed volume can include an end cap at the hem. Only side exits count.
                for i, j in tree.overlap(
                    BVHTree.FromPolygons(v.tolist(), f.tolist(), all_triangles=True)
                ):
                    a, b, c = shell[fs[i]]
                    normal = np.cross(b - a, c - a)
                    # A scalloped cap can have steep tangential normals.
                    # A side exit also needs a radial normal component.
                    radial_dir = (a + b + c)[:2] / 3 - (
                        shell[:, :2].max(0) + shell[:, :2].min(0)
                    ) / 2
                    if abs(normal[:2] @ radial_dir) > 0.3 * np.linalg.norm(
                        normal
                    ) * np.linalg.norm(radial_dir):
                        clear = False
                        break
    return dict(
        action=action.name,
        bend=sorted(bend),
        bend_sides=sorted(sides),
        face_driven=bool(driven),
        smile=round(smile.value, 6) if smile else 0,
        moved=moved,
        clear=clear,
        curves=len(action.fcurves),
    )


def import_names(file):
    """Resolve Blender's split of animated skin nodes by unique GLB mesh name."""
    import struct
    from collections import defaultdict

    with open(file, "rb") as stream:
        stream.seek(12)
        size = struct.unpack("<I", stream.read(4))[0]
        stream.read(4)
        doc = json.loads(stream.read(size))
    aliases = defaultdict(list)
    for node in doc["nodes"]:
        if "mesh" in node and "skin" in node:
            mesh = doc["meshes"][node["mesh"]]
            morph = "weights" in mesh or any(
                p.get("targets") for p in mesh.get("primitives", [])
            )
            if morph and mesh.get("name") and node.get("name"):
                aliases[mesh["name"]].append(node["name"])
    return {key: values[0] for key, values in aliases.items() if len(values) == 1}


def examine(imported, aliases):
    scene = bpy.context.scene
    rigs = [o for o in scene.objects if o.type == "ARMATURE"]
    rig = rigs[0] if len(rigs) == 1 else None
    if imported and rig:
        for owner in [rig, *bpy.data.shape_keys]:
            owner.animation_data_clear()
        for b in rig.pose.bones:
            b.matrix_basis = Matrix.Identity(4)
        for keys in bpy.data.shape_keys:
            for k in keys.key_blocks:
                k.value = 0
    graph = bpy.context.evaluated_depsgraph_get()
    root = scene.objects.get(ROOT)
    helpers = (
        {b.custom_shape for r in rigs for b in r.pose.bones} if imported else set()
    )
    objs = {}
    for o in scene.objects:
        if o.type != "MESH" or o in helpers:
            continue
        if (
            not imported
            and root
            and o not in root.children_recursive
            and not o.name.startswith(ROOT + "__")
            and not o.find_armature()
        ):
            continue
        name = o.name
        if imported and o.data.shape_keys and o.data.name in aliases:
            # Blender may reserve the node name on an Empty and suffix the
            # generated morph object. Only accept the exact verified mesh
            # name or its import-time numeric suffix, never a fuzzy match.
            if re.fullmatch(re.escape(o.data.name) + r"(?:\.[0-9]{3,})?", name):
                name = aliases[o.data.name]
        role = name.removeprefix(ROOT + "__")
        if role in objs:
            # A prefixed and a bare name may collide regardless of object order.
            role = "extra:" + o.name
            while role in objs:
                role = "extra:" + role
        objs[role] = o
    if len(objs) > 192 or sum(len(o.data.polygons) for o in objs.values()) > 120000:
        return {"error": "oversized"}
    ids = {
        m.as_pointer(): i
        for i, m in enumerate(sorted(bpy.data.materials, key=lambda m: m.name))
    }
    parts, geometry = {}, {}
    for k, o in sorted(objs.items()):
        parts[k], g = mesh_record(o, graph, ids)
        parts[k]["name"] = o.name
        if g:
            geometry[k] = g
    facts = {}
    if "overskirt" in geometry:
        facts["radial"] = radial(*geometry["overskirt"])
    if "underskirt" in geometry:
        v = geometry["underskirt"][0]
        mid = (v[:, 2].min() + v[:, 2].max()) / 2
        facts["flare"] = (
            round(
                float(
                    np.ptp(v[v[:, 2] <= mid, 0])
                    / max(np.ptp(v[v[:, 2] > mid, 0]), 0.001)
                ),
                5,
            )
            if np.ptp(v[:, 2])
            else 0
        )
    if "bodice" in geometry:
        facts["bodice"] = profile(*geometry["bodice"])
        if "cape" in geometry:
            facts["overlap"] = intersections(geometry["cape"], geometry["bodice"])
    cams = [o for o in scene.objects if o.type == "CAMERA"]
    lights = [
        o
        for o in scene.objects
        if o.type == "LIGHT" and visible(o) and o.data.energy > 0
    ]

    def collections(objs):
        return {c.name for o in objs for c in o.users_collection}

    studio = bool(
        scene.camera in cams
        and lights
        and collections(cams).isdisjoint(collections(lights))
        and scene.render.engine == "CYCLES"
    )
    packed = not bpy.data.libraries and all(
        img.packed_files
        or img.source not in ("FILE", "TILED", "SEQUENCE", "MOVIE")
        or not img.users
        for img in bpy.data.images
    )
    result = dict(
        parts=parts,
        root=bool(
            root
            and root.type == "EMPTY"
            and all(o in root.children_recursive for o in objs.values())
        ),
        studio=studio,
        unit=scene.unit_settings.scale_length,
        packed=packed,
        keys=keys_info(objs["head"]) if "head" in objs else {},
        names=sorted(o.name for o in scene.objects if o.type == "MESH"),
        **facts,
    )
    try:
        result["rig"] = rig_info(rig, objs, graph)
        result["pose"] = inspect_pose(rig, objs, graph, imported)
    except Exception as exc:
        result["rig_error"] = str(exc)[:180]
    return result


job = json.loads(sys.argv[-1])
try:
    aliases = {}
    if job.get("file"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        aliases = import_names("/workspace/" + job["file"])
        bpy.ops.import_scene.gltf(filepath="/workspace/" + job["file"])
    data = json.dumps(examine(bool(job.get("file")), aliases), allow_nan=False)
except Exception as exc:
    data = json.dumps({"error": type(exc).__name__ + ": " + str(exc)[:180]})
Path("/output/report.json").write_text(data)
