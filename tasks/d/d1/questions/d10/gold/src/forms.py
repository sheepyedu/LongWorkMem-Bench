"""Procedural modelling primitives. The design grid is in millimetres."""

import bpy
import bmesh
from math import pi, sin, cos, radians, tau, sqrt, exp, copysign, atan2
from mathutils import Vector as V, Matrix, Quaternion

X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))


def signpow(x, p):
    return copysign(abs(x) ** p, x)


def collection(name):
    if name not in bpy.data.collections:
        bpy.context.scene.collection.children.link(bpy.data.collections.new(name))
    return bpy.data.collections[name]


def object_in(name, data, coll, parent=None):
    o = bpy.data.objects.new(name, data)
    collection(coll).objects.link(o)
    o.parent = parent
    return o


def rgb(c):
    if not isinstance(c, str):
        return tuple(c)

    def l(t):
        a = int(t, 16) / 255
        return a / 12.92 if a <= 0.04045 else ((a + 0.055) / 1.055) ** 2.4

    return tuple(l(c[i : i + 2]) for i in (0, 2, 4))


def paint(name, color, rough=0.46, metal=0, coat=0, glow=0, skin=0, velvet=0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF").inputs
    m.diffuse_color = (*rgb(color), 1)
    for k, v in [
        ("Base Color", m.diffuse_color[:]),
        ("Roughness", rough),
        ("Metallic", metal),
        ("Coat Weight", coat),
        ("Coat Roughness", 0.15),
        ("Subsurface Weight", skin),
        ("Subsurface Scale", 0.004),
        ("Sheen Weight", velvet),
        ("Sheen Roughness", 0.48),
    ]:
        p[k].default_value = v
    if glow:
        p["Emission Color"].default_value = m.diffuse_color[:]
        p["Emission Strength"].default_value = glow
    return m


def path(points, sub=3):
    # Cubic interpolation, with reflected endpoints for natural tangents.
    p = list(map(V, points))
    q = [2 * p[0] - p[1], *p, 2 * p[-1] - p[-2]]
    result = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1 : i + 3]
        for j in range(sub):
            t = j / sub
            result.append(
                b + 0.5 * t * ((-a + c) + t * ((2 * a - 5 * b + 4 * c - d) + t * (-a + 3 * b - 3 * c + d)))
            )
    return result + [p[-1]]


class Surface:
    def __init__(self):
        self.v = []
        self.f = []
        self.uv = []
        self.m = []
        self.flat = []
        self.mats = []
        self.charts = 0

    def polygon(self, f, m, uv=None, flat=False):
        if m not in self.mats:
            self.mats.append(m)
        self.m.append(self.mats.index(m))
        self.f.append(tuple(f))
        self.flat.append(flat)
        self.uv.append((self.charts, uv))

    def loft(self, rings, mat, closed=False, flat=False):
        """Loft open chains between two point caps or sweep a closed section."""
        n = max(map(len, rings))
        ids = []
        for ring in rings:
            assert len(ring) in (1, n)
            ids.append(list(range(len(self.v), len(self.v) + len(ring))))
            self.v.extend(map(V, ring))
        start = len(self.f)
        length = len(ids) if closed else len(ids) - 1
        for i in range(length):
            bottom = ids[i]
            top = ids[(i + 1) % len(ids)]
            for j in range(n):
                a = j / n
                b = (j + 1) / n
                c = i / length
                d = (i + 1) / length
                k = (j + 1) % n
                if len(bottom) == 1:
                    f = (bottom[0], top[k], top[j])
                    uv = (((a + b) / 2, c), (b, d), (a, d))
                elif len(top) == 1:
                    f = (bottom[j], bottom[k], top[0])
                    uv = ((a, c), (b, c), ((a + b) / 2, d))
                else:
                    f = (bottom[j], bottom[k], top[k], top[j])
                    uv = ((a, c), (b, c), (b, d), (a, d))
                m = mat(i, j, sum((self.v[t] for t in f), V()) / len(f)) if callable(mat) else mat
                self.polygon(f, m, uv, flat)
        # Keep outward winding for reflected profiles as well as curved parts.
        ref = self.v[ids[0][0]]
        vol = 0
        for f in self.f[start:]:
            a, b, c = (self.v[k] - ref for k in f[:3])
            vol += a.dot(b.cross(c))
            if len(f) == 4:
                vol += a.dot(c.cross(self.v[f[3]] - ref))
        if vol < 0:
            for i in range(start, len(self.f)):
                self.f[i] = self.f[i][::-1]
                idx, uv = self.uv[i]
                self.uv[i] = (idx, [(1 - x, y) for x, y in reversed(uv)])
        self.charts += 1

    def profile(self, sections, m, n=18, power=1, warp=None, flat=False):
        rings = []
        for i, (x, y, z, w, h) in enumerate(sections):
            row = []
            for j in range(n if w and h else 1):
                a = tau * j / n
                v = V((x + signpow(sin(a), power) * w, y - signpow(cos(a), power) * h, z))
                row.append(warp(v, i, a) if warp else v)
            rings.append(row)
        self.loft(rings, m, flat=flat)

    def jewel(self, origin, radii, m, n=12, r=7, p=1, rot=None, flat=False):
        rings = []
        for i in range(r + 1):
            lat = pi * (i / r - 0.5)
            row = []
            for j in range(n if 0 < i < r else 1):
                a = tau * j / n
                q = V(
                    (
                        radii[0] * signpow(sin(a) * cos(lat), p),
                        -radii[1] * signpow(cos(a) * cos(lat), p),
                        radii[2] * signpow(sin(lat), p),
                    )
                )
                row.append(V(origin) + (rot @ q if rot else q))
            rings.append(row)
        self.loft(rings, m, flat=flat)

    def cord(self, points, widths, m, n=7, sub=1, flat=False):
        pts = path(points, sub)
        r = (
            [widths] * len(pts)
            if isinstance(widths, (float, int))
            else [v.x for v in path([(w, 0, 0) for w in widths], sub)]
        )
        tangent = (pts[1] - pts[0]).normalized()
        u = tangent.orthogonal().normalized()
        rings = [[pts[0] - tangent * r[0] * 0.44]]
        for i, center in enumerate(pts):
            d = (pts[min(len(pts) - 1, i + 1)] - pts[max(0, i - 1)]).normalized()
            u = (u - u.dot(d) * d).normalized()
            v = d.cross(u)
            rings.append(
                [center + max(0.04, r[i]) * (cos(tau * j / n) * u + sin(tau * j / n) * v) for j in range(n)]
            )
            tangent = d
        rings.append([pts[-1] + tangent * r[-1] * 0.44])
        self.loft(rings, m, flat=flat)

    def ring(self, center, axes, section, mat, n=24, rot=None):
        rings = []
        for delta, height in section:
            row = []
            for j in range(n):
                a = tau * j / n
                v = V((sin(a) * (axes[0] + delta), -cos(a) * (axes[1] + delta), height))
                row.append(V(center) + (rot @ v if rot else v))
            rings.append(row)
        self.loft(rings, mat, closed=True)

    def build(self, name, coll, parent=None, scale=1, flat=False, uv=True):
        mesh = bpy.data.meshes.new(name + " • shell")
        mesh.from_pydata([p * (scale * 0.001) for p in self.v], [], self.f)
        for mat in self.mats:
            mesh.materials.append(mat)
        count = max(1, int(self.charts**0.5 + 0.9999))
        if uv:
            layer = mesh.uv_layers.new(name="Atelier")
        for i, poly in enumerate(mesh.polygons):
            poly.material_index = self.m[i]
            poly.use_smooth = not (self.flat[i] or flat)
            if uv:
                tile, coords = self.uv[i]
                for loop, (x, y) in zip(poly.loop_indices, coords):
                    layer.data[loop].uv = (
                        (tile % count + 0.025 + 0.95 * x) / count,
                        (tile // count + 0.025 + 0.95 * y) / count,
                    )
        mesh.update()
        return object_in(name, mesh, coll, parent)
