"""Read-only Blender measurements for the editing desk."""

import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, "/scripts")
from measure import mesh_data, numbers, ray_probe

request = json.loads(sys.argv[-1])
tool, args = request["tool"], request["args"]
objects = bpy.context.scene.objects
if args.get("action"):
    rig = next(o for o in objects if o.type == "ARMATURE")
    rig.animation_data_create().action = bpy.data.actions[args["action"]]
    face = next(
        (
            a
            for a in bpy.data.actions
            if a.id_root == "KEY" and a.name.startswith(args["action"])
        ),
        None,
    )
    head = objects.get("yukino__root__head")
    if face and head and head.type == "MESH" and head.data.shape_keys:
        head.data.shape_keys.animation_data_create().action = face
    bpy.context.scene.frame_set(1)
graph = bpy.context.evaluated_depsgraph_get()
if tool == "get_scene_hierarchy":
    data = dict(
        actions=list(bpy.data.actions.keys()),
        keys={
            o.name: list(o.data.shape_keys.key_blocks.keys())
            for o in objects
            if o.type == "MESH" and o.data.shape_keys
        },
        objects=[
            dict(name=o.name, type=o.type, parent=o.parent.name if o.parent else None)
            for o in objects
        ],
    )
elif tool == "get_bounding_box":
    obj = objects[args["name"]].evaluated_get(graph)
    pts = [obj.matrix_world @ Vector(x) for x in obj.bound_box]
    data = dict(
        bounds=[numbers(fn(p[i] for p in pts) for i in range(3)) for fn in (min, max)]
    )
elif tool == "ray_probe":
    data = ray_probe(args["origin"], args["direction"], args.get("distance", 100))
else:
    parts = {}
    for obj in objects[args.get("root", "yukino__root")].children_recursive:
        if obj.type == "MESH":
            item = mesh_data(obj, graph)[0]
            mesh = obj.evaluated_get(graph).data
            mesh.calc_loop_triangles()
            if mesh.uv_layers.active:
                uv = np.asarray([p.uv[:] for p in mesh.uv_layers.active.data])
                areas = [
                    float(abs(np.cross(b - a, c - a)) * 0.5)
                    for a, b, c in (uv[list(t.loops)] for t in mesh.loop_triangles)
                ]
                item["uv_area"] = sum(areas)
                item["zero_uv_triangles"] = sum(x < 1e-13 for x in areas)
            for mat_name, values in zip(
                item.get("material_names", []), item.get("materials", [])
            ):
                mat = bpy.data.materials.get(mat_name)
                if mat and mat.use_nodes:
                    node = next(
                        (n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"),
                        None,
                    )
                    if node:
                        for name in (
                            "Specular IOR Level",
                            "Coat Weight",
                            "Transmission Weight",
                        ):
                            values[name] = round(node.inputs[name].default_value, 5)
            parts[obj.name] = {
                k: item.get(k)
                for k in (
                    "triangles",
                    "bounds",
                    "components",
                    "nonmanifold",
                    "inconsistent",
                    "uv",
                    "volume",
                    "uv_area",
                    "zero_uv_triangles",
                    "material_names",
                    "materials",
                )
            }
    data = dict(parts=parts, triangles=sum(p["triangles"] or 0 for p in parts.values()))
Path("/output/report.json").write_text(json.dumps(data, allow_nan=False))
