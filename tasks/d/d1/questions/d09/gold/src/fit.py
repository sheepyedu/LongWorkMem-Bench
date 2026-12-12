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
    from .rig import BAND, pieces, RIG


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
    # Painted plate faces must stay outside the support, even at the label edges.
    seats = {"crest": "head", "receiver": "head", "service": "body", "bib": "body"}
    for side in ("l", "r"):
        seats.update(
            {
                "shin_" + side: "foreleg_" + side,
                "cheek_" + side: "head",
                "hip_drive_" + side: "thigh_" + side,
                "mantle_" + side: "body",
                "ear_drive_" + side: "head",
                "rotor_" + side: "mantle_" + side,
                "eye_" + side: "head",
                "brow_" + side: "head",
            }
        )

    def finishes(name):
        mesh = parts[name].data
        mesh.calc_loop_triangles()
        return [
            mesh.materials[mesh.polygons[tri.polygon_index].material_index].name
            for tri in mesh.loop_triangles
        ]

    indices = {name: finishes(name) for name in seats}
    samples = {}
    clashes = set()
    joints = set()
    paw_gap = 0
    lowest = 1000
    base_contacts = set()
    min_collar = 1000
    min_feed = 1000
    max_stretch = 0
    last = {}
    for frame in range(1, 62):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        surface = {key: evaluated(o, graph) for key, o in parts.items()}
        if frame in [1, 11, 23, 31, 41, 53, 61]:
            samples[frame] = {k: [tuple(p) for p in item[1]] for k, item in surface.items()}
        for k, (tree, points, tris) in surface.items():
            if k.startswith("paw_"):
                paw_gap = max(paw_gap, abs(min(v.z for v in points)))
            lowest = min(lowest, min(v.z for v in points))
            for i, j in tree.overlap(tree):
                if i < j and not set(tris[i]).intersection(tris[j]):
                    clashes.add(("fold", k))
            if k in ("body", "tail"):
                edge_vectors = np.asarray(points)[np.asarray(tris)]
                lengths = np.linalg.norm(edge_vectors - np.roll(edge_vectors, 1, axis=1), axis=2)
                if frame == 1:
                    last[k] = lengths
                max_stretch = max(max_stretch, float(np.max(np.abs(lengths / last[k] - 1))))
        for name, support in seats.items():
            contact = surface[name][0].overlap(surface[support][0])
            if not contact:
                clashes.add(("unseated", name))
            for face, _ in contact:
                if indices[name][face] not in {"Gasket", "Undercoat", "Graphite", "Eye well"}:
                    clashes.add(("paint", name, indices[name][face]))
        # The articulated seams must stay joined. New contacts or detached panels fail.
        contacts = set()
        for a, (tree, _, _) in surface.items():
            for b, (other, _, _) in surface.items():
                if a >= b or not tree.overlap(other):
                    continue
                if a in BAND and b in BAND:
                    joints.add((a, b))
                elif a in BAND or b in BAND:
                    clashes.add((a, b))
                contacts.add((a, b))
        if frame == 1:
            base_contacts = contacts.copy()
        clashes.update(contacts - base_contacts)
        for group, start in [(BAND, "collar"), (set(parts) - BAND, "body")]:
            seen = {start}
            while True:
                new = (
                    seen | {a for a, b in contacts if b in seen} | {b for a, b in contacts if a in seen}
                )
                if new == seen:
                    break
                seen = new
            for missing in group - seen:
                clashes.add(("detached", missing))
        min_collar = min(
            min_collar, *(surface["body"][0].find_nearest(v)[3] for v in surface["collar"][1])
        )
        min_feed = min(min_feed, *(surface["body"][0].find_nearest(v)[3] for v in surface["bell"][1]))
    scene.frame_set(1)
    drift = {
        k: round(max((Vector(p) - Vector(q)).length for p, q in zip(samples[1][k], samples[31][k])), 3)
        for k in ("head", "tail")
    }
    summary = dict(
        frames=61,
        fitted_plates=len(seats),
        collisions=sorted(clashes),
        hardware_contacts=sorted(joints),
        max_floor_error_mm=round(paw_gap, 6),
        lowest_vertex_mm=round(lowest, 5),
        rest_interfaces=sorted(base_contacts),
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
    source_bones = {b.name for b in bpy.data.objects[RIG].data.bones}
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
    assert ["bell", "link"] in [list(k) for k in summary["hardware_contacts"]]
    assert summary["lowest_vertex_mm"] >= -0.001
    assert summary["max_floor_error_mm"] < 0.001
    assert min(summary["excursion_mm"].values()) > 5
    assert max(summary["max_glb_vertex_error_mm"].values()) < 0.01
    assert 0 < summary["glb_triangles"] <= 8000
