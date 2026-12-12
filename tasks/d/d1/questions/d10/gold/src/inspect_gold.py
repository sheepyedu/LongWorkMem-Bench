"""Supplementary physical QA in a factory-start Blender, never used as score input."""

import bpy, bmesh, math, json
from mathutils.bvhtree import BVHTree
from mathutils import Vector
from mathutils.kdtree import KDTree
from pathlib import Path
import sys
from itertools import combinations

sys.path.insert(0, str(Path(__file__).parent))
from joins import components, inspect


def geom(o, dg):
    ev = o.evaluated_get(dg)
    m = ev.data
    return [ev.matrix_world @ v.co for v in m.vertices], [tuple(f.vertices) for f in m.polygons]


def shells(o, pts, faces):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    ok = all(e.is_manifold and e.is_contiguous for e in bm.edges)
    bm.free()
    labels = list(range(len(pts)))

    def find(i):
        while labels[i] != i:
            i = labels[i]
        return i

    for f in faces:
        for k in f[1:]:
            labels[find(k)] = find(f[0])
    comp = {}
    for f in faces:
        comp.setdefault(find(f[0]), []).append(f)
    anomalies = []
    for i, group in enumerate(comp.values()):
        tree = BVHTree.FromPolygons(pts, group)
        ref = pts[group[0][0]]
        volume = (
            sum(
                (pts[f[0]] - ref).dot((pts[f[j - 1]] - ref).cross(pts[f[j]] - ref))
                for f in group
                for j in range(2, len(f))
            )
            / 6
        )
        hits = [(a, b) for a, b in tree.overlap(tree) if a < b and set(group[a]).isdisjoint(group[b])]
        if hits or volume <= 0 or not ok:
            anomalies.append([o.name, i, round(volume * 1e9, 5), len(hits), ok])
    return len(comp), anomalies


def cloud(cat, dg):
    return {o.name: geom(o, dg) for o in bpy.data.objects[cat].children_recursive if o.type == "MESH"}


def tree(objects):
    vs = []
    fs = []
    for p, f in objects:
        fs.extend([tuple(k + len(vs) for k in face) for face in f])
        vs.extend(p)
    return BVHTree.FromPolygons(vs, fs)


def turns(data):
    def midpoint(role):
        p = next(v for name, (v, f) in data.items() if name.endswith("__" + role))
        return Vector([(max(x[i] for x in p) + min(x[i] for x in p)) * 0.5 for i in range(3)])

    d = midpoint("eye_r") - midpoint("eye_l")
    return round(math.degrees(math.atan2(d.y, d.x)), 5)


def distances(before, after):
    # UV seams produce duplicate vertices. Nearest distances avoid an order assumption.
    assert before.keys() == after.keys()

    def delta(a, b):
        t = KDTree(len(b))
        for j, v in enumerate(b):
            t.insert(v, j)
        t.balance()
        return max(t.find(v)[2] for v in a)

    return max(max(delta(before[k][0], after[k][0]), delta(after[k][0], before[k][0])) for k in before)


dg = bpy.context.evaluated_depsgraph_get()
ids = [f"CAT-{i:02d}" for i in range(1, 8)]
cats = {cat: cloud(cat, dg) for cat in ids}
whole = {k: tree(d.values()) for k, d in cats.items()}
info = {"between_cats": sum(len(a.overlap(b)) for a, b in combinations(whole.values(), 2))}
props = tree(
    geom(o, dg)
    for o in bpy.context.scene.objects
    if o.type == "MESH" and not o.name.startswith(("CAT-", "Salon "))
)
fixtures = {}
for o in bpy.context.scene.objects:
    if o.type == "MESH" and not o.name.startswith("CAT-"):
        for index, piece in components(*geom(o, dg)):
            fixtures[o.name + "#" + str(index)] = piece
info["fixtures"] = dict(shells=len(fixtures), gaps_mm=inspect(fixtures))
for k, data in cats.items():
    pieces = {}
    issues = []
    n = 0
    paws = {}
    details = {}
    for name, (pts, f) in data.items():
        for index, piece in components(pts, f):
            pieces[name + "#" + str(index)] = piece
        o = bpy.data.objects[name]
        assert not o.hide_render
        count, flags = shells(o, pts, f)
        issues.extend(flags)
        n += count
        if "__paw_" in name:
            paws[name[-2:]] = round(1000 * min(p.z for p in pts), 5)
        details[name.split("__")[-1]] = tree([(pts, f)])
    seat = tree([geom(next(o for o in bpy.data.objects if o.name.startswith("Salon " + k[-2:])), dg)])
    for name, t in details.items():
        if not name.startswith("paw_") and t.overlap(seat):
            issues.append([name, "seat"])
    for r in ("paw_fl", "paw_fr", "paw_bl", "paw_br", "head"):
        if details["tail"].overlap(details[r]):
            issues.append(["tail", r])
    info[k] = dict(
        paws_mm=paws,
        lowest_mm=round(1000 * min(v.z for pts, _ in data.values() for v in pts), 5),
        shells=n,
        prop_intersections=len(whole[k].overlap(props)),
        gaps_mm=inspect(pieces),
        issues=issues,
        yaw_from_eyes_deg=turns(data),
        meshes=len(data),
    )
for cat, data in cats.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath="/workspace/exports/" + cat + ".glb", disable_bone_shape=True)
    fresh = cloud(cat, bpy.context.evaluated_depsgraph_get())
    info[cat].update(
        glb_yaw_deg=turns(fresh),
        max_vertex_error_mm=round(distances(data, fresh) * 1000, 6),
        glb_bones=sum(len(o.data.bones) for o in bpy.context.scene.objects if o.type == "ARMATURE"),
        unexpected_meshes=[
            o.name for o in bpy.context.scene.objects if o.type == "MESH" and o.name not in fresh
        ],
    )
Path("/output/geometry.json").write_text(json.dumps(info, indent=2) + "\n")
