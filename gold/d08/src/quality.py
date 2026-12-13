"""Independent surface contacts for the rigged cat in rest and lifted pose."""

from mathutils.bvhtree import BVHTree
from itertools import combinations
from pathlib import Path
import sys, json

sys.path.insert(0, str(Path(__file__).parent))
from grid import *


def contacts():
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    pairs = {}
    self_hits = {}
    assemblies = {}
    for o in bpy.data.objects[ROOT].children_recursive:
        if o.type != "MESH":
            continue
        name = o.name.split("__")[-1]
        ev = o.evaluated_get(graph)
        mesh = ev.data
        mesh.calc_loop_triangles()
        pts = [(ev.matrix_world @ v.co) * 1000 for v in mesh.vertices]
        faces = [tuple(t.vertices) for t in mesh.loop_triangles]
        t = BVHTree.FromPolygons(pts, faces, all_triangles=True)
        assemblies[name] = (t, pts, faces)
        hits = [(i, j) for i, j in t.overlap(t) if i < j and not set(faces[i]) & set(faces[j])]
        if hits:
            self_hits[name] = [len(hits), [list(faces[i]) for i, j in hits[:6]]]
    detail = {}
    for a, b in combinations(sorted(assemblies), 2):
        ta, pa, fa = assemblies[a]
        tb, pb, fb = assemblies[b]
        hits = ta.overlap(tb)
        if not hits:
            continue
        pairs[a + " / " + b] = len(hits)
        if "bell" in [a, b] or "collar" in [a, b]:
            detail[a + " / " + b] = [
                [round(k) for k in pa[fa[i][0]]] for i in sorted({i for i, j in hits})[:8]
            ]
    return dict(contacts=pairs, intersecting_faces=self_hits, details=detail)


if __name__ == "__main__":
    report = contacts()
    print(json.dumps(report, indent=2))
    Path("/output/d08-contacts.json").write_text(json.dumps(report, indent=2))
