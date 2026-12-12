"""Check every frame of the optional Blender pose study. No scene writes."""

import itertools
import json
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree

root = bpy.data.objects["cat__root"]
rig = bpy.data.objects["cat__root__rig"]
rig.animation_data_create().action = bpy.data.actions["Listening • pose study"]
scene = bpy.context.scene
objects = {o.name.removeprefix("cat__root__"): o for o in root.children_recursive if o.type == "MESH"}
expected = {
    "bell / eyelet",
    "body / neck",
    "body / paw_bl",
    "body / paw_br",
    "body / paw_fl",
    "body / paw_fr",
    "body / tail",
    "collar / loop",
    "ear_l / head",
    "ear_r / head",
    "eye_l / head",
    "eye_r / head",
    "head / neck",
    "head / nose",
}
rest = {}
travel = {part: 0 for part in objects}
floor = float("inf")
strain = {part: 0 for part in objects}
frames = list(range(scene.frame_start, scene.frame_end + 1))
assert frames == list(range(1, 66))
for frame in frames:
    scene.frame_set(frame)
    deps = bpy.context.evaluated_depsgraph_get()
    trees = {}
    for part, obj in objects.items():
        current = obj.evaluated_get(deps)
        mesh = current.to_mesh()
        try:
            vertices = [current.matrix_world @ v.co for v in mesh.vertices]
            low = min(v.z for v in vertices)
            floor = min(floor, low)
            assert low >= -1e-6 and (not part.startswith("paw_") or abs(low) < 1e-6), (frame, part, low)
            if frame == 1:
                rest[part] = vertices
            old = rest[part]
            assert len(old) == len(vertices)
            displacement = max((v - r).length for v, r in zip(vertices, old))
            if frame == 65:
                assert displacement < 1e-6
            travel[part] = max(travel[part], displacement)
            for edge in mesh.edges:
                a, b = edge.vertices
                ratio = (vertices[a] - vertices[b]).length / (old[a] - old[b]).length
                strain[part] = max(strain[part], abs(1 - ratio))
            tris = [tuple(t.vertices) for t in mesh.loop_triangles]
            tree = BVHTree.FromPolygons(vertices, tris, all_triangles=True)
            trees[part] = tree
            for a, b in tree.overlap(tree):
                if a < b:
                    assert not set(tris[a]).isdisjoint(tris[b]), (frame, part, a, b)
        finally:
            current.to_mesh_clear()
    actual = {f"{a} / {b}" for a, b in itertools.combinations(sorted(trees), 2) if trees[a].overlap(trees[b])}
    assert actual == expected, (frame, actual ^ expected)
assert min(travel["tail"], travel["head"]) > 0.01
report = dict(
    frames=len(frames),
    action=rig.animation_data.action.name,
    intentional_joints=sorted(expected),
    unexpected_contact_changes=0,
    nonadjacent_self_intersections=0,
    minimum_z_mm=round(floor * 1000, 6),
    peak_vertex_motion_mm={k: round(v * 1000, 4) for k, v in travel.items()},
    peak_relative_edge_length_change={k: round(v, 6) for k, v in strain.items()},
    returned_to_neutral=True,
)
Path(sys.argv[sys.argv.index("--") + 1]).write_text(json.dumps(report, indent=2) + "\n")
