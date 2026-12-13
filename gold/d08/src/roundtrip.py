"""Map every split GLB vertex back to its source, then check the complete action."""

import bpy
from mathutils.kdtree import KDTree
import json
from pathlib import Path

ROOT = "cat__root"
frames = range(1, 98)


def meshes():
    scene = bpy.context.scene
    return {o.name: o for o in scene.objects[ROOT].children_recursive if o.type == "MESH"}


def sample():
    axis_score = 1.0
    floor_error = 0.0
    objects = meshes()
    expected = {key: [] for key in objects}
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        for name, o in objects.items():
            ev = o.evaluated_get(deps)
            positions = [ev.matrix_world @ v.co for v in ev.data.vertices]
            expected[name].append(positions)
            if name.endswith("__body"):
                ev.data.calc_loop_triangles()
                for t in ev.data.loop_triangles:
                    a, b, c = [positions[i] for i in t.vertices]
                    normal = (b - a).cross(c - a).normalized()
                    axis_score = min(axis_score, max(abs(q) for q in normal))
            if "__paw_" in name:
                floor_error = max(floor_error, abs(min(p.z for p in positions)))
    bpy.context.scene.frame_set(1)
    return expected, dict(min_axis_normal=axis_score, max_paw_height_error_mm=floor_error * 1000)


def triangles(o, source=None):
    mesh = o.data
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active.data
    signature = {}
    for tri in mesh.loop_triangles:
        ids = list(tri.vertices)
        if source is not None:
            ids = [source[i] for i in ids]
        # Canonical ordering permits a circular permutation but not a winding flip.
        offset = ids.index(min(ids))
        order = [(i + offset) % 3 for i in range(3)]
        key = (mesh.materials[tri.material_index].name, *[ids[i] for i in order])
        assert key not in signature
        signature[key] = [uv[tri.loops[i]].uv.copy() for i in order]
    return signature


def import_clean(disable):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath="/workspace/exports/cat.glb", disable_bone_shape=disable)
    rig = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    helper = {bone.custom_shape.name for bone in rig.pose.bones if bone.custom_shape}
    extra = {o.name for o in bpy.context.scene.objects if o.type == "MESH"} - meshes().keys()
    assert extra == helper
    if disable:
        assert not extra
    return sorted(extra)


expected, source_probe = sample()
original = {n: triangles(o) for n, o in meshes().items()}
# Compare patches at rest on the voxel lattice to catch coincident surfaces
# across individually valid objects, including unlit squares at leg joints.
planes = []
for name, signature in original.items():
    coords = expected[name][0]
    for _, i, j, k in signature:
        tri = [[round(1000 * x, 3) for x in coords[t]] for t in [i, j, k]]
        for axis in range(3):
            if len({p[axis] for p in tri}) == 1:
                planes.append([name, axis, tri[0][axis], [p[:axis] + p[axis + 1 :] for p in tri]])
                break
Path("/output/planes.json").write_text(json.dumps(planes))
with_helpers = import_clean(False)
without_helpers = import_clean(True)
received, glb_probe = sample()
assert expected.keys() == received.keys()
checks = {}
atlas = []
for name, timeline in expected.items():
    rest = timeline[0]
    index = KDTree(len(rest))
    for i, p in enumerate(rest):
        index.insert(p, i)
    index.balance()
    mapping = [index.find(p)[1] for p in received[name][0]]
    assert len(set(mapping)) == len(rest), name
    actual = triangles(meshes()[name], mapping)
    assert actual.keys() == original[name].keys(), name
    uvd = max((a - b).length for key in actual for a, b in zip(actual[key], original[name][key]))
    atlas.extend([[list(c) for c in tri] for tri in original[name].values()])
    delta = max(
        (p - timeline[f][mapping[i]]).length
        for f, vertices in enumerate(received[name])
        for i, p in enumerate(vertices)
    )
    checks[name] = dict(
        vertices=len(rest),
        reimported_vertices=len(mapping),
        triangles=len(actual),
        max_motion_error_mm=round(delta * 1000, 8),
        max_uv_delta=uvd,
    )
report = dict(
    frames=len(frames),
    roles=checks,
    scene=source_probe,
    glb=glb_probe,
    default_import_bone_widgets=with_helpers,
    imported_extras_without_widgets=without_helpers,
    matching_winding_materials_uv_indices=True,
)
Path("/output/motion.json").write_text(json.dumps(report, indent=2))
Path("/output/atlas.json").write_text(json.dumps(atlas))
