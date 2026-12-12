"""Solid modelling for Pip. All drawing dimensions are in millimetres.

Paint a union of orthogonal volumes on a coordinate-compressed lattice.
Only boundary faces are retained. Coalesce coplanar regions, and split
their edges at neighbours' corners so the resulting surface stays welded.
"""

from collections import defaultdict
from itertools import product
import bpy, bmesh
from mathutils import Vector as V
from math import pi, sin, cos, tau, radians

ROOT = "cat__root"
CAT = "01   Pip   /   Tuxedo"
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))


def linear(s):
    def c(k):
        x = int(s[k : k + 2], 16) / 255.0
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return [c(k) for k in (0, 2, 4)]


def paint(name, code, rough=0.55, metal=0, coat=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*linear(code), 1)
    m.use_nodes = True
    inputs = m.node_tree.nodes["Principled BSDF"].inputs
    for key, value in [
        ("Base Color", m.diffuse_color),
        ("Roughness", rough),
        ("Metallic", metal),
        ("Coat Weight", coat),
        ("Coat Roughness", 0.16),
    ]:
        inputs[key].default_value = value
    return m


palette = {
    "Ink": ("212337", 0.47, 0, 0.105),
    "Midnight": ("18192a", 0.5, 0, 0.08),
    "Indigo": ("30314b", 0.49, 0, 0.08),
    "Silk": ("444560", 0.43, 0, 0.12),
    "Cloud": ("fff6e3", 0.49, 0, 0.16),
    "Milk": ("fffdf1", 0.51, 0, 0.15),
    "Cream": ("f2dec9", 0.52),
    "Shadow": ("c2aeab", 0.55),
    "Sable": ("503138", 0.59),
    "Shell": ("ffae91", 0.53),
    "Melon": ("ea776f", 0.54),
    "Poppy": ("c84758", 0.48),
    "Nose": ("ef735f", 0.26, 0, 0.39),
    "Cherry": ("b83d4e", 0.33, 0, 0.35),
    "Nose glint": ("ffb496", 0.29, 0, 0.36),
    "Tongue": ("ff8580", 0.38, 0, 0.27),
    "Whisker": ("e1c4af", 0.46),
    "Toe": ("bc9487", 0.55),
    "Liner": ("100e1d", 0.33, 0, 0.26),
    "Jet": ("181321", 0.21, 0, 0.49),
    "Amber": ("f6a72d", 0.25, 0.08, 0.46),
    "Caramel": ("ac4b1e", 0.29, 0.05, 0.45),
    "Lemon": ("ffe782", 0.25, 0.12, 0.46),
    "Catchlight": ("ffffff", 0.15, 0, 0.45),
    "Glacier": ("92e9df", 0.24, 0, 0.5),
    "Copper": ("cf7850", 0.31, 0.79, 0.33),
    "Sun": ("ffd678", 0.19, 0.65, 0.42),
    "Gilt": ("eaa14b", 0.28, 0.77, 0.29),
    "Patina": ("8c462a", 0.32, 0.69),
    "Ribbon": ("c73037", 0.35, 0.12, 0.29),
    "Scarlet": ("f44a38", 0.27, 0.13, 0.37),
    "Verdigris": ("167678", 0.31, 0.12, 0.36),
    "Keyhole": ("3a2131", 0.43, 0.27),
}


def group(name):
    if name not in bpy.data.collections:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return bpy.data.collections[name]


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.length_unit = "METERS"
    sc.unit_settings.scale_length = 1
    root = bpy.data.objects.new(ROOT, None)
    group(CAT).objects.link(root)
    root.empty_display_size = 0.025


def obj(role):
    return bpy.data.objects[ROOT + "__" + role]


def meshes():
    return sorted(
        [o for o in bpy.data.objects[ROOT].children_recursive if o.type == "MESH"], key=lambda o: o.name
    )


def count():
    return {o.name.split("__")[-1]: sum(len(f.vertices) - 2 for f in o.data.polygons) for o in meshes()}


def rectangles(plane):
    # Each entry is a unit lattice cell, not necessarily square in world space.
    for x, y in sorted(plane, key=lambda p: (p[1], p[0])):
        if (x, y) not in plane:
            continue
        ink = plane[x, y]
        u = x + 1
        while plane.get((u, y)) == ink:
            u += 1
        v = y + 1
        while all(plane.get((i, v)) == ink for i in range(x, u)):
            v += 1
        for t in product(range(x, u), range(y, v)):
            del plane[t]
        yield ink, [(x, y), (u, y), (u, v), (x, v)]


class Solid:
    def __init__(self, name, side=1, origin=(0, 0, 0)):
        self.name = name
        self.sign = side
        self.origin = origin
        self.boxes = []

    def box(self, x0, x1, y0, y1, z0, z1, color):
        if self.sign == -1:
            x0, x1 = -x1, -x0
        coords = ((x0, x1), (y0, y1), (z0, z1))
        assert all(a < b for a, b in coords), (self.name, coords)
        self.boxes.append((tuple((a + p, b + p) for (a, b), p in zip(coords, self.origin)), color))

    def stain(self, *args):
        self.box(*args[:-1], "." + args[-1])

    def slab(self, width, front, back, bottom, top, inset, ink, x=0):
        # One voxel step trimmed off the four corners.
        self.box(x - width + inset, x + width - inset, front, back, bottom, top, ink)
        self.box(x - width, x + width, front + inset, back - inset, bottom, top, ink)

    def patch(self, x0, x1, z0, z1, near, far, m):
        self.box(x0, x1, near, far, z0, z1, m)

    def hull(self):
        grid = [sorted({n for box, _ in self.boxes for n in box[d]}) for d in range(3)]
        look = [{x: i for i, x in enumerate(arr)} for arr in grid]
        cells = {}
        for box, color in self.boxes:
            for t in product(*(range(a[l], a[h]) for a, (l, h) in zip(look, box))):
                if color is None:
                    cells.pop(t, None)
                elif color.startswith("."):
                    if t in cells:
                        cells[t] = color[1:]
                else:
                    cells[t] = color
        planes = defaultdict(dict)
        for t, color in cells.items():
            for d in range(3):
                u, v = (d + 1) % 3, (d + 2) % 3
                for side in (-1, 1):
                    adjacent = list(t)
                    adjacent[d] += side
                    if tuple(adjacent) not in cells:
                        planes[d, t[d] + int(side > 0), side][t[u], t[v]] = color
        patches = []
        for (d, level, side), plane in sorted(planes.items()):
            for color, corners in rectangles(plane):
                points = []
                for a, b in corners[::side]:
                    uv = [level, a, b]
                    points.append(tuple(grid[j][uv[(j - d) % 3]] for j in range(3)))
                patches.append((color, points))
        return patches

    def build(self):
        patches = self.hull()
        lines = defaultdict(set)

        def key(p, j):
            return (j, p[(j + 1) % 3], p[(j + 2) % 3])

        for _, loop in patches:
            for p in loop:
                for j in range(3):
                    lines[key(p, j)].add(p[j])
        vertices = {}
        faces = []
        mats = []
        ids = []

        def index(p):
            return vertices.setdefault(p, len(vertices))

        def face(loop, m):
            if m not in mats:
                mats.append(m)
            faces.append(tuple(index(p) for p in loop))
            ids.append(mats.index(m))

        for material, corners in patches:
            pts = []
            for p, q in zip(corners, corners[1:] + corners[:1]):
                j = next(i for i in range(3) if p[i] != q[i])
                lo, hi = sorted((p[j], q[j]))
                pts.append(p)
                for val in sorted(lines[key(p, j)], reverse=p[j] > q[j]):
                    if lo < val < hi:
                        pts.append(p[:j] + (val,) + p[j + 1 :])
            if len(pts) == 4:
                face(pts, material)
            else:
                # A centre fan avoids collinear triangles along long split edges.
                center = tuple((p + q) * 0.5 for p, q in zip(corners[0], corners[2]))
                for i, p in enumerate(pts):
                    face((pts[i - 1], p, center), material)
        me = bpy.data.meshes.new("Pip • " + self.name)
        me.from_pydata([V(p) * 0.001 for p in vertices], [], faces)
        for name in mats:
            me.materials.append(bpy.data.materials.get(name) or paint(name, *palette[name]))
        for f, i in zip(me.polygons, ids):
            f.material_index = i
        me.update()
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.normal_update()
        bmesh.ops.dissolve_limit(
            bm, angle_limit=0.02, verts=list(bm.verts), edges=list(bm.edges), delimit={"MATERIAL"}
        )
        bm.normal_update()
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], ngon_method="BEAUTY")
        bm.normal_update()
        bm.to_mesh(me)
        me.update()
        me.calc_loop_triangles()
        small = [
            (t.index, [list(me.vertices[i].co) for i in t.vertices])
            for t in me.loop_triangles
            if t.area < 1e-9
        ]
        assert not small, (self.name, "degenerate", small[:3])
        bad = [tuple(round(c * 1000, 2) for c in v.co) for v in bm.verts if not v.is_manifold]
        assert not bad, (self.name, "ambiguous corner", bad[:12])
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges), self.name
        assert bm.calc_volume(signed=True) > 0, self.name
        assert all(max(abs(c) for c in f.normal) > 0.99999 for f in bm.faces), self.name
        bm.free()
        ob = bpy.data.objects.new(ROOT + "__" + self.name, me)
        group(CAT).objects.link(ob)
        ob.parent = bpy.data.objects[ROOT]
        return ob
