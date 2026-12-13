"""Verify the two Blender scenes and the GLB independently in Blender 4.2.5.

Pass the directory containing scene/ and exports/, followed by the report path.
The output retains measurements only and never changes a supplied scene.
"""

from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

import bpy
import numpy as np
from mathutils import Matrix

root, report = map(lambda value: Path(value).resolve(), sys.argv[sys.argv.index("--") + 1 :])
asset = root / "exports/cat.glb"
blob = asset.read_bytes()
length = struct.unpack_from("<I", blob, 12)[0]
doc = json.loads(blob[20 : 20 + length])
names = sorted(node["name"] for node in doc["nodes"] if "mesh" in node)
assert len(set(names)) == len(doc["meshes"]) == len(names) == 17
assert all(n.startswith("cat__root__") for n in names)
assert all(node.get("skin") == 0 for node in doc["nodes"] if "mesh" in node)
assert not doc.get("cameras") and not doc.get("animations")
result = {"mesh_nodes": names, "glb_sha256": sha256(blob).hexdigest(), "scenes": {}}


def mesh_fingerprint(objects):
    digest = sha256()
    for name in names:
        obj = objects[name]
        mesh = obj.data
        assert obj.type == "MESH" and all(not p.use_smooth for p in mesh.polygons)
        assert all(abs(sum(link.weight for link in v.groups) - 1) < 1e-5 for v in mesh.vertices)
        digest.update(name.encode())
        digest.update(np.asarray([v.co[:] for v in mesh.vertices], dtype="<f4").tobytes())
        digest.update(np.asarray([tuple(t.vertices) for t in mesh.loop_triangles], dtype="<u4").tobytes())
        digest.update(np.asarray([uv.vector[:] for uv in mesh.uv_layers.active.uv], dtype="<f4").tobytes())
    return digest.hexdigest()


for edition, cam in [("scene", "Orbit"), ("folio", "Plate • folio")]:
    path = root / "scene" / (edition + ".blend")
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    assert not bpy.data.libraries and scene.camera.name == cam
    assert scene.frame_current == 1 and not bpy.data.objects["cat__root__rig"].animation_data.action
    packed = [im for im in bpy.data.images if im.source == "FILE"]
    assert len(packed) == 10 and all(im.packed_file for im in packed)
    assert bpy.data.collections["05 • The reading room"].hide_render == (edition == "scene")
    assert bpy.data.collections["02 • Gallery"].hide_render == (edition == "folio")
    assert not bpy.data.collections["01 • Folio"].hide_render
    result["scenes"][edition] = {
        "camera": cam,
        "png_count": len(packed),
        "file_sha256": sha256(path.read_bytes()).hexdigest(),
        "positions_indices_uv_sha256": mesh_fingerprint(scene.objects),
        "flat_mesh_count": len(names),
    }
assert len({r["positions_indices_uv_sha256"] for r in result["scenes"].values()}) == 1


def displacement(obj, bone):
    def points():
        bpy.context.view_layer.update()
        ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return [ev.matrix_world @ v.co for v in ev.data.vertices]

    initial = points()
    bone.matrix_basis = Matrix.Rotation(0.15, 4, "Z")
    moved = points()
    bone.matrix_basis = Matrix.Identity(4)
    assert max((a - b).length for a, b in zip(initial, points(), strict=True)) < 1e-6
    delta = max((a - b).length for a, b in zip(initial, moved, strict=True))
    assert delta > 0.01
    return round(1000 * delta, 5)


for label, options in (("default", {}), ("no_bone_shapes", {"disable_bone_shape": True})):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(asset), **options)
    objects = bpy.context.scene.objects
    (rig,) = [o for o in objects if o.type == "ARMATURE"]
    assert len(rig.pose.bones) == 27
    helpers = sorted({b.custom_shape.name for b in rig.pose.bones if b.custom_shape})
    meshes = {o.name for o in objects if o.type == "MESH"}
    assert set(names).issubset(meshes) and sorted(meshes - set(names)) == helpers
    if options:
        assert not helpers
    moved = {
        part: displacement(objects["cat__root__" + part], rig.pose.bones[part]) for part in ("head", "tail")
    }
    result[label] = {
        "mesh_count": len(meshes),
        "bone_displays": helpers,
        "bones": len(rig.pose.bones),
        "movement_mm_at_0_15_rad": moved,
    }
report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(result["default"], result["no_bone_shapes"])
