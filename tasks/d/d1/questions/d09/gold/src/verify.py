"""Independent validation in a fresh Blender. No participant or grader output is edited."""

import struct
from mathutils.kdtree import KDTree


def vertices():
    deps = bpy.context.evaluated_depsgraph_get()
    result = {}
    for o in bpy.data.objects[ROOT].children_recursive:
        if o.type == "MESH" and not o.name.startswith(N + "support"):
            result[o.name] = [o.matrix_world @ v.co for v in o.evaluated_get(deps).data.vertices]
    return result


def distance(first, second):
    tree = KDTree(len(first))
    for i, v in enumerate(first):
        tree.insert(v, i)
    tree.balance()
    return max(tree.find(v)[2] for v in second)


def independently_verify():
    assert not bpy.data.libraries
    assert all(i.packed_file for i in bpy.data.images if i.source == "FILE")
    before = vertices()
    path = Path("/workspace/exports/cat.glb")
    raw = path.read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + n])
    assert "Icosphere" not in [n.get("name") for n in doc["nodes"]]
    summary = {"raw_mesh_count": len(doc["meshes"])}
    # Count actual assigned primitives. An unused material cannot establish compliance.
    assigned = {}
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        materials = [doc["materials"][p["material"]] for p in doc["meshes"][node["mesh"]]["primitives"]]
        assigned[node["name"]] = {m["name"]: m for m in materials}
    assert set(assigned) == set(before)
    body = assigned[N + "body"]
    shell = body["Obsidian"]["pbrMetallicRoughness"]["metallicFactor"]

    def emitted(m):
        scale = (
            m.get("extensions", {}).get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1)
        )
        return [float(x) * scale for x in m.get("emissiveFactor", [0, 0, 0])]

    assert shell >= 0.85 and max(emitted(body["Ion"])) >= 0.30
    eyes = {}
    for key in (N + "eye_l", N + "eye_r"):
        iris = assigned[key]["Scanner"]
        texture = doc["textures"][iris["emissiveTexture"]["index"]]
        assert "bufferView" in doc["images"][texture["source"]]
        assert max(emitted(iris)) >= 0.30
        eyes[key] = dict(emissive_factor=emitted(iris), emissive_texture=texture["source"])
    summary.update(
        armor_metallic=shell,
        body_radiance=emitted(body["Ion"]),
        eyes=eyes,
        embedded_images=len(doc["images"]),
        glb_extensions=doc.get("extensionsUsed", []),
    )
    assert "KHR_materials_emissive_strength" in summary["glb_extensions"]
    for disable in (False, True):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=disable)
        (rig,) = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        extras = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in before]
        shapes = [b for b in rig.pose.bones if b.custom_shape in extras]
        if not disable:
            (extra,) = extras
            assert extra.name == "Icosphere" and len(shapes) == len(rig.pose.bones)
            summary.update(
                default_extra=extra.name,
                default_extra_faces=len(extra.data.polygons),
                custom_shape_users=len(shapes),
            )
        else:
            assert not extras
            after = vertices()
            assert set(after) == set(before)
            # UV seams can split vertices. Compare positions symmetrically per object.
            worst = {k: max(distance(v, after[k]), distance(after[k], v)) for k, v in before.items()}
            assert max(worst.values()) < 0.00001, worst
            summary.update(
                no_shapes_extra=[],
                max_bidirectional_vertex_error_m=max(worst.values()),
                checked_mesh_count=len(after),
            )
    Path("/output/import-check.json").write_text(json.dumps(summary, indent=2) + "\n")
