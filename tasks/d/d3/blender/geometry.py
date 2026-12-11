"""Measurements on the evaluated mesh boundary, in meters."""

from dataclasses import dataclass
from hashlib import sha256
import json
from math import fsum, hypot, isfinite

from mathutils import Vector
from mathutils.bvhtree import BVHTree

EPS = 1e-6
DENSITY = {
    "base": 7800, "counterweight": 7800, "joint_elbow": 8500, "joint_wrist": 8500,
    "arm_lower": 2700, "arm_upper": 2700, "shade": 2700, "bulb": 2700,
}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def numbers(values, places=8):
    return [round(float(value), places) for value in values]


def box(vertices):
    return [[min(v[i] for v in vertices) for i in range(3)],
            [max(v[i] for v in vertices) for i in range(3)]]


def mesh_moments(vertices, triangles):
    """Signed tetrahedron integration about a nearby origin using float64 sums."""
    origin = vertices[0]
    local = [tuple(v[i] - origin[i] for i in range(3)) for v in vertices]
    terms = []
    for i, j, k in triangles:
        a, b, c = local[i], local[j], local[k]
        volume = fsum((a[0] * (b[1]*c[2]-b[2]*c[1]),
                       a[1] * (b[2]*c[0]-b[0]*c[2]),
                       a[2] * (b[0]*c[1]-b[1]*c[0]))) / 6
        terms.append((volume, tuple(volume * (a[h]+b[h]+c[h]) / 4 for h in range(3))))
    volume = fsum(t[0] for t in terms)
    center = [origin[i] + fsum(t[1][i] for t in terms) / volume for i in range(3)] if abs(volume) > 1e-12 else None
    return volume, center


def topology(triangles):
    edges = {}
    for face in triangles:
        for i, j in zip(face, (*face[1:], face[0])):
            edges.setdefault(tuple(sorted((i, j))), []).append(i < j)
    return (sum(len(items) != 2 for items in edges.values()) / len(edges),
            sum(len(items) == 2 and items[0] == items[1] for items in edges.values()) / len(edges))


def hull2(points):
    points = sorted(set(points))
    if len(points) <= 2:
        return points

    def chain(points):
        result = []
        for p in points:
            while len(result) >= 2 and cross(result[-2], result[-1], p) <= 1e-12:
                result.pop()
            result.append(p)
        return result

    return chain(points)[:-1] + chain(reversed(points))[:-1]


def cross(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1]) - (b[1]-a[1])*(p[0]-a[0])


def margin(point, hull):
    if len(hull) < 3:
        return None
    return min(cross(a, b, point) / hypot(b[0]-a[0], b[1]-a[1])
               for a, b in zip(hull, (*hull[1:], hull[0])))


def outer_diameter(points):
    hull = hull2(points)
    return max((hypot(a[0]-b[0], a[1]-b[1]) for i, a in enumerate(hull) for b in hull[i+1:]), default=0)


def pbr(mat):
    if not mat or not mat.use_nodes:
        return {}
    output = next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    if not output or len(output.inputs["Surface"].links) != 1:
        return {}
    node = output.inputs["Surface"].links[0].from_node
    if node.type != "BSDF_PRINCIPLED":
        return {}
    keys = ("Base Color", "Metallic", "Roughness", "Emission Color", "Emission Strength", "Alpha")
    return {key: (numbers(node.inputs[key].default_value) if "Color" in key
                  else float(node.inputs[key].default_value)) for key in keys if not node.inputs[key].is_linked}


def uv_stats(layer, mesh):
    if not layer:
        return None
    has_area = False
    for face in mesh.loop_triangles:
        a, b, c = [tuple(layer.data[i].uv) for i in face.loops]
        if abs(cross(a, b, c)) > 1e-10:
            has_area = True
    if not has_area:
        return None
    return [sum(1 for face in mesh.loop_triangles if abs(cross(
        *(tuple(layer.data[i].uv) for i in face.loops))) > 1e-10), len(mesh.loop_triangles)]


def opaque_emitter(data):
    return (data.get("Alpha", 0) >= .95 and
            data.get("Emission Strength", 0) >= .5 - EPS and
            max(data.get("Emission Color", [0])[:3]) >= .08)


@dataclass
class Shape:
    vertices: list
    triangles: list
    bounds: list
    volume: float
    center: list | None
    nonmanifold: float
    inconsistent: float
    uv: list | None
    materials: list
    material_names: list
    material_area: dict
    visible: bool
    transform: list
    tree: object

    @classmethod
    def read(cls, obj, graph):
        if not obj or obj.type != "MESH":
            return None
        evaluated = obj.evaluated_get(graph)
        approximately = evaluated.matrix_world
        mesh = evaluated.to_mesh()
        if mesh is None:
            return None
        try:
            mesh.calc_loop_triangles()
            if not 4 <= len(mesh.vertices) and not mesh.loop_triangles:
                return None
            if len(mesh.vertices) > 60000 or not 4 <= len(mesh.loop_triangles) <= 50000:
                return None
            vertices = [tuple(approximately @ vertex.co) for vertex in mesh.vertices]
            if not vertices or any(not all(isfinite(v) and abs(v) < 20 for v in vert) for vert in vertices):
                return None
            triangles = [tuple(face.vertices) for face in mesh.loop_triangles]
            volume, center = mesh_moments(vertices, triangles)
            topology_errors = topology(triangles)
            tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True, epsilon=0)
            used = sorted({face.material_index for face in mesh.loop_triangles})
            mats = {index: mesh.materials[index] if index < len(mesh.materials) else None for index in used}
            props = {index: pbr(mat) for index, mat in mats.items()}
            areas = {}
            for face in mesh.loop_triangles:
                a, b, c = (Vector(vertices[i]) for i in face.vertices)
                key = str(used.index(face.material_index))
                areas[key] = areas.get(key, 0.0) + (b-a).cross(c-a).length / 2
            return cls(vertices, triangles, box(vertices), volume, center, *topology_errors,
                       uv_stats(mesh.uv_layers.active, mesh), list(props.values()),
                       [mat.name if mat else "" for mat in mats.values()], areas,
                       not obj.hide_render and not obj.hide_viewport and all(
                           not coll.hide_render for coll in obj.users_collection),
                       [numbers(row) for row in approximately], tree)
        finally:
            evaluated.to_mesh_clear()

    def solid(self):
        return (self.visible and self.volume > 1e-10 and self.center is not None
                and self.nonmanifold <= 1e-12 and self.inconsistent <= 1e-12
                and min(self.bounds[1][i]-self.bounds[0][i] for i in range(3)) > 1e-4)

    def signature(self):
        return digest([self.transform, [numbers(v, 7) for v in self.vertices],
                       self.triangles, self.materials, self.material_names])

    def report(self):
        return dict(bounds=self.bounds, volume=self.volume, center=self.center,
                    nonmanifold=self.nonmanifold, inconsistent=self.inconsistent, uv=self.uv,
                    materials=self.materials, material_names=self.material_names,
                    triangles=len(self.triangles), solid=self.solid(), signature=self.signature())


def support(base):
    low = base.bounds[0][2]
    # Measure the lowest contact layer rather than the whole body or an elevated flange.
    return hull2([(v[0], v[1]) for v in base.vertices if v[2] <= low + .0005])


def overlap_bounds(first, second):
    return all(min(first[1][i], second[1][i]) > max(first[0][i], second[0][i]) + EPS for i in range(3))


RAYS = tuple(Vector(v).normalized() for v in ((1, .371, .173), (.233, 1, .541), (.127, .331, 1)))


def internal(co, shape):
    if any(not shape.bounds[0][i]+EPS < co[i] < shape.bounds[1][i]-EPS for i in range(3)):
        return False
    point = Vector(co)
    if shape.tree.find_nearest(point)[3] < EPS:
        return False
    decisions = 0
    for ray in RAYS:
        hits = 0
        location = point
        for _ in range(len(shape.triangles)):
            hit = shape.tree.ray_cast(location, ray, 40)[0]
            if hit is None:
                break
            hits += 1
            location = hit + EPS * 2 * ray
        decisions += hits % 2
    return decisions >= 2


def collision(first, second, allowed=None):
    """Detect intersecting surfaces or fully contained solid geometry."""
    if not overlap_bounds(first.bounds, second.bounds):
        return False
    for a, b in first.tree.overlap(second.tree):
        if allowed is None:
            return True
        # A contact is exempt only if its conservative common triangle box is local to the hinge.
        left = box([first.vertices[i] for i in first.triangles[a]])
        right = box([second.vertices[i] for i in second.triangles[b]])
        lo = [max(left[0][i], right[0][i]) for i in range(3)]
        hi = [min(left[1][i], right[1][i]) for i in range(3)]
        anchor, radius = allowed
        if sum(max(abs(lo[i]-anchor[i]), abs(hi[i]-anchor[i]))**2 for i in range(3)) > radius**2:
            return True
    for inner, outer in ((first, second), (second, first)):
        for point in inner.vertices:
            if allowed is not None and (Vector(point)-allowed[0]).length <= allowed[1]:
                continue
            if internal(point, outer):
                return True
    return False


def self_collision(shape):
    # Ignore topological neighbors. Other triangle intersections are nonlocal.
    return any(a < b and not set(shape.triangles[a]).intersection(shape.triangles[b])
               for a, b in shape.tree.overlap(shape.tree))


def mass_properties(parts):
    if set(DENSITY) - parts.keys() or any(not parts[role].solid() for role in DENSITY):
        return None, None
    masses = {role: density * parts[role].volume for role, density in DENSITY.items()}
    total = fsum(masses.values())
    com = [fsum(masses[role] * parts[role].center[i] for role in masses) / total for i in range(3)]
    return total, com
