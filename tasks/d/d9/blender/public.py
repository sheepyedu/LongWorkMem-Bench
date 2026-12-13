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
graph = bpy.context.evaluated_depsgraph_get()
if tool == "get_scene_hierarchy":
    data = dict(
        objects=[dict(name=o.name, type=o.type, parent=o.parent.name if o.parent else None) for o in objects]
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
                    "bounds",
                    "components",
                    "nonmanifold",
                    "inconsistent",
                    "uv",
                    "material_names",
                    "materials",
                )
            }
    data = dict(parts=parts, triangles=sum(p["triangles"] or 0 for p in parts.values()))
Path("/output/report.json").write_text(json.dumps(data, allow_nan=False))
