"""Audit connectivity of closed shells. Embedded details count as joined."""

from itertools import combinations
from mathutils.bvhtree import BVHTree


def components(verts, faces):
    labels = list(range(len(verts)))

    def find(i):
        while labels[i] != i:
            i = labels[i]
        return i

    for f in faces:
        for i in f[1:]:
            labels[find(i)] = find(f[0])
    groups = {}
    for f in faces:
        groups.setdefault(find(f[0]), []).append(f)
    for j, fs in enumerate(groups.values()):
        pts = [verts[i] for i in set(t for f in fs for t in f)]
        tree = BVHTree.FromPolygons(verts, fs)
        bounds = [[min(p[k] for p in pts), max(p[k] for p in pts)] for k in range(3)]
        yield j, (pts, tree, bounds)


def inspect(g):
    labels = {k: k for k in g}

    def find(i):
        while labels[i] != i:
            i = labels[i]
        return i

    def dist(a, b):
        pa, ta, ba = g[a]
        pb, tb, bb = g[b]
        if any(max(i[0], j[0]) - min(i[1], j[1]) > 0.02 for i, j in zip(ba, bb)):
            return 1
        if ta.overlap(tb):
            return 0
        return min(min(ta.find_nearest(p)[-1] for p in pb), min(tb.find_nearest(p)[-1] for p in pa))

    near = []
    for a, b in combinations(g.keys(), 2):
        if find(a) == find(b):
            continue
        d = dist(a, b)
        if d < 0.000003:
            labels[find(a)] = find(b)
        else:
            near.append((d, a, b))
    gaps = []
    for d, a, b in sorted(near):
        if find(a) == find(b):
            continue
        labels[find(a)] = find(b)
        gaps.append((round(d * 1000, 5), a, b))
    return gaps
