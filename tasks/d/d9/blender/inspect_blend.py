"""Measure only a newly opened blend or a clean GLB import."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, "/scripts")
from measure import mesh_data, intersections, digest, matrix, pbr

job = json.loads(sys.argv[-1])
glb = job.get("glb")
if glb:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath="/workspace/exports/redhood.glb")
scene = bpy.context.scene
frame = scene.frame_current
scene.frame_set(1)
graph = bpy.context.evaluated_depsgraph_get()
objects = scene.objects
root = objects.get("redhood__root")
rig = max((o for o in objects if o.type == "ARMATURE"), key=lambda o: len(o.data.bones), default=None)
bones = list(rig.data.bones) if rig else []
parts, keys, weighted, geo = {}, set(), set(), {}
for obj in objects:
    if (
        obj.type != "MESH"
        or glb
        and rig
        and any(b.custom_shape == obj for b in rig.pose.bones)
        or not glb
        and (not root or obj not in root.children_recursive)
    ):
        continue
    part, verts, tris = mesh_data(obj, graph)
    if not len(tris):
        continue
    geo[obj.name] = (verts, tris)
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    part["faces"] = len(mesh.polygons)
    part["editable"] = bool(obj.data.polygons and not obj.library)
    part["mats"] = []
    for i, slot in enumerate(evaluated.material_slots):
        faces = [p for p in mesh.polygons if p.material_index == i]
        if not faces or not slot.material:
            continue
        mat = pbr(slot.material)
        centers = np.array([list(evaluated.matrix_world @ f.center) for f in faces])
        part["mats"].append(
            dict(
                name=slot.material.name,
                rgb=mat.get("Base Color", [])[:3],
                metal=mat.get("Metallic", 0),
                area=sum(p.area for p in faces),
                low=centers.min(axis=0).tolist(),
                high=centers.max(axis=0).tolist(),
            )
        )
    evaluated.to_mesh_clear()
    part["bound"] = False
    part["weights"] = []
    if rig and any(m.type == "ARMATURE" and m.object == rig and m.show_viewport for m in obj.modifiers):
        active = {
            obj.vertex_groups[g.group].name for v in obj.data.vertices for g in v.groups if g.weight > 0.001
        }
        assigned = active.intersection(b.name for b in bones if b.use_deform)
        weighted.update(assigned)
        part["weights"] = sorted(assigned)
        part["bound"] = bool(assigned)
    if obj.data.shape_keys:
        blocks = obj.data.shape_keys.key_blocks
        for k in list(blocks)[1:]:
            if any((a.co - b.co).length > 0.00001 for a, b in zip(k.data, blocks[0].data)):
                keys.add(k.name)
    parts[obj.name] = part

studio = any(
    {"CAMERA", "LIGHT"} <= {o.type for o in c.objects if not o.hide_render}
    and not any(o.type == "MESH" for o in c.objects)
    for c in scene.collection.children_recursive
)
rest = digest([[b.name, matrix(b.matrix_local), list(b.tail_local)] for b in bones])
active = rig.animation_data.action if rig and rig.animation_data else None
actions = [a.name for a in bpy.data.actions if a.fcurves and a.frame_range[1] > a.frame_range[0]]
motion, collisions, contacts = {}, [], {}
if rig and actions and not glb:
    scene.frame_set(24)
    posed = {}
    for name, (v, t) in geo.items():
        _, after, tri = mesh_data(objects[name], graph)
        posed[name] = (after, tri)
        if len(after) == len(v):
            motion[name] = float(np.linalg.norm(after - v, axis=1).max())
    body = posed.get("redhood__root__body")
    if body:
        for key, side in [("basket", 1), ("cloak", -1)]:
            item = posed.get("redhood__root__" + key)
            if item:
                from mathutils.kdtree import KDTree

                tree = KDTree(len(item[0]))
                for j, v in enumerate(item[0]):
                    tree.insert(v, j)
                tree.balance()
                contacts[key] = min(
                    (
                        tree.find(v)[2]
                        for v in body[0]
                        if v[0] * side > 0.09 and (key == "basket" or v[2] > 1.17)
                    ),
                    default=100.0,
                )
    for a, b in [
        ("basket", "dress"),
        ("basket", "cloak"),
        ("basket", "apron"),
        ("braid_l", "basket"),
        ("boot_l", "boot_r"),
        ("apron", "cloak"),
        ("basket", "head"),
    ]:
        left, right = "redhood__root__" + a, "redhood__root__" + b
        if (
            left in posed
            and right in posed
            and intersections(posed[left], posed[right])["penetrating_ratio"] > 0
        ):
            collisions.append([a, b])
report = dict(
    parts=parts,
    bones=[b.name for b in bones],
    rest=rest,
    weighted=sorted(weighted),
    keys=sorted(keys),
    actions=actions,
    active=active.name if active else None,
    motion=motion,
    collisions=collisions,
    contacts=contacts,
    neutral=frame == 1,
    studio=studio and scene.render.engine == "CYCLES",
)
Path("/output/report.json").write_text(json.dumps(report, allow_nan=False))
