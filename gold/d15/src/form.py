"""Yukino • winter court. Parametric tailoring in mm, Z up, -Y toward the portrait camera."""

from math import sin, cos, pi, tau
from mathutils import Vector, Matrix
from mathutils.geometry import tessellate_polygon
import bpy
from collections import defaultdict

ROOT = "yukino__root"
V = Vector
Z = (0, 0, 1)
F = (0, -1, 0)
S = (1, 0, 0)


def polar(a, r, z, ratio=1):
    return (r * sin(a), -ratio * r * cos(a), z)


def knots(n):
    return (i / (n - 1) for i in range(n))


def clamp(x):
    return max(0, min(1, x))


def cubic(a, b, c, d, t):
    return 0.5 * (
        (2 * b)
        + (-a + c) * t
        + (2 * a - 5 * b + 4 * c - d) * t * t
        + (-a + 3 * b - 3 * c + d) * t**3
    )


def smooth(pts, n):
    p = [V(q) for q in pts]
    out = []
    for x in knots(n):
        i = min(len(p) - 2, int(x * (len(p) - 1)))
        out.append(
            cubic(
                p[max(i - 1, 0)],
                p[i],
                p[i + 1],
                p[min(i + 2, len(p) - 1)],
                x * (len(p) - 1) - i,
            )
        )
    return out


def mirror(pts, s):
    return [(s * x, y, z) for x, y, z in pts]


def value(v, t):
    if callable(v):
        return v(t)
    if not isinstance(v, (list, tuple)):
        return v
    i = min(len(v) - 2, int(t * (len(v) - 1)))
    return v[i] + (v[i + 1] - v[i]) * (t * (len(v) - 1) - i)


def obj(k):
    return bpy.data.objects[ROOT + "__" + k]


class Part:
    """Closed components with explicit ring order, panel piping and deformation zones."""

    def __init__(self, role, zone=None):
        self.name = role
        self.verts = []
        self.faces = []
        self.mats = []
        self.flat = []
        self.marks = defaultdict(list)
        self.zone = zone or role
        self.start = 0

    def add(self, p):
        i = len(self.verts)
        self.verts.append(V(p))
        self.marks[self.zone].append(i)
        return i

    def poly(self, indices, m, flat=False):
        self.faces.append(list(indices))
        self.mats.append(m)
        self.flat.append(flat)

    def orient(self, start):
        origin = self.verts[self.faces[start][0]]
        vol = 0.0
        for f in self.faces[start:]:
            a = self.verts[f[0]] - origin
            for j in range(1, len(f) - 1):
                vol += a.dot(
                    (self.verts[f[j]] - origin).cross(self.verts[f[j + 1]] - origin)
                )
        if abs(vol) < 1e-6:
            raise ValueError((self.name, "flat component", start, vol))
        if vol < 0:
            for f in self.faces[start:]:
                f.reverse()

    def rings(self, rr, m, loop=False, facets=False):
        first = len(self.faces)
        ids = [[self.add(p) for p in row] for row in rr]
        count = len(ids)
        for j in range(count if loop else count - 1):
            a, b = ids[j], ids[(j + 1) % count]
            n = max(len(a), len(b))
            for i in range(n):
                k = (i + 1) % n
                face = ([a[0]] if len(a) == 1 else [a[i], a[k]]) + (
                    [b[0]] if len(b) == 1 else [b[k], b[i]]
                )
                self.poly(face, m(j, i) if callable(m) else m, facets)
        if not loop:
            if len(ids[0]) > 2:
                self.poly(reversed(ids[0]), m(0, 0) if callable(m) else m, True)
            if len(ids[-1]) > 2:
                self.poly(ids[-1], m(count - 2, 0) if callable(m) else m, True)
        self.orient(first)

    def lathe(self, profile, m, n=16, x=0, y=0, loop=False, modify=None, facets=False):
        rr = []
        for j, section in enumerate(profile):
            z, w, d = section[:3]
            X = x + (section[3] if len(section) > 3 else 0)
            Y = y + (section[4] if len(section) > 4 else 0)
            row = []
            for i in range(n if w else 1):
                a = tau * i / n
                point = V((X + w * sin(a), Y - d * cos(a), z))
                row.append(modify(point, a, j) if modify else point)
            rr.append(row)
        self.rings(rr, m, loop, facets)

    def pearl(self, p, r, m, n=8, latitudes=4, rot=None, facets=False):
        center = V(p)
        rot = rot or Matrix.Identity(3)
        if isinstance(r, (int, float)):
            r = (r, r, r)
        rr = []
        for j in range(latitudes + 1):
            h = (j / latitudes - 0.5) * pi
            rr.append(
                [
                    center
                    + rot
                    @ V(
                        (
                            r[0] * cos(h) * sin(tau * i / n),
                            -r[1] * cos(h) * cos(tau * i / n),
                            r[2] * sin(h),
                        )
                    )
                    for i in range(n if 0 < j < latitudes else 1)
                ]
            )
        self.rings(rr, m, facets=facets)

    def stroke(
        self,
        points,
        width,
        depth,
        m,
        n=6,
        face=F,
        samples=None,
        twist=0,
        loop=False,
        facets=False,
    ):
        pts = smooth(points, samples) if samples else list(map(V, points))
        rr = []
        previous = None
        for i, p in enumerate(pts):
            t = i / (len(pts) if loop else len(pts) - 1)
            a = pts[i - 1] if loop or i else p
            b = pts[(i + 1) % len(pts)] if loop or i < len(pts) - 1 else p
            tangent = (b - a).normalized()
            front = V(value(face, t) if callable(face) else face)
            u = tangent.cross(front)
            if u.length < 0.001:
                u = tangent.orthogonal()
            u.normalize()
            if previous is not None and u.dot(previous) < 0:
                u.negate()
            previous = u.copy()
            u = Matrix.Rotation(value(twist, t), 3, tangent) @ u
            v = tangent.cross(u).normalized()
            w = value(width, t)
            d = value(depth, t) if depth is not None else w
            rr.append(
                [
                    p
                    + u * float(w * cos(tau * k / n))
                    + v * float(d * sin(tau * k / n))
                    for k in range(n if w > 0 else 1)
                ]
            )
        self.rings(rr, m, loop, facets)

    def tile(self, rows, offset, m, edge=None, lining=None):
        # First sheet is the face fabric. Its solid rim and inner lining share welded boundary loops.
        first = len(self.faces)
        a = [[self.add(p) for p in line] for line in rows]
        h = len(a)
        w = len(a[0])
        if isinstance(offset, (float, int)):

            def interlining(j, i):
                def v(y, x):
                    return V(rows[min(h - 1, max(0, y))][min(w - 1, max(0, x))])

                normal = (
                    (v(j, i + 1) - v(j, i - 1))
                    .cross(v(j + 1, i) - v(j - 1, i))
                    .normalized()
                )
                return v(j, i) + normal * offset

            b = [[self.add(interlining(j, i)) for i in range(w)] for j in range(h)]
        else:
            b = [
                [
                    self.add(V(p) + V(offset(V(p)) if callable(offset) else offset))
                    for p in line
                ]
                for line in rows
            ]
        for j in range(h - 1):
            for i in range(w - 1):
                col = m(j, i) if callable(m) else m
                for sheet, back in [(a, False), (b, True)]:
                    q = [
                        sheet[j][i],
                        sheet[j][i + 1],
                        sheet[j + 1][i + 1],
                        sheet[j + 1][i],
                    ]
                    if isinstance(offset, (int, float)):
                        for tri in ((q[0], q[1], q[2]), (q[2], q[3], q[0])):
                            self.poly(
                                tri[::-1] if back else tri,
                                (lining or col) if back else col,
                            )
                    else:
                        self.poly(
                            q[::-1] if back else q, (lining or col) if back else col
                        )

        def boundary(g):
            return (
                g[0]
                + [v[-1] for v in g[1:-1]]
                + g[-1][::-1]
                + [v[0] for v in g[-2:0:-1]]
            )

        A, B = map(boundary, (a, b))
        for i in range(len(A)):
            self.poly(
                [A[i], A[i - 1], B[i - 1], B[i]],
                edge or (m(0, 0) if callable(m) else m),
                True,
            )
        self.orient(first)

    def plaque(self, xy, at, u, v, depth, m, edge=None):
        first = len(self.faces)
        u = V(u)
        v = V(v)
        normal = u.cross(v).normalized()
        pairs = []
        for sign in (1, -1):
            pairs.append(
                [
                    self.add(V(at) + u * x + v * y + normal * (depth * 0.5 * sign))
                    for x, y in xy
                ]
            )
        a, b = pairs
        for i, j, k in tessellate_polygon([[V((x, y, 0)) for x, y in xy]]):
            self.poly([a[i], a[j], a[k]], m, True)
            self.poly([b[k], b[j], b[i]], m, True)
        for i in range(len(xy)):
            self.poly([a[i], a[i - 1], b[i - 1], b[i]], edge or m, True)
        self.orient(first)

    def finish(self):
        full = ROOT + "__" + self.name
        mesh = bpy.data.meshes.new(full + " • surface")
        mesh.from_pydata([tuple(v * 0.001) for v in self.verts], [], self.faces)
        mesh.update()
        ob = bpy.data.objects.new(full, mesh)
        bpy.data.collections["Yukino • atelier"].objects.link(ob)
        ob.parent = bpy.data.objects[ROOT]
        slots = list(dict.fromkeys(self.mats))
        for mat in slots:
            if mat not in bpy.data.materials:
                white = bpy.data.materials.new(mat)
                white.diffuse_color = (0.83, 0.86, 0.91, 1)
                white.use_nodes = True
                white.node_tree.nodes.get("Principled BSDF").inputs[
                    "Base Color"
                ].default_value = white.diffuse_color
            mesh.materials.append(bpy.data.materials[mat])
        for f, mat, flat in zip(mesh.polygons, self.mats, self.flat, strict=True):
            f.material_index = slots.index(mat)
            f.use_smooth = not flat
        for name, indices in self.marks.items():
            ob.vertex_groups.new(name="cut:" + name).add(indices, 1.0, "REPLACE")
        return ob


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def new_form():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    col = collection("Yukino • atelier")
    root = bpy.data.objects.new(ROOT, None)
    root.empty_display_type = "CIRCLE"
    root.empty_display_size = 0.17
    col.objects.link(root)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1
    bpy.context.scene.render.fps = 24


def count():
    return {
        o.name.split("__")[-1]: sum(len(p.vertices) - 2 for p in o.data.polygons)
        for o in bpy.data.objects
        if o.type == "MESH" and o.name.startswith(ROOT + "__")
    }
