"""Short-range ambient visibility for the portable preview only (not in the GLB)."""

from math import sqrt, cos, sin, pi
from pathlib import Path
import json
import struct

from mathutils import Vector
from mathutils.bvhtree import BVHTree

raw = Path("/workspace/exports/cat.glb").read_bytes()
length = struct.unpack_from("<I", raw, 12)[0]
doc = json.loads(raw[20 : 20 + length])
binary = memoryview(raw)[28 + length :]


def attr(index):
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    assert "byteStride" not in view
    offset = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    fmt = {5123: "H", 5126: "fff"}[a["componentType"]]
    stride = struct.calcsize("<" + fmt)
    return list(struct.iter_unpack("<" + fmt, binary[offset : offset + stride * a["count"]]))


vertices, ns, faces = [], [], []
for mesh in doc["meshes"]:
    for p in mesh["primitives"]:
        start = len(vertices)
        vertices.extend(Vector(t) for t in attr(p["attributes"]["POSITION"]))
        ns.extend(Vector(t).normalized() for t in attr(p["attributes"]["NORMAL"]))
        indices = (
            [start + x[0] for x in attr(p["indices"])] if "indices" in p else range(start, len(vertices))
        )
        faces.extend([tuple(indices[i : i + 3]) for i in range(0, len(indices), 3)])

tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
directions = []
for i in range(96):
    r = sqrt((i + 0.5) / 96)
    a = pi * (3 - sqrt(5)) * i
    directions.append((cos(a) * r, sin(a) * r, sqrt(1 - r * r)))
visibility = bytearray()
for point, n in zip(vertices, ns):
    u = n.orthogonal().normalized()
    v = n.cross(u)
    dark = 0
    for x, y, z in directions:
        d = u * x + v * y + n * z
        _, _, hit, distance = tree.ray_cast(point + n * 0.00012, d, 0.065)
        if hit is not None:
            dark += (1 - distance / 0.065) ** 1.5
    visibility.append(round(255 * (1 - dark / len(directions))))
Path("/output/light.bin").write_bytes(visibility)
