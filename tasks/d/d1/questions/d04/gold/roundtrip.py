"""Additional Blender-only export test for D04: compare evaluated vertex sets."""

from hashlib import sha256
import json
from pathlib import Path

import bpy
from mathutils.kdtree import KDTree

BASE = "cat__root"
PREFIX = BASE + "__"
POSES = [("Stretch", 1, False), ("Sun Salute", 16, False), ("Sun Salute", 16, True)]


def measure(action, frame, sleepy, *, imported):
    root = bpy.data.objects[BASE]
    rig = bpy.data.objects[PREFIX + "rig"]
    clip = next(a for a in bpy.data.actions if a.name.split("_", 1)[0] == action)
    rig.animation_data.action = clip
    scene = bpy.context.scene
    scene.frame_set(int(clip.frame_range[0]) + frame - 1)
    if imported:
        for obj in root.children_recursive:
            if obj.type == "MESH" and obj.data.shape_keys:
                obj.data.shape_keys.key_blocks["Catnap"].value = float(sleepy)
    else:
        rig["Catnap"] = float(sleepy)
        rig.update_tag()
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    clouds = {}
    for obj in root.children_recursive:
        if obj.type != "MESH":
            continue
        assert obj.data.uv_layers and all(m is not None for m in obj.data.materials)
        evaluated = obj.evaluated_get(graph)
        clouds[obj.name] = [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]
    return clouds


def distance(a, b):
    tree = KDTree(len(b))
    for i, point in enumerate(b):
        tree.insert(point, i)
    tree.balance()
    return max(tree.find(p)[2] for p in a)


def packed():
    return sorted(
        sha256(image.packed_file.data).hexdigest() for image in bpy.data.images if image.packed_file
    )


def verify():
    source = [measure(*pose, imported=False) for pose in POSES]
    images = packed()
    assert len(images) == 4
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath="/workspace/exports/cat.glb", import_pack_images=True)
    rig = bpy.data.objects[PREFIX + "rig"]
    helpers = {b.custom_shape for b in rig.pose.bones if b.custom_shape}
    extras = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in source[0]]
    assert all(o in helpers for o in extras)
    assert len(rig.data.bones) == 25
    report = {
        "importer_bone_helpers": sorted(o.name for o in extras),
        "texture_sha256": images,
        "texture_bytes_identical": images == packed(),
        "poses": [],
    }
    for pose, reference in zip(POSES, source, strict=True):
        gltf = measure(*pose, imported=True)
        assert gltf.keys() == reference.keys()
        errors = {
            name: max(distance(cloud, gltf[name]), distance(gltf[name], cloud))
            for name, cloud in reference.items()
        }
        report["poses"].append(
            dict(
                action=pose[0],
                frame=pose[1],
                catnap=pose[2],
                by_mesh_m=errors,
                max_vertex_distance_m=max(errors.values()),
            )
        )
    path = Path("/output/roundtrip.json")
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    assert all(entry["max_vertex_distance_m"] < 0.00001 for entry in report["poses"])
    assert report["texture_bytes_identical"]


if __name__ == "__main__":
    verify()
