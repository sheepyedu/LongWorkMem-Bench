"""Additional geometric acceptance, run inside Blender. Distances are in mm."""

from mathutils.kdtree import KDTree
from hashlib import sha256
import bpy
import json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

if __name__ != "__main__":
    from .sculpt import ROOT, OUT, obj
    from .rig import BAND, pieces


def evaluated(o, graph):
    ev = o.evaluated_get(graph)
    geo = ev.to_mesh()
    try:
        points = [(ev.matrix_world @ v.co) * 1000 for v in geo.vertices]
        geo.calc_loop_triangles()
        tris = [tuple(t.vertices) for t in geo.loop_triangles]
        tree = BVHTree.FromPolygons(points, tris, all_triangles=True)
        return tree, points, tris
    finally:
        ev.to_mesh_clear()


def fit():
    scene = bpy.context.scene
    scene.frame_set(1)
    graph = bpy.context.evaluated_depsgraph_get()

    def role_name(o):
        return o.name[len(ROOT) + 2 :]

    parts = {role_name(o): o for o in pieces()}
    fences = {
        role_name(o): evaluated(o, graph)
        for o in bpy.data.objects[ROOT].children
        if o.name.startswith(ROOT + "__support")
    }
    assert len(fences) == 5
    samples = {}
    clashes = set()
    joints = set()
    paw_gap = 0
    min_gap = 1000
    min_collar = 1000
    min_feed = 1000
    max_stretch = 0
    last = {}
    for frame in range(1, 50):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        surface = {key: evaluated(o, graph) for key, o in parts.items()}
        if frame in [1, 13, 25, 37, 49]:
            samples[frame] = {k: [tuple(p) for p in item[1]] for k, item in surface.items()}
        for k, (tree, points, tris) in surface.items():
            if k.startswith("paw_"):
                paw_gap = max(paw_gap, abs(min(v.z for v in points)))
            for name, (f, _, _) in fences.items():
                if name == "support" and k.startswith("paw_"):
                    continue
                if tree.overlap(f):
                    clashes.add((name, k))
            for name in BAND:
                if k in BAND:
                    if k < name and tree.overlap(surface[name][0]):
                        joints.add((k, name))
                    continue
                if tree.overlap(surface[name][0]):
                    clashes.add((name, k))
            if frame == 1 or k in ("body", "tail", "ear_l", "ear_r"):
                for i, j in tree.overlap(tree):
                    if i < j and not set(tris[i]).intersection(tris[j]):
                        clashes.add(("fold", k))
            if k in ("body", "tail"):
                edge_vectors = np.asarray(points)[np.asarray(tris)]
                lengths = np.linalg.norm(edge_vectors - np.roll(edge_vectors, 1, axis=1), axis=2)
                if frame == 1:
                    last[k] = lengths
                max_stretch = max(max_stretch, float(np.max(np.abs(lengths / last[k] - 1))))
        for a, b in [("head", "body"), ("tail", "body"), ("ear_l", "head"), ("ear_r", "head")]:
            if not surface[a][0].overlap(surface[b][0]):
                clashes.add(("detached", a))
        for v in surface["tail"][1]:
            min_gap = min(min_gap, *(f[0].find_nearest(v)[3] for f in fences.values()))
        min_collar = min(
            min_collar, *(surface["body"][0].find_nearest(v)[3] for v in surface["collar"][1])
        )
        min_feed = min(min_feed, *(surface["body"][0].find_nearest(v)[3] for v in surface["bell"][1]))
    scene.frame_set(1)
    drift = {
        k: round(max((Vector(p) - Vector(q)).length for p, q in zip(samples[1][k], samples[25][k])), 3)
        for k in ("head", "tail")
    }
    summary = dict(
        frames=49,
        collisions=sorted(clashes),
        hardware_contacts=sorted(joints),
        max_floor_error_mm=round(paw_gap, 6),
        min_tail_vertex_carton_mm=round(min_gap, 3),
        min_band_vertex_body_mm=round(min_collar, 3),
        min_bell_vertex_body_mm=round(min_feed, 3),
        max_body_tail_edge_relative_change=round(max_stretch, 5),
        excursion_mm=drift,
    )
    print("FIT", json.dumps(summary))
    return summary, samples


def verify_asset():
    summary, original = fit()
    source_images = {
        m.name: sha256(m.packed_file.data).hexdigest() for m in bpy.data.images if m.packed_file
    }
    rest = {o.name: len(o.data.vertices) for o in pieces()}
    source_bones = {b.name for b in bpy.data.objects["Sora • skeleton"].data.bones}
    file = OUT / "exports/cat.glb"
    with file.open("rb") as stream:
        prefix = stream.read(20)
        assert prefix[:4] == b"glTF"
        doc = json.loads(stream.read(int.from_bytes(prefix[12:16], "little")))
    assert sorted(rest) == sorted(m["name"] for m in doc["meshes"])
    assert not any("uri" in i for i in doc["images"] + doc["buffers"])
    assert not any("support" in n.get("name", "") for n in doc["nodes"])
    assert not doc.get("cameras") and len(doc["animations"]) == 1
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(file), disable_bone_shape=True)
    assert {b.name for arm in bpy.data.armatures for b in arm.bones} == source_bones
    assert {o.name for o in bpy.context.scene.objects if o.type == "MESH"} == set(rest)
    assert all(o.data.uv_layers.active for o in pieces())
    assert all(o.find_armature() for o in pieces())
    imported = {m.name: sha256(m.packed_file.data).hexdigest() for m in bpy.data.images if m.packed_file}
    print(
        "IMAGES",
        len(imported),
        len(source_images),
        len(set(imported.values()) - set(source_images.values())),
    )
    assert len(imported) > 0 and set(imported.values()) <= set(source_images.values())
    errors = {}
    for frame, positions in original.items():
        bpy.context.scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        worst = 0
        for k, points in positions.items():
            _, actual, _ = evaluated(obj(k), graph)

            def gap(a, b):
                kd = KDTree(len(a))
                for i, p in enumerate(a):
                    kd.insert(p, i)
                kd.balance()
                return max(kd.find(p)[2] for p in b)

            worst = max(worst, gap(actual, points), gap(points, actual))
        errors[str(frame)] = round(worst, 6)
    summary.update(
        max_glb_vertex_error_mm=errors,
        mesh_count=len(rest),
        bones=len(source_bones),
        glb_images=len(imported),
        packed_images=len(source_images),
        animation=doc["animations"][0]["name"],
        glb_triangles=sum(
            doc["accessors"][p["indices"]]["count"] // 3 for m in doc["meshes"] for p in m["primitives"]
        ),
    )
    print("REPORT", json.dumps(summary))
    return summary


def accept(summary):
    assert not summary["collisions"], summary["collisions"]
    assert ["bell", "jump_ring"] in [list(k) for k in summary["hardware_contacts"]]
    assert summary["max_floor_error_mm"] < 0.001
    assert min(summary["excursion_mm"].values()) > 5
    assert max(summary["max_glb_vertex_error_mm"].values()) < 0.01
    assert 0 < summary["glb_triangles"] <= 8000
