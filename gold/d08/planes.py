"""Check coplanar faces of distinct voxel parts at rest, in square millimetres."""

from collections import defaultdict
from itertools import combinations
from shapely.geometry import Polygon
from shapely.ops import unary_union


def measure(raw):
    planes = defaultdict(lambda: defaultdict(list))
    for part, axis, z, points in raw:
        planes[axis, z][part].append(Polygon(points))
    duplicates = []
    for (axis, z), parts in sorted(planes.items()):
        if len(parts) < 2:
            continue
        coverage = {name: unary_union(tris) for name, tris in parts.items()}
        for a, b in combinations(sorted(parts), 2):
            common = coverage[a].intersection(coverage[b])
            if common.area > 1e-6:
                duplicates.append(
                    dict(
                        parts=[a, b],
                        axis="XYZ"[axis],
                        plane_mm=z,
                        area_mm2=common.area,
                        bounds=common.bounds,
                    )
                )
    return dict(triangles=len(raw), planes=len(planes), coincident_faces=duplicates)
