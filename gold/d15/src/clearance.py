"""Report intersections by garment and surface height in mm. Embed no grading decisions."""

import bpy
import json
import sys
from mathutils.bvhtree import BVHTree
from pathlib import Path
import bmesh

sys.path.insert(0, str(Path(__file__).parent))
from form import ROOT, obj


def inspect(pose=False):
    if pose:
        rig = obj("rig")
        rig.animation_data_create().action = bpy.data.actions["POSE_CURTSY"]
        obj("head").data.shape_keys.animation_data_create().action = bpy.data.actions[
            "POSE_CURTSY • face"
        ]
        bpy.context.scene.frame_set(int(pose))
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    trees = {}
    meshes = {}
    solids = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.name.startswith(ROOT + "__"):
            continue
        e = o.evaluated_get(graph)
        k = o.name.split("__")[-1]
        m = e.data
        m.calc_loop_triangles()
        pts = [e.matrix_world @ v.co * 1000 for v in m.vertices]
        polys = [tuple(t.vertices) for t in m.loop_triangles]
        fields = [
            o.material_slots[t.material_index].material.name for t in m.loop_triangles
        ]
        meshes[k] = (pts, polys, fields)
        trees[k] = BVHTree.FromPolygons(pts, polys, all_triangles=True)
        if not pose:
            bm = bmesh.new()
            bm.from_mesh(m)
            bm.normal_update()
            remaining = set(bm.faces)
            bad = []
            while remaining:
                q = [remaining.pop()]
                vol = 0
                origin = q[0].verts[0].co.copy()
                lo = 1.0e3
                while q:
                    face = q.pop()
                    area = face.calc_area()
                    lo = min(lo, area)
                    vol += area * face.normal.dot(face.calc_center_median() - origin)
                    for edge in face.edges:
                        for next_face in edge.link_faces:
                            if next_face in remaining:
                                remaining.remove(next_face)
                                q.append(next_face)
                if vol <= 0 or lo <= 0:
                    bad.append([round(vol * 1e9, 2), lo, list(origin)])
            if bad:
                solids[k] = bad
            bm.free()
    # Ignore adjacent triangles of the same closed piece and count crossings
    # within each continuous fabric panel separately from sewn-on trim.
    crossings = {}
    for k in trees:
        if k not in trees:
            continue
        verts, faces, mats = meshes[k]
        parent = list(range(len(verts)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for face in faces:
            for j in face[1:]:
                parent[find(j)] = find(face[0])
        for i, j in trees[k].overlap(trees[k]):
            if i >= j or set(faces[i]).intersection(faces[j]):
                continue
            if find(faces[i][0]) != find(faces[j][0]):
                continue
            crossings.setdefault(k, []).append(
                [i, j, mats[i], mats[j], round(verts[faces[i][0]].z)]
            )
    soles = {k: round(min(p.z for p in meshes[k][0]), 5) for k in ("shoe_l", "shoe_r")}
    pairs = {}
    for i, a in enumerate(trees):
        for b in list(trees)[i + 1 :]:
            hits = trees[a].overlap(trees[b])
            if hits:
                v, f, ma = meshes[a]
                w, g, mb = meshes[b]
                z = [
                    0.5 * (sum(v[k].z for k in f[x]) + sum(w[k].z for k in g[y])) / 3
                    for x, y in hits
                ]
                pairs[a + " + " + b] = [
                    len(hits),
                    round(min(z)),
                    round(max(z)),
                    sorted(set(ma[x] for x, y in hits)),
                    sorted(set(mb[y] for x, y in hits)),
                ]
    return {
        "frame": int(pose),
        "inconsistent": solids,
        "contacts": pairs,
        "soles_mm": soles,
        "panel_crossings": crossings,
    }


if __name__ == "__main__":
    job = json.loads(sys.argv[-1])
    results = [inspect()] + [inspect(i) for i in job.get("frames", [])]
    Path("/output/d15-clearance.json").write_text(json.dumps(results, indent=2))
