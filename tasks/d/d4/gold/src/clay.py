"""Petit Four. Mesh workshop for Blender 4.2.5, dimensions in millimetres."""

import bpy
import bmesh
from math import sin, cos, pi, tau, radians, sqrt
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
from pathlib import Path
import json
import shutil

SCENE = "/workspace/scene/scene.blend"
HISTORY = "/workspace/history/series_v1.blend"
M = 0.001
FLAVOURS = ("Fraise", "Matcha", "Sel marin", "Caramel", "Cassis", "Astre")
CREAM = (0.86, 0.78, 0.68)
ICE = (0.58, 0.78, 0.74)


def select(parts):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]


def save():
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=SCENE, compress=True)


def rgb(chip):
    if not isinstance(chip, str):
        return tuple(chip)

    def linear(t):
        v = int(t, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return tuple(linear(chip[i : i + 2]) for i in (0, 2, 4))


def finish(m, chip, rough=0.32, metal=0, *, coat=0, light=0, alpha=1, transmit=0):
    bs = m.node_tree.nodes["Principled BSDF"].inputs
    color = (*rgb(chip), 1)
    for k, v in {
        "Base Color": color,
        "Roughness": rough,
        "Metallic": metal,
        "Alpha": alpha,
        "Transmission Weight": transmit,
        "Coat Weight": coat,
        "Coat Roughness": 0.18,
        "Emission Strength": light,
        "Emission Color": color if light else (0, 0, 0, 1),
    }.items():
        bs[k].default_value = v
    m.diffuse_color = (*color[:3], alpha)
    m.roughness = rough
    m.metallic = metal


def clay(name, chip, rough=0.32, metal=0, **kw):
    if m := bpy.data.materials.get(name):
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    finish(m, chip, rough, metal, **kw)
    return m


def angles(n, phase=0):
    return [i * tau / n + phase for i in range(n)]


def miter(v, power):
    return (1 if v > 0 else -1) * abs(v) ** power


def get(i):
    return bpy.data.objects[f"FIG-{i:02d}"]


def group(root):
    return [o for o in root.children_recursive if o.type == "MESH"]


def piece(root, role):
    return bpy.data.objects[root.name + "__" + role]


def post(root, obj):
    root.users_collection[0].objects.link(obj)
    obj.parent = root
    return obj


def triangles(objects):
    return sum(len(p.vertices) - 2 for obj in objects for p in obj.data.polygons)


def unwrap(parts):
    select(parts)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=radians(59), island_margin=0.006, area_weight=0.25)
    bpy.ops.object.mode_set(mode="OBJECT")
    for obj in parts:
        assert obj.data.uv_layers.active, obj.name
    bpy.ops.object.select_all(action="DESELECT")


class Piece:
    """A named, closed mesh assembled from individual cast elements."""

    def __init__(self, root, role):
        self.root = root
        self.role = role
        self.v, self.f, self.m, self.smooth = [], [], [], []

    def add(self, face, m, smooth=True):
        self.f.append(list(face))
        self.m.append(m)
        self.smooth.append(smooth)

    def loft(self, rows, m, loop=False, sharp=(), flat=False):
        start = len(self.v)
        n, h = len(rows[0]), len(rows)
        for row in rows:
            assert len(row) == n
            self.v.extend(row)

        def at(i, j):
            return start + (i % h) * n + j % n

        def mat(i, j):
            if callable(m):
                return m(i, j)
            if isinstance(m, (list, tuple)):
                return m[i]
            return m

        for i in range(h if loop else h - 1):
            for j in range(n):
                self.add(
                    [at(i, j), at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)],
                    mat(i, j),
                    not flat and i not in sharp,
                )
        if not loop:
            self.add([at(0, j) for j in reversed(range(n))], mat(0, 0), False)
            self.add([at(-1, j) for j in range(n)], mat(h - 2, 0), False)

    def spin(self, section, m, n=16, power=1, offset=(0, 0, 0), rot=None, **kw):
        origin = Vector(offset)
        rows = []
        for row in section:
            z, x = row[:2]
            y = row[2] if len(row) > 2 else x
            dy = row[3] if len(row) > 3 else 0
            ring = []
            for a in angles(n):
                u = Vector((x * miter(sin(a), power), dy - y * miter(cos(a), power), z))
                ring.append(origin + (rot @ u if rot else u))
            rows.append(ring)
        self.loft(rows, m, **kw)

    def egg(self, center, scale, m, n=10, h=5, rot=None, power=1):
        x, y, z = scale
        self.spin(
            [
                (z * sin(t), x * cos(t), y * cos(t))
                for t in [-1.31 + 2.62 * j / (h - 1) for j in range(h)]
            ],
            m,
            n,
            power,
            center,
            rot,
        )

    def tube(self, path, r, m, n=6, loop=False, normal=None):
        p = list(map(Vector, path))
        rows = []
        axis = Vector(normal) if normal else None
        for i, point in enumerate(p):
            a = p[i - 1] if i or loop else point
            b = p[(i + 1) % len(p)] if i + 1 < len(p) or loop else point
            d = (b - a).normalized()
            if axis is None:
                axis = d.orthogonal()
            y = d.cross(axis).normalized()
            axis = y.cross(d).normalized()
            w = r[i] if isinstance(r, (tuple, list)) else r
            rows.append([point + w * (axis * cos(t) + y * sin(t)) for t in angles(n)])
        self.loft(rows, m, loop=loop)

    def badge(self, outline, front, back, m, flat=False):
        """Raise a silhouette normal to -Y with optional conformal depth."""

        def row(f):
            return [(x, f(x, z) if callable(f) else f, z) for x, z in outline]

        self.loft([row(back), row(front)], m, flat=flat)

    def build(self):
        name = self.root.name + "__" + self.role
        assert name not in bpy.data.objects, name
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([Vector(v) * M for v in self.v], [], self.f)
        mats = list(dict.fromkeys(self.m))
        for mat in mats:
            mesh.materials.append(mat)
        for face, m, s in zip(mesh.polygons, self.m, self.smooth, strict=True):
            face.material_index = mats.index(m)
            face.use_smooth = s
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
        assert all(e.is_contiguous for e in bm.edges), name
        assert min(f.calc_area() for f in bm.faces) > 0, name
        for e in bm.edges:
            if e.calc_face_angle() > radians(65):
                e.smooth = False
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        return post(self.root, bpy.data.objects.new(name, mesh))


def ellipse(x, z, w, h, n=10):
    return [(x + w * cos(t), z + h * sin(t)) for t in angles(n)]


def star(x, z, r, k=0.49, phase=pi / 2):
    return [
        (x + w * cos(t), z + w * sin(t))
        for j, t in enumerate(angles(10, phase))
        for w in [r * (k if j % 2 else 1)]
    ]


def gold():
    return clay("Brushed marzipan gold", "f7ba57", 0.245, 0.90)


def promotion(root):
    p = Piece(root, "ring")
    p.spin([(7.5, 65.10), (5.3, 66.58), (9.7, 66.58)], gold(), 28, loop=True, sharp=(0, 2))
    return p.build()
