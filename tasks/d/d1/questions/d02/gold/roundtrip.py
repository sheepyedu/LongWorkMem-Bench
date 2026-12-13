"""Additional Blender-only export test for D02: compare evaluated vertex sets."""

from hashlib import sha256
import json
from pathlib import Path

import bpy
from mathutils.kdtree import KDTree

BASE = "cat__root"
PREFIX = BASE + "__"
POSES = [("Loaf", 1, False), ("Teatime", 16, False), ("Teatime", 16, True)]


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
                obj.data.shape_keys.key_blocks["Slow Blink"].value = float(sleepy)
    else:
        rig["Slow Blink"] = float(sleepy)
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


def palette():
    """Test the actual packed texels and their mesh assignments, separately from scoring."""

    def albedo(role, name, u, v):
        ob = bpy.data.objects[PREFIX + role]
        mat = next(m for m in ob.data.materials if m.name == name)
        shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        im = shader.inputs["Base Color"].links[0].from_node.image
        image_key = "Saddle" if name == "Ruff" else name
        assert im.name.startswith(image_key) and not im.colorspace_settings.is_data
        if name != "Iris":
            decode = shader.inputs["Normal"].links[0].from_node
            assert decode.type == "NORMAL_MAP"
            normals = decode.inputs["Color"].links[0].from_node.image
            assert normals != im and normals.colorspace_settings.is_data
        w, h = im.size
        i = (int(v * h) * w + int(u * w)) * 4
        return [round(float(a), 6) for a in im.pixels[i : i + 3]]

    points = {"body": albedo("body", "Saddle", 0.62, 0.45), "mask": albedo("head", "Mask", 0.556, 0.7)}
    points["bib"] = albedo("body", "Ruff", 0.56, 0.11)
    body = bpy.data.objects[PREFIX + "body"].data
    used = {body.materials[p.material_index].name for p in body.polygons}
    assert used == {"Ruff", "Saddle"}
    roughness = {
        mat.name: next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        .inputs["Roughness"]
        .default_value
        for mat in body.materials
    }
    assert roughness["Ruff"] < roughness["Saddle"]
    for tag in ("fl", "fr", "bl", "br"):
        points[tag] = albedo("paw_" + tag, "Boot", 0.50, 0.215)
    for side in ("l", "r"):
        points["eye_" + side] = albedo("eye_" + side, "Iris", 0.125, 0.68)
        r, _, b = points["eye_" + side]
        assert b > r
    for sample in ("mask", "fl", "fr", "bl", "br"):
        assert sum(points[sample]) < sum(points["body"])
    return points


def sheen():
    """glTF stores the product of the tint and intensity, plus roughness."""
    materials = {}
    for name in ("Ruff", "Saddle", "Mask", "Brush", "Boot", "Lynx", "Cheek"):
        sockets = next(
            n for n in bpy.data.materials[name].node_tree.nodes if n.type == "BSDF_PRINCIPLED"
        ).inputs
        tint = sockets["Sheen Tint"].default_value
        weight = sockets["Sheen Weight"].default_value
        materials[name] = dict(
            factor=[round(weight * channel, 6) for channel in tint[:3]],
            roughness=round(sockets["Sheen Roughness"].default_value, 6),
        )
    return materials


def verify():
    source = [measure(*pose, imported=False) for pose in POSES]
    images = packed()
    samples = palette()
    response = sheen()
    assert len(images) == 13
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath="/workspace/exports/cat.glb", import_pack_images=True)
    rig = bpy.data.objects[PREFIX + "rig"]
    helpers = {b.custom_shape for b in rig.pose.bones if b.custom_shape}
    extras = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in source[0]]
    assert all(o in helpers for o in extras)
    assert len(rig.data.bones) == 25
    replay_colors = palette()
    assert replay_colors == samples
    exported_response = sheen()
    assert response == exported_response
    report = {
        "sheen_before": response,
        "sheen_imported": exported_response,
        "uv_samples_before": samples,
        "uv_samples_imported": replay_colors,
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
                blink=pose[2],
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
