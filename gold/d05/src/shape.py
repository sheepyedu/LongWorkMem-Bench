"""Closed flat-shaded shells for the calico. All construction coordinates in mm."""

from math import sin, cos, pi, tau, radians, sqrt, atan2
import bpy
import bmesh
from mathutils import Vector as V, Matrix
from mathutils.bvhtree import BVHTree

ROOT = "cat__root"
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))


def linear(hexcode):
    def c(x):
        v = int(x, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return [c(hexcode[i : i + 2]) for i in (0, 2, 4)]


def paint(name, hexcode, rough=0.6, metal=0, coat=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*linear(hexcode), 1)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF").inputs
    p["Base Color"].default_value = m.diffuse_color
    p["Roughness"].default_value = rough
    p["Metallic"].default_value = metal
    p["Coat Weight"].default_value = coat
    p["Coat Roughness"].default_value = 0.18
    return m


palette = {
    "Ivory": ("fff1d9", 0.75),
    "Persimmon": ("e17b32", 0.67),
    "Ink": ("38333e", 0.69),
    "Apricot": ("f6a64c", 0.68),
    "Burnt": ("ae4826", 0.69),
    "Slate": ("544758", 0.7),
    "Milk": ("fff8e8", 0.72),
    "Honey": ("ffcc84", 0.72),
    "Cinnamon": ("b96d50", 0.72),
    "Ear": ("ec8e80", 0.59),
    "Rose": ("be5d57", 0.6),
    "Peach": ("ffc6a2", 0.63),
    "Nose": ("d86864", 0.43, 0, 0.14),
    "Nose edge": ("883e44", 0.52),
    "Nose light": ("ffa59c", 0.51),
    "Lash": ("251e27", 0.64),
    "Lid": ("ffd2a0", 0.6),
    "Mouth": ("6a3934", 0.68),
    "Whisker": ("76504a", 0.66),
    "Toe": ("c4805a", 0.72),
    "Copper": ("ce804f", 0.30, 0.78, 0.2),
    "Polished": ("fbb05f", 0.26, 0.73, 0.35),
    "Enamel": ("167574", 0.25, 0.19, 0.5),
    "Verdigris": ("10464c", 0.42, 0.3),
    "Brass": ("ed9750", 0.27, 0.83, 0.24),
    "Slot": ("421f25", 0.54, 0.33),
}


def mat(name):
    return bpy.data.materials.get(name) or paint(name, *palette[name])


def group(name):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def obj(role):
    return bpy.data.objects[ROOT + "__" + role]


def angles(n):
    return [i * tau / n for i in range(n)]


def axis(tangent, ref=Z):
    t = V(tangent).normalized()
    if abs(ref.dot(t)) > 0.99:
        ref = X
    u = ref.cross(t).normalized()
    return u, t.cross(u).normalized()


def flatten(direction):
    return direction.normalized() if direction.length else V((0, 0, 1))


class Shell:
    def __init__(self, name, transform=lambda v: v):
        self.name = name
        self.v = []
        self.f = []
        self.ink = []
        self.transform = transform

    def layer(self, coords):
        start = len(self.v)
        self.v.extend([self.transform(V(loc)) for loc in coords])
        return list(range(start, len(self.v)))

    def face(self, face, mark):
        self.f.append(face)
        self.ink.append(mark)

    def join(self, a, b, mark):
        n = len(a)
        for j in range(n):
            k = (j + 1) % n
            self.face([a[j], a[k], b[k], b[j]], mark(j) if callable(mark) else mark)

    def loft(self, profiles, mark, first=None, last=None, loop=False):
        rings = [self.layer(row) for row in profiles]
        for i in range(len(rings) - int(not loop)):
            self.join(
                rings[i], rings[(i + 1) % len(rings)], (lambda j: mark(i, j)) if callable(mark) else mark
            )
        if not loop:
            self.face(rings[0][::-1], first or (mark(0, 0) if callable(mark) else mark))
            self.face(rings[-1], last or (mark(len(rings) - 2, 0) if callable(mark) else mark))
        return rings

    def taper(self, line, radii, n, mark, up=Z, aspect=1, twist=0):
        p = [V(q) for q in line]
        frames = []
        for i, q in enumerate(p):
            t = (p[min(i + 1, len(p) - 1)] - p[max(0, i - 1)]).normalized()
            if not i:
                u, v = axis(t, up)
            else:
                u = (u - t * u.dot(t)).normalized()
                v = t.cross(u)
            frames.append(
                [q + radii[i] * (u * cos(a + twist) + v * sin(a + twist) * aspect) for a in angles(n)]
            )
        return self.loft(frames, mark)

    def ellipsoid(self, c, r, n, levels, mark):
        frames = []
        for z in levels:
            frames.append(
                [
                    (
                        c[0] + r[0] * sqrt(1 - z * z) * sin(a),
                        c[1] - r[1] * sqrt(1 - z * z) * cos(a),
                        c[2] + r[2] * z,
                    )
                    for a in angles(n)
                ]
            )
        self.loft(frames, mark)

    def tree(self):
        return BVHTree.FromPolygons(self.v, self.f)

    def commit(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata([v * 0.001 for v in self.v], [], self.f)
        mesh.update()
        names = list(dict.fromkeys(self.ink))
        for name in names:
            mesh.materials.append(mat(name))
        for poly, name in zip(mesh.polygons, self.ink):
            poly.material_index = names.index(name)
            poly.use_smooth = False
        if mesh.validate(verbose=True):
            raise ValueError("Invalid topology on " + self.name)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        # Each island is an oriented solid, including small face details.
        left = set(bm.faces)
        while left:
            start = left.pop()
            stack = [start]
            island = []
            while stack:
                f = stack.pop()
                island.append(f)
                for edge in f.edges:
                    for other in edge.link_faces:
                        if other in left:
                            left.remove(other)
                            stack.append(other)
            origin = island[0].verts[0].co.copy()
            v = sum(f.calc_area() * f.normal.dot(f.calc_center_median() - origin) for f in island)
            if v < 0:
                bmesh.ops.reverse_faces(bm, faces=island)
        bm.normal_update()
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges), self.name
        assert all(f.calc_area() > 1e-13 for f in bm.faces), self.name
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        o = bpy.data.objects.new(ROOT + "__" + self.name, mesh)
        group("01   Yuzu   /   Calico").objects.link(o)
        o.parent = bpy.data.objects[ROOT]
        return o


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.length_unit = "METERS"
    sc.unit_settings.scale_length = 1.0
    root = bpy.data.objects.new(ROOT, None)
    group("01   Yuzu   /   Calico").objects.link(root)
    root.empty_display_size = 0.028
    return root


def count():
    return {
        o.name.split("__")[-1]: sum(len(f.vertices) - 2 for f in o.data.polygons)
        for o in bpy.data.objects[ROOT].children_recursive
        if o.type == "MESH"
    }
