"""Selection-only glTF handoff and an independent, clean-file round trip."""

import hashlib
import struct

GLB = Path("/workspace/exports/cat.glb")


def export_cat():
    root = bpy.data.objects[ROOT]
    selected = [root] + [o for o in root.children_recursive if not o.name.startswith(N + "support")]
    bpy.ops.object.select_all(action="DESELECT")
    for o in selected:
        o.select_set(True)
    bpy.context.view_layer.objects.active = root
    result = bpy.ops.export_scene.gltf(
        filepath=str(GLB),
        export_format="GLB",
        use_selection=True,
        export_animations=False,
        export_skins=True,
        export_texcoords=True,
    )
    assert result == {"FINISHED"}


def reopen():
    expected = {
        o.name
        for o in bpy.data.objects[ROOT].children_recursive
        if o.type == "MESH" and not o.name.startswith(N + "support")
    }
    joints = set(bpy.data.objects[N + "rig"].data.bones.keys())
    raw = GLB.read_bytes()
    magic, ver, size, length, kind = struct.unpack_from("<4sIII4s", raw)
    assert (magic, ver, size, kind) == (b"glTF", 2, len(raw), b"JSON")
    doc = json.loads(raw[20 : 20 + length])
    names = [n["name"] for n in doc["nodes"] if "mesh" in n]
    assert len(names) == len(expected) == len(doc["meshes"]) and set(names) == expected
    assert not any("support" in n.get("name", "") for n in doc["nodes"])
    assert not doc.get("cameras") and all("skin" in n for n in doc["nodes"] if "mesh" in n)
    assert all("bufferView" in i and "uri" not in i for i in doc["images"])
    assert not any("uri" in i for i in doc["buffers"])
    tris = 0
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            assert {"POSITION", "NORMAL", "TEXCOORD_0", "WEIGHTS_0", "JOINTS_0"} <= set(p["attributes"])
            assert p.get("mode", 4) == 4 and "material" in p
            tris += doc["accessors"][p["indices"]]["count"] // 3
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(GLB), disable_bone_shape=True)
    assert {o.name for o in bpy.data.objects if o.type == "MESH"} == expected
    (rig,) = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    assert set(rig.data.bones.keys()) == joints
    for name in sorted(expected):
        o = bpy.data.objects[name]
        assert o.data.uv_layers.active and o.find_armature() == rig
        assert all(v.groups and abs(sum(g.weight for g in v.groups) - 1) < 0.0001 for v in o.data.vertices)
    info = dict(
        sha256=hashlib.sha256(raw).hexdigest(),
        meshes=sorted(names),
        triangles=tris,
        embedded_images=len(doc["images"]),
        bones=sorted(joints),
        materials=sorted(m["name"] for m in doc["materials"]),
    )
    GLB.with_name("cat_spec.json").write_text(json.dumps(info, indent=2) + "\n")
    print("D06 ROUNDTRIP", len(names), tris, len(joints), len(doc["images"]))
