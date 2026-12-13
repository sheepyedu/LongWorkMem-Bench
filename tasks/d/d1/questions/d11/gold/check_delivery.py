"""Read the trusted Blender projects and independently evaluate the GLB skin.

Usage in Blender 4.2.5: --python check_delivery.py -- <gold directory> <output.json>.
This validation does not resave the assets, invoke the benchmark or use the Blender
glTF importer to compute vertex positions.
"""

from hashlib import sha256
from pathlib import Path
import json
import struct
import sys

import bpy
import numpy as np
from mathutils import Quaternion
from mathutils.kdtree import KDTree

root, report = (Path(p).resolve() for p in sys.argv[sys.argv.index("--") + 1 :])
blob = (root / "exports/lamp.glb").read_bytes()
assert blob[:4] == b"glTF" and struct.unpack_from("<II", blob, 4) == (2, len(blob))
length = struct.unpack_from("<I", blob, 12)[0]
doc = json.loads(blob[20 : 20 + length])
binary = memoryview(blob)[28 + length :]
nodes = doc["nodes"]
names = sorted(n["name"] for n in nodes if "mesh" in n)
assert len(set(names)) == len(doc["meshes"]) == 11
result = {"glb_sha256": sha256(blob).hexdigest(), "parts": names, "editions": {}, "skin_error_mm": {}}


def accessor(i):
    a = doc["accessors"][i]
    v = doc["bufferViews"][a["bufferView"]]
    dt = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]])
    n = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
    offset = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    data = np.ndarray(
        (a["count"], n),
        dtype=dt,
        buffer=binary,
        offset=offset,
        strides=(v.get("byteStride", dt.itemsize * n), dt.itemsize),
    )
    if a.get("normalized"):
        return data.astype(float) / np.iinfo(dt).max
    return data


def worlds(clip):
    changes = {}
    if clip:
        for channel in clip["channels"]:
            target = channel["target"]
            values = accessor(clip["samplers"][channel["sampler"]]["output"])
            assert np.allclose(values, values[0], rtol=1e-5, atol=1e-6)
            changes[target["node"], target["path"]] = values[0]
    out = {}

    def visit(i, parent):
        node = nodes[i]

        def get(k, fallback):
            return changes.get((i, k), node.get(k, fallback))

        x, y, z, w = get("rotation", (0, 0, 0, 1))
        m = np.eye(4)
        m[:3, :3] = np.array(Quaternion((w, x, y, z)).normalized().to_matrix()) @ np.diag(
            get("scale", (1, 1, 1))
        )
        m[:3, 3] = get("translation", (0, 0, 0))
        out[i] = parent @ m
        for j in node.get("children", []):
            visit(j, out[i])

    for i in doc["scenes"][doc["scene"]]["nodes"]:
        visit(i, np.eye(4))
    return out


def decode(clip):
    W = worlds(clip)
    skin = doc["skins"][0]
    ibm = accessor(skin["inverseBindMatrices"]).reshape((-1, 4, 4)).transpose((0, 2, 1))
    joints = np.array([W[i] for i in skin["joints"]]) @ ibm
    for i, n in enumerate(nodes):
        if "mesh" not in n:
            continue
        batches = []
        for primitive in doc["meshes"][n["mesh"]]["primitives"]:
            a = primitive["attributes"]
            p = accessor(a["POSITION"])
            coords = np.column_stack([p, np.ones(len(p))])
            if "skin" in n:
                j = accessor(a["JOINTS_0"])
                wt = accessor(a["WEIGHTS_0"])
                assert np.allclose(wt.sum(axis=1), 1) and np.allclose(wt.max(axis=1), 1)
                transform = (joints[j] * wt[:, :, None, None]).sum(axis=1)
                xyz = np.einsum("nij,nj->ni", transform, coords)
            else:
                xyz = coords @ W[i].T
            batches.append(xyz[:, [0, 2, 1]] * [1, -1, 1])
        yield n["name"], np.concatenate(batches)


def fingerprint(objects):
    digest = sha256()
    for name in names:
        ob = objects[name]
        mesh = ob.data
        digest.update(name.encode())
        digest.update(np.array([v.co[:] for v in mesh.vertices], "<f4").tobytes())
        digest.update(np.array([t.vertices[:] for t in mesh.loop_triangles], "<u4").tobytes())
        digest.update(np.array([v.vector[:] for v in mesh.uv_layers.active.uv], "<f4").tobytes())
        digest.update(np.array([p.material_index for p in mesh.polygons], "<i4").tobytes())
        for mat in mesh.materials:
            digest.update(mat.name.encode())
            inputs = mat.node_tree.nodes["Principled BSDF"].inputs
            for label in ("Metallic", "Roughness", "Base Color", "Emission Color", "Transmission Weight"):
                digest.update(np.array(inputs[label].default_value, "<f4").tobytes())
    return digest.hexdigest()


def max_nearest(a, b):
    tree = KDTree(len(b))
    for i, p in enumerate(b):
        tree.insert(p, i)
    tree.balance()
    return max(tree.find(q)[2] for q in a)


for edition in ("meridian", "reading", "mechanism", "scene"):
    path = root / f"scene/{edition}.blend"
    bpy.ops.wm.open_mainfile(filepath=str(path))
    scene = bpy.context.scene
    rig = scene.objects["lamp__root__rig"]
    assert scene.render.engine == "CYCLES" and scene.camera
    assert not bpy.data.libraries
    packed = [img for img in bpy.data.images if img.type == "IMAGE" and img.source == "FILE"]
    assert len(packed) == 1 and packed[0].packed_file
    result["editions"][edition] = {
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "lamp_mesh_uv_finish": fingerprint(scene.objects),
        "plaque_png_sha256": sha256(packed[0].packed_file.data).hexdigest(),
        "saved_action": rig.animation_data.action.name,
        "camera": scene.camera.name,
    }
assert len({r["lamp_mesh_uv_finish"] for r in result["editions"].values()}) == 1
assert len({r["plaque_png_sha256"] for r in result["editions"].values()}) == 1
for clip in [None, *doc["animations"]]:
    label = clip["name"] if clip else "no_player"
    rig.animation_data.action = bpy.data.actions[clip["name"] if clip else "POSE_NEUTRAL"]
    scene.frame_set(1)
    graph = bpy.context.evaluated_depsgraph_get()
    errors = {}
    for name, target in decode(clip):
        ob = scene.objects[name].evaluated_get(graph)
        ref = [ob.matrix_world @ v.co for v in ob.data.vertices]
        errors[name] = round(1000 * max(max_nearest(target, ref), max_nearest(ref, target)), 7)
    print(label, max(errors.values()))
    assert max(errors.values()) < 0.01
    result["skin_error_mm"][label] = errors
report.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
