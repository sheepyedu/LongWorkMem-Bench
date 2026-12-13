"""Track intended toy assembly joints through every frame, in both file formats."""

import bpy
from itertools import combinations
import json
from mathutils.bvhtree import BVHTree
from pathlib import Path

# The collar has clearance around the neck. The bell hangs from its clasp.
JOINTS = {
    ("body", "head"),
    ("body", "tail"),
    ("head", "muzzle"),
    ("muzzle", "nose"),
    ("clasp", "collar"),
    ("bell", "clasp"),
    *(("body", "paw_" + tag) for tag in ("fl", "fr", "bl", "br")),
    *(("ear_" + side, "head") for side in ("l", "r")),
    *(("eye_" + side, "head") for side in ("l", "r")),
    *(("head", "whisker_" + side) for side in ("l", "r")),
}


def scan():
    objects = {
        o.name.split("__")[-1]: o
        for o in bpy.data.objects["cat__root"].children_recursive
        if o.type == "MESH"
    }
    assert set(objects) == {part for pair in JOINTS for part in pair}
    missing = {}
    unexpected = {}
    counts = {"/".join(pair): 0 for pair in sorted(JOINTS)}
    for frame in range(1, 98):
        bpy.context.scene.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        trees = {}
        for role, obj in objects.items():
            evaluated = obj.evaluated_get(deps)
            mesh = evaluated.data
            mesh.calc_loop_triangles()
            trees[role] = BVHTree.FromPolygons(
                [(evaluated.matrix_world @ v.co) * 1000 for v in mesh.vertices],
                [tuple(t.vertices) for t in mesh.loop_triangles],
                all_triangles=True,
            )
        for pair in combinations(sorted(trees), 2):
            a, b = pair
            hits = trees[a].overlap(trees[b])
            key = "/".join(pair)
            if hits and pair in JOINTS:
                counts[key] += 1
            elif hits:
                unexpected.setdefault(key, []).append(frame)
            elif pair in JOINTS:
                missing.setdefault(key, []).append(frame)
    return dict(
        frames=97,
        pairs_per_frame=len(objects) * (len(objects) - 1) // 2,
        frames_connected=counts,
        missing=missing,
        unexpected=unexpected,
    )


report = {"scene": scan()}
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath="/workspace/exports/cat.glb", disable_bone_shape=True)
report["glb"] = scan()
Path("/output/joints.json").write_text(json.dumps(report, indent=2) + "\n")
