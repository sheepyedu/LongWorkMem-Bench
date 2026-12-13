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


def negative_export():
    # Genuine platform geometry and an unrelated, user-created mesh called Icosphere.
    root = bpy.data.objects[ROOT]
    bpy.ops.object.select_all(action="DESELECT")
    for o in [root, *root.children_recursive]:
        o.select_set(True)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.04, location=(1, 0, 0.1))
    bpy.context.object.name = "Icosphere"
    for o in [root, *root.children_recursive]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.ops.export_scene.gltf(
        filepath="/output/cat.glb", export_format="GLB", use_selection=True, export_animations=False
    )
