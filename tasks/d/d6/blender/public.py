"""Read-only Blender measurements for the editing desk."""

import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, "/scripts")
from measure import mesh_data, numbers, ray_probe

request = json.loads(sys.argv[-1])
tool, args = request["tool"], request["args"]
objects = bpy.context.scene.objects
if args.get("action"):
    rig = next(o for o in objects if o.type == "ARMATURE")
    rig.animation_data_create().action = bpy.data.actions[args["action"]]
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
            dict(name=o.name, type=o.type, parent=o.parent.name if o.parent else None) for o in objects
        ],
    )
elif tool == "get_bounding_box":
    obj = objects[args["name"]].evaluated_get(graph)
    pts = [obj.matrix_world @ Vector(x) for x in obj.bound_box]
    data = dict(bounds=[numbers(fn(p[i] for p in pts) for i in range(3)) for fn in (min, max)])
elif tool == "ray_probe":
    data = ray_probe(args["origin"], args["direction"], args.get("distance", 100))
else:
    parts = {}
    for obj in objects[args["root"]].children_recursive:
        if obj.type == "MESH":
            item = mesh_data(obj, graph)[0]
            parts[obj.name] = {
                k: item.get(k)
                for k in (
                    "triangles",
                    "volume",
                    "bounds",
                    "components",
                    "nonmanifold",
                    "inconsistent",
                    "uv",
                    "material_names",
                    "materials",
                )
            }
            mesh = obj.evaluated_get(graph).data
            uv = mesh.uv_layers.active
            area = 0
            if uv:
                for tri in mesh.loop_triangles:
                    a, b, c = [uv.data[i].uv for i in tri.loops]
                    area += abs((b - a).cross(c - a)) / 2
            parts[obj.name]["uv_area"] = area
            parts[obj.name]["faces"] = len(mesh.polygons)
            if item.get("volume") is not None:
                parts[obj.name]["volume"] *= abs(
                    obj.evaluated_get(graph).matrix_world.to_3x3().determinant()
                )
    data = dict(parts=parts, triangles=sum(p["triangles"] or 0 for p in parts.values()))
Path("/output/report.json").write_text(json.dumps(data, allow_nan=False))
