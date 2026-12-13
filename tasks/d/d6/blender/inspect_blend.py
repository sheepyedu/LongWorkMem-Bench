"""Private, read-only observations. Run once per sealed file in a new Blender."""

import json
import sys
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, "/scripts")
from measure import digest, intersections, mesh_data, numbers, pbr

ROOT = "kiki__root"
STAND = ROOT + "__stand"
ACTIONS = ("POSE_NEUTRAL", "POSE_TAIL_SWEEP", "POSE_HERO")
job = json.loads(sys.argv[-1])
importing = "glb" in job
if importing:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(Path.cwd() / job["glb"]), import_pack_images=True)
scene = bpy.context.scene
objects = scene.objects
root = objects.get(ROOT)
rig = objects.get(ROOT + "__rig") or next((o for o in objects if o.type == "ARMATURE"), None)
if rig and rig.type != "ARMATURE":
    rig = None
# Blender creates a hidden icosphere for bone display even when it was
# absent from the GLB. Identify the importer helper by pointer, never by name.
helpers = {b.custom_shape for b in rig.pose.bones if b.custom_shape} if importing and rig else set()
meshes = [
    o
    for o in objects
    if o.type == "MESH"
    and o not in helpers
    and (importing or not root or o in root.children_recursive or o.name.startswith(ROOT + "__"))
]
graph = bpy.context.evaluated_depsgraph_get()
pointers = {}


def surfaces(obj, mesh, verts):
    used = defaultdict(list)
    for face in mesh.polygons:
        used[face.material_index].append(face)
    result = []
    for slot, faces in sorted(used.items()):
        material = obj.material_slots[slot].material if slot < len(obj.material_slots) else None
        values = pbr(material)
        if not values:
            result.append({})
            continue
        outputs = [
            n for n in material.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output
        ]
        shader = next((link.from_node for n in outputs for link in n.inputs["Surface"].links), None)
        direct = bool(
            shader
            and shader.type == "BSDF_PRINCIPLED"
            and not any(shader.inputs[k].is_linked for k in values)
        )
        indices = {i for face in faces for i in face.vertices}
        points = verts[list(indices)]
        result.append(
            dict(
                id=pointers.setdefault(material.as_pointer(), len(pointers)),
                name=material.name,
                direct=direct,
                values=values,
                faces=len(faces),
                surface=digest([face.index for face in faces]),
                low=numbers(points.min(axis=0)),
                high=numbers(points.max(axis=0)),
            )
        )
    return result


def outward(tris, vertices):
    parents = list(range(len(vertices)))

    def find(a):
        while a != parents[a]:
            parents[a] = parents[parents[a]]
            a = parents[a]
        return a

    for i, j, k in tris.tolist():
        parents[find(j)] = find(i)
        parents[find(k)] = find(i)
    p, q, r = vertices[tris].transpose(1, 0, 2)
    volumes = defaultdict(float)
    for t, v in zip(tris, np.einsum("ij,ij->i", p, np.cross(q, r)) / 6):
        volumes[find(t[0])] += float(v)
    return bool(
        volumes and min(volumes.values()) > 1e-12 and all(find(i) in volumes for i in range(len(vertices)))
    )


def binding(obj):
    if not rig or not obj.data.vertices:
        return []
    if obj.parent == rig and obj.parent_type == "BONE" and obj.parent_bone in rig.data.bones:
        return [obj.parent_bone]
    if not any(
        m.type == "ARMATURE"
        and m.object == rig
        and m.show_viewport
        and m.show_render
        and m.use_vertex_groups
        for m in obj.modifiers
    ):
        return []
    groups = {
        g.index: g.name
        for g in obj.vertex_groups
        if g.name in rig.data.bones and rig.data.bones[g.name].use_deform
    }
    used = set()
    for v in obj.data.vertices:
        valid = [groups[g.group] for g in v.groups if g.group in groups and g.weight > 0.00001]
        if not valid:
            return []
        used.update(valid)
    return sorted(used)


def inventory():
    parts, geometry = {}, {}
    for obj in meshes:
        stats, verts, tris = mesh_data(obj, graph)
        if not len(tris):
            parts[obj.name] = {}
            continue
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        mesh.calc_loop_triangles()
        area = 0.0
        uv = mesh.uv_layers.active
        if uv:
            for tri in mesh.loop_triangles:
                a, b, c = [uv.data[i].uv for i in tri.loops]
                area += abs((b - a).cross(c - a)) / 2
        parts[obj.name] = dict(
            bounds=stats["bounds"],
            volume=round(abs(stats["volume"] * evaluated.matrix_world.to_3x3().determinant()), 10),
            faces=len(mesh.polygons),
            triangles=len(tris),
            closed=not stats["nonmanifold"] and not stats["inconsistent"],
            outward=outward(tris, verts),
            components=stats["components"],
            uv_area=round(area, 8),
            geometry=digest([verts.round(5).tolist(), tris.tolist()]),
            visible=stats["rendered"],
            attached=bool(root and obj in root.children_recursive),
            scale=numbers(obj.scale),
            groups=binding(obj),
            materials=surfaces(evaluated, mesh, verts),
        )
        geometry[obj.name] = (verts, tris)
        evaluated.to_mesh_clear()
    return parts, geometry


def collisions(geometry):
    hits = {}
    for i, (name, first) in enumerate(geometry.items()):
        for other, second in list(geometry.items())[i + 1 :]:
            # Mated armour/skin, facial inserts and cuffs can share their sockets.
            roles = {x.removeprefix(ROOT + "__").split("_")[0] for x in (name, other)}
            socket = roles in (
                {"head", "ear"},
                {"head", "eye"},
                {"body", "shoe"},
                {"body", "sleeve"},
                {"body", "tunic"},
                {"body", "head"},
                {"body", "chest"},
                {"body", "arm"},
                {"arm", "sleeve"},
                {"tunic", "chest"},
            )
            data = intersections(first, second)
            overlap = data["intersection_volume_ratio"]
            if overlap > (0.75 if socket else 0.005):
                hits[name + " / " + other] = round(overlap, 6)
    return hits


def points():
    result = {}
    for obj in meshes:
        item = obj.evaluated_get(graph)
        m = item.to_mesh()
        result[obj.name] = np.array([list(item.matrix_world @ v.co) for v in m.vertices]).reshape(-1, 3)
        item.to_mesh_clear()
    return result


def movement(original, current):
    return {
        k: round(float(np.linalg.norm(v - original[k], axis=1).max()), 6)
        for k, v in current.items()
        if k in original and v.shape == original[k].shape and len(v)
    }


def rig_action(name):
    # glTF import appends the target name. Do not count a substring of a different clip.
    for candidate in (name, name + "_" + rig.name) if importing else (name,):
        action = bpy.data.actions.get(candidate)
        if action and any(f.data_path.startswith("pose.bones[") for f in action.fcurves):
            return action
    return None


def poses(geometry):
    if not rig:
        return {}
    data = rig.animation_data_create()
    data.use_nla = False
    data.action = None
    rig.data.pose_position = "POSE"
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    rest = points()
    result = {"saved": movement(rest, {k: g[0] for k, g in geometry.items()})}
    if not importing:
        # Test actual skin response independent of authored Actions. Rotate
        # one bone at a time so an empty group or disabled modifier cannot pass.
        result["drive"] = {}
        for key in ("tail_01", "tail_02", "tail_03", "tail_04", "ear_l", "ear_r"):
            b = rig.pose.bones.get(key)
            if b:
                b.matrix_basis = Matrix.Rotation(0.1, 4, "X")
                bpy.context.view_layer.update()
                result["drive"][key] = movement(rest, points())
                b.matrix_basis = Matrix.Identity(4)
    for name in ACTIONS:
        action = rig_action(name)
        if not action or not action.fcurves:
            continue
        for b in rig.pose.bones:
            b.matrix_basis = Matrix.Identity(4)
        data.action = action
        scene.frame_set(1)
        bpy.context.view_layer.update()
        now = points()
        state = {k: (now[k], t) for k, (v, t) in geometry.items() if now[k].shape == v.shape}
        result[name] = dict(
            motion=movement(rest, now),
            changes=[
                b.name
                for b in rig.pose.bones
                if any(
                    abs(x - y) > 1e-5
                    for row, ref in zip(b.matrix_basis, Matrix.Identity(4))
                    for x, y in zip(row, ref)
                )
            ],
            hits=collisions(state) if not importing else {},
            complete=len(state) == len(geometry),
            top={k: round(float(v[:, 2].max()), 6) for k, v in now.items() if len(v)},
        )
        data.action = None
    return result


if importing and rig:
    rig.animation_data_create().use_nla = False
    rig.animation_data.action = rig_action("POSE_NEUTRAL")
    scene.frame_set(1)
    bpy.context.view_layer.update()
parts, geometry = inventory()
bones = (
    {
        b.name: dict(
            parent=b.parent.name if b.parent else None,
            head=numbers(rig.matrix_world @ b.head_local),
            tail=numbers(rig.matrix_world @ b.tail_local),
            matrix=[numbers(row) for row in rig.matrix_world @ b.matrix_local],
        )
        for b in rig.data.bones
    }
    if rig
    else {}
)
studio = scene.render.engine == "CYCLES" and any(
    {"LIGHT", "CAMERA"} <= {o.type for o in c.all_objects if not o.hide_render}
    and not any(o in meshes and o.name != STAND for o in c.all_objects)
    for c in scene.collection.children_recursive
)
report = dict(
    names=sorted(objects.keys()),
    root=bool(root and root.type == "EMPTY"),
    parts=parts,
    bones=bones,
    studio=studio,
    rig=rig.name if rig else None,
    actions=sorted(bpy.data.actions.keys()),
    shapes=[
        o.name
        for o in meshes
        if o.data.shape_keys
        and any(
            any((a.co - b.co).length > 1e-6 for a, b in zip(o.data.vertices, key.data))
            for key in list(o.data.shape_keys.key_blocks)[1:]
        )
    ],
    hits=collisions(geometry) if not importing else {},
    packed=all(i.source not in ("FILE", "TILED") or i.packed_file for i in bpy.data.images),
    poses=poses(geometry),
)
Path("/output/report.json").write_text(json.dumps(report, allow_nan=False))
