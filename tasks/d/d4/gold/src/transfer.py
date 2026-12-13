"""Deliver six standalone GLBs. Verify the posed vertices after a true clean import."""

from mathutils.kdtree import KDTree
from hashlib import sha256
import struct

HERE = Path("/workspace/exports")


def export_series():
    rows = []
    for i in range(1, 7):
        r = get(i)
        select([r] + [o for o in r.children_recursive if o.name != r.name + "__case"])
        dst = HERE / (r.name + ".glb")
        status = bpy.ops.export_scene.gltf(
            filepath=str(dst),
            use_selection=True,
            export_format="GLB",
            export_animations=False,
            export_current_frame=True,
            export_rest_position_armature=False,
            export_yup=True,
            export_texcoords=True,
            export_skins=True,
            export_cameras=False,
            export_lights=False,
        )
        assert status == {"FINISHED"}
        rows.append(
            dict(
                id=r.name,
                tier="hidden" if i == 6 else "standard",
                matte_exempt=i == 3,
                glb="exports/" + dst.name,
            )
        )
    (HERE / "catalog.json").write_text(json.dumps(dict(figures=rows), indent=2) + "\n")


def clouds(r):
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    return {
        obj.name: [obj.matrix_world @ v.co for v in obj.evaluated_get(graph).data.vertices]
        for obj in group(r)
        if obj.name != r.name + "__case"
    }


def distance(a, b):
    t = KDTree(len(a))
    for i, v in enumerate(a):
        t.insert(v, i)
    t.balance()
    return max(t.find(x)[2] for x in b)


def reload_all():
    before = {get(i).name: clouds(get(i)) for i in range(1, 7)}
    expected = {get(i).name: sorted(piece(get(i), "rig").data.bones.keys()) for i in range(1, 7)}
    results = {}
    for n, (key, source) in enumerate(before.items(), 1):
        dst = HERE / (key + ".glb")
        raw = dst.read_bytes()
        magic, ver, size, length, section = struct.unpack_from("<4sIII4s", raw)
        assert (magic, ver, size, section) == (b"glTF", 2, len(raw), b"JSON")
        doc = json.loads(raw[20 : 20 + length])
        assert not doc.get("cameras") and "KHR_lights_punctual" not in doc.get("extensionsUsed", [])
        assert all("uri" not in x for x in doc["buffers"] + doc.get("images", []))
        assert all("__case" not in ob.get("name", "") for ob in doc["nodes"])
        assert {o["name"] for o in doc["nodes"] if "mesh" in o} == set(source)
        assert all("skin" in o for o in doc["nodes"] if "mesh" in o)
        for m in doc["meshes"]:
            for p in m["primitives"]:
                assert {"POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0"} <= set(
                    p["attributes"]
                )
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(dst), disable_bone_shape=True)
        assert {o.name for o in bpy.data.objects if o.type == "MESH"} == set(source)
        (arm,) = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        assert sorted(arm.data.bones.keys()) == expected[key]
        loaded = clouds(get(n))
        assert loaded.keys() == source.keys()
        errs = {}
        for name, pts in loaded.items():
            o = bpy.data.objects[name]
            assert o.find_armature() == arm and o.data.uv_layers.active
            assert all(abs(sum(x.weight for x in v.groups) - 1) < 1e-5 for v in o.data.vertices)
            errs[name] = max(distance(pts, source[name]), distance(source[name], pts))
        print(key, max(errs.values()), flush=True)
        assert max(errs.values()) < 1e-5, errs
        results[key] = dict(
            sha256=sha256(raw).hexdigest(),
            bones=expected[key],
            bidirectional_vertex_error_m=errs,
            max_error_m=max(errs.values()),
            triangles=triangles(group(get(n))),
            mesh_count=len(source),
            materials=len(doc["materials"]),
        )
    Path("/workspace/notes/reimport.json").write_text(json.dumps(results, indent=2) + "\n")
