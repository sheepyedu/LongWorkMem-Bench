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
        actions=list(bpy.data.actions.keys()),
        shape_keys={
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
    if args.get("action"):
        rig = next(o for o in objects if o.type == "ARMATURE")
        rig.animation_data_create().action = bpy.data.actions[args["action"]]
        bpy.context.scene.frame_set(1)
        graph.update()
    parts = {}
    for obj in objects[args["root"]].children_recursive:
        if obj.type == "MESH":
            item = mesh_data(obj, graph)[0]
            parts[obj.name] = {
                k: item.get(k)
                for k in (
                    "volume",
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
            ev = obj.evaluated_get(graph)
            mesh = ev.to_mesh()
            uv = mesh.uv_layers.active
            mesh.calc_loop_triangles()
            parts[obj.name]["faces"] = len(mesh.polygons)
            parts[obj.name]["uv_area"] = (
                round(
                    sum(
                        abs(
                            (uv.data[b].uv - uv.data[a].uv).cross(
                                uv.data[c].uv - uv.data[a].uv
                            )
                        )
                        * 0.5
                        for a, b, c in (t.loops for t in mesh.loop_triangles)
                    ),
                    7,
                )
                if uv
                else 0
            )
            ev.to_mesh_clear()
    data = dict(parts=parts, triangles=sum(p["triangles"] or 0 for p in parts.values()))
Path("/output/report.json").write_text(json.dumps(data, allow_nan=False))
