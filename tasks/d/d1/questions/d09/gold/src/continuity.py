"""Audit every playback frame, per-material triangle count and UV island after reload."""

from collections import Counter
import json
import bpy
from mathutils.kdtree import KDTree
from mathutils import Vector

if __name__ != "__main__":
    from .rig import pieces
    from .sculpt import OUT


def positions():
    graph = bpy.context.evaluated_depsgraph_get()
    result = {}
    for ob in pieces():
        instance = ob.evaluated_get(graph)
        result[ob.name] = [(instance.matrix_world @ v.co) * 1000 for v in instance.data.vertices]
    return result


def channels():
    counts = Counter()
    uvs = {}
    for ob in pieces():
        mesh = ob.data
        mesh.calc_loop_triangles()
        for tri in mesh.loop_triangles:
            name = mesh.materials[mesh.polygons[tri.polygon_index].material_index].name
            pair = (ob.name, name)
            counts[pair] += 1
            for i in tri.loops:
                u, v = mesh.uv_layers.active.data[i].uv
                uvs.setdefault(pair, []).append(Vector((u, v, 0)))
    return counts, uvs


def worst_distance(left, right):
    assert left.keys() == right.keys()

    def directed(a, b):
        tree = KDTree(len(a))
        for i, v in enumerate(a):
            tree.insert(v, i)
        tree.balance()
        return max(tree.find(v)[2] for v in b)

    return max(max(directed(left[k], right[k]), directed(right[k], left[k])) for k in left)


def audit_frames():
    original, old_uvs = channels()
    poses = {}
    for i in range(1, 62):
        bpy.context.scene.frame_set(i)
        poses[i] = positions()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(OUT / "exports/cat.glb"), disable_bone_shape=True)
    imported, new_uvs = channels()
    assert original == imported
    uv = worst_distance(old_uvs, new_uvs)
    assert uv < 1e-5, uv
    errors = {}
    for i, expected in poses.items():
        bpy.context.scene.frame_set(i)
        errors[str(i)] = round(worst_distance(expected, positions()), 7)
    assert max(errors.values()) < 0.001, errors
    report = dict(
        pairs=len(original),
        materials=len({m for k, m in original}),
        triangles=sum(original.values()),
        uv_max=round(uv, 10),
        frame_max_mm=errors,
    )
    print("FRAMECHECK", json.dumps(report))
