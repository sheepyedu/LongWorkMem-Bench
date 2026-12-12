"""D09 | Nox, a seated cybernetic tuxedo cat. Blender 4.2.5 mesh vocabulary.

Coordinates in this workshop are in millimetres above the floor.
Positions are converted to metres once, when a mesh is committed to Blender.
"""

import bpy
import bmesh
from mathutils import Vector, Matrix
from math import sin, cos, pi, tau, exp
from pathlib import Path
import json
import numpy as np

ROOT = "cat__root"
SCENE = "/workspace/scene/scene.blend"
N = ROOT + "__"


def world(point):
    x, y, z = point
    return Vector((x * 0.001, y * 0.001, z * 0.001))


def save():
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=SCENE, compress=True)


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    for name in ("01   Nox", "02   Optics", "03   Skeleton"):
        scene.collection.children.link(bpy.data.collections.new(name))
    root = bpy.data.objects.new(ROOT, None)
    root.empty_display_size = 0.07
    bpy.data.collections["01   Nox"].objects.link(root)
    scene.render.engine = "CYCLES"


def material(name):
    if m := bpy.data.materials.get(name):
        return m
    m = bpy.data.materials.new(name)
    m.diffuse_color = (0.68, 0.66, 0.62, 1)
    m.use_nodes = True
    return m


def mix(a, b, t):
    return (1 - t) * Vector(a) + t * Vector(b)


def loop(n):
    return [(i / n - 0.5) * tau for i in range(n)]


def vec_path(path, steps):
    pts = [Vector(p) for p in path]
    out = []
    for i, b in enumerate(pts[:-1]):
        a, c, d = pts[max(0, i - 1)], pts[i + 1], pts[min(len(pts) - 1, i + 2)]
        for j in range(steps):
            t = j / steps
            out.append(
                b + 0.5 * t * ((c - a) + t * ((2 * a - 5 * b + 4 * c - d) + t * (3 * (b - c) + d - a)))
            )
    return out + [pts[-1]]


class Part:
    def __init__(self, name):
        self.name = name
        self.points, self.faces, self.slots, self.maps, self.labels = [], [], [], [], []

    def face(self, ids, m, uv):
        if m not in self.slots:
            self.slots.append(m)
        self.faces.append(ids)
        self.maps.append(uv)
        self.labels.append(self.slots.index(m))

    def rings(self, rows, mat, *, cyclic=False, vs=None, us=None, rect=(0, 0, 1, 1)):
        start, n, h = len(self.points), len(rows[0]), len(rows)
        self.points += [p for row in rows for p in row]
        x, y, w, t = rect
        vs = vs if vs is not None else [i / (h - 1 + int(cyclic)) for i in range(h + int(cyclic))]
        us = us if us is not None else [i / n for i in range(n + 1)]

        def key(i, j):
            return start + (i % h) * n + (j % n)

        def uv(i, j):
            return (x + w * (0.001 + 0.998 * us[j]), y + t * (0.001 + 0.998 * vs[i]))

        def slot(i, j):
            return mat(i, j) if callable(mat) else mat

        for i in range(h - 1 + int(cyclic)):
            for j in range(n):
                ij = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
                self.face([key(*p) for p in ij], slot(i, j), [uv(*p) for p in ij])
        if not cyclic:
            for i in [0, h - 1]:
                cap = list(range(n)) if i else list(reversed(range(n)))
                self.face(
                    [key(i, j) for j in cap],
                    slot(max(i - 1, 0), 0),
                    [
                        (
                            x + w * (0.5 + 0.048 * cos(j * tau / n)),
                            y + t * ((0.94 if i else 0.06) + 0.048 * sin(j * tau / n)),
                        )
                        for j in cap
                    ],
                )
        return self

    def oval(self, center, radius, m, n=8, h=5, tilt=0, axis="Y"):
        rot = Matrix.Rotation(tilt, 3, axis)
        rows = []
        for b in np.linspace(-1.39, 1.39, h):
            rows.append(
                [
                    Vector(center)
                    + rot
                    @ Vector(
                        (radius[0] * sin(a) * cos(b), -radius[1] * cos(a) * cos(b), radius[2] * sin(b))
                    )
                    for a in loop(n)
                ]
            )
        return self.rings(rows, m)

    def tube(self, path, widths, m, n=6, *, guide=(0, -1, 0), flat=1, twists=0, ripple=0):
        """Parallel-transported cross sections along a spine."""
        path = [Vector(v) for v in path]
        ref = Vector(guide)
        rows = []
        for i, p in enumerate(path):
            axis = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            if abs(axis.dot(ref)) > 0.995:
                ref = axis.orthogonal().normalized()
            u = ref.cross(axis).normalized()
            ref = axis.cross(u).normalized()
            w = widths[i]
            row = []
            for j, a in enumerate(loop(n)):
                a += twists * i / (len(path) - 1)
                b = w * (1 + ripple * sin(5 * a + 0.65 * i))
                row.append(p + b * (sin(a) * u + flat * cos(a) * ref))
            rows.append(row)
        return self.rings(rows, m)

    def torus(self, center, rx, ry, w, mat, n=24, m=6, tilt=0):
        rot = Matrix.Rotation(tilt, 3, "X")
        rings = []
        for a in loop(n):
            rings.append(
                [
                    Vector(center)
                    + rot @ Vector(((rx + w * cos(b)) * sin(a), -(ry + w * cos(b)) * cos(a), w * sin(b)))
                    for b in loop(m)
                ]
            )
        return self.rings(rings, mat, cyclic=True)

    def build(self):
        mesh = bpy.data.meshes.new("Nox / " + self.name)
        mesh.from_pydata([world(p) for p in self.points], [], self.faces)
        for name in self.slots:
            mesh.materials.append(material(name))
        uv = mesh.uv_layers.new(name="Shell UV")
        for f, k, coords in zip(mesh.polygons, self.labels, self.maps):
            f.use_smooth = True
            f.material_index = k
            for li, coord in zip(f.loop_indices, coords):
                uv.data[li].uv = coord
        mesh.update()
        obj = bpy.data.objects.new(N + self.name, mesh)
        optics = self.name.startswith(("eye_", "reader_", "light_", "ear_", "beacon"))
        bpy.data.collections["02   Optics" if optics else "01   Nox"].objects.link(obj)
        obj.parent = bpy.data.objects[ROOT]
        normals(obj)
        return obj


def normals(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if not all(e.is_manifold and e.is_contiguous for e in bm.edges):
        raise ValueError("Open edge in " + o.name)
    if "whiskers_" not in o.name:
        for edge in bm.edges:
            edge.smooth = edge.calc_face_angle() < 1.09
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def topology():
    totals = {}
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            normals(o)
            if o.name.startswith(N):
                o.data.calc_loop_triangles()
                totals[o.name[len(N) :]] = len(o.data.loop_triangles)
    print("D09 TRI", sum(totals.values()), json.dumps(totals, sort_keys=True))
    return sum(totals.values())


SIDES = (("l", 1), ("r", -1))


def course(names):
    return lambda i, j: names[i]


def rotunda(p, sections, mat, sides=16):
    """z, lateral centre, sagittal centre, two radii, signed ridge at the front."""
    rows = []
    for z, x, y, w, d, rake in sections:
        rows.append([(x + w * sin(a), y - d * cos(a), z + rake * max(cos(a), 0) ** 3) for a in loop(sides)])
    return p.rings(rows, mat, vs=[i / (len(rows) - 1) for i in range(len(rows))])


def dial(p, center, normal, radius, section, mat, n=14):
    normal = Vector(normal).normalized()
    right = Vector((0, 0, 1)).cross(normal).normalized()
    top = normal.cross(right)
    rows = [
        [Vector(center) + radius * (r * (sin(a) * right + cos(a) * top) + t * normal) for a in loop(n)]
        for r, t in section
    ]
    return p.rings(rows, mat)


def socket(p, center, normal, radius, small=False):
    section = [(0.85, -0.34), (1, 0), (0.97, 0.09), (0.81, 0.16), (0.72, 0.14), (0.65, 0.10), (0.45, 0.18)]

    def trim(i, j):
        if i == 3:
            return "Ion" if j % 4 != 0 else "Gasket"
        return ["Gasket", "Edge", "Carbide", "Ion", "Gasket", "Bearing"][i]

    dial(p, center, normal, radius, section, trim, 12 if small else 16)
    axis = Vector(normal).normalized()
    right = Vector((0, 0, 1)).cross(axis).normalized()
    up = axis.cross(right)

    def local(x, y, z):
        q = (Vector((x, y, z)) - Vector(center)) / (1.38 * radius)
        return (0.5 + right.dot(q), 0.5 + up.dot(q))

    signs(p, "Bearing", lambda i: True, local)


def signs(p, key, f, uv):
    """Assign artwork in a local plane to selected patches after modelling."""
    for i, face in enumerate(p.faces):
        if p.slots[p.labels[i]] == key and f(i):
            p.maps[i] = [uv(*p.points[v]) for v in face]
