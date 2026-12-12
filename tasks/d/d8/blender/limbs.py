"""Select lateral A-pose components before measuring distal points."""


def arm_vertices(vertices, triangles, sign, candidate):
    """Keep roots and tips joined to a component reaching into the arm region.

    Cut the rest mesh at the existing torso boundary before walking edges.
    A wide hip can put a few vertices inside the lateral strip. Those vertices
    do not connect to any part of the arm after the torso is excluded.
    """
    adjacent = {}
    for a, b, c in triangles:
        for i, j in ((a, b), (b, c), (c, a)):
            if candidate[i] and candidate[j]:
                adjacent.setdefault(i, []).append(j)
                adjacent.setdefault(j, []).append(i)
    # Seed each component that satisfies the existing reach requirement.
    todo = [i for i in adjacent if sign * vertices[i][0] > 0.205]
    mask = [False] * len(vertices)
    while todo:
        i = todo.pop()
        if not mask[i]:
            mask[i] = True
            todo.extend(j for j in adjacent[i] if not mask[j])
    return mask


def inside(tree, point, directions):
    """Use two parity votes, casting a third only for a grazing disagreement."""
    def parity(direction):
        origin = point
        for n in range(64):
            hit, _, _, _ = tree.ray_cast(origin, direction)
            if hit is None:
                return n % 2
            origin = hit + direction * 0.000002
        return 0

    a, b = parity(directions[0]), parity(directions[1])
    return a if a == b else parity(directions[2])


def arm_penetration(body, region, skirt):
    """Sample only the arm, but use the intact body for inside/outside rays.

    Removing torso triangles opens a hole at the shoulder. A skirt point
    outside the arm may then see only one crossing through the cut surface.
    The reverse test attributes a point to the nearest original body face.
    """
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from measure import sample_surface

    v, t = body
    selected = region[t].all(axis=1)
    if not selected.any():
        return 1
    directions = tuple(
        Vector(v).normalized()
        for v in ((0.923, 0.274, 0.271), (-0.283, 0.913, 0.292), (0.367, -0.219, 0.904))
    )

    def fraction(source, target, allowed=None):
        points = sample_surface(*source, count=256)
        vertices, triangles = target
        tree = BVHTree.FromPolygons(
            vertices.tolist(), triangles.tolist(), all_triangles=True
        )
        count = 0
        for point in points:
            origin = Vector(point)
            _, _, face, distance = tree.find_nearest(origin)
            if face is None:
                return 1
            if distance < 0.0005 or (allowed is not None and not allowed[face]):
                continue
            count += inside(tree, origin, directions)
        return count / max(1, len(points))

    return max(fraction((v, t[selected]), skirt), fraction(skirt, body, selected))

def resolve_roles(required, actual):
    """Recover spelling variants only when the correspondence is unambiguous."""
    import re

    def normalized(key):
        return re.sub("[^a-z0-9]", "", key.lower().removeprefix("rinne__root__"))

    missing, other = set(required) - set(actual), set(actual) - set(required)
    mapping = {}
    for role in sorted(missing):
        matches = [k for k in other if normalized(k) == normalized(role)]
        if len(matches) == 1:
            name = matches[0]
            mapping[name] = role
            missing.remove(role)
            other.remove(name)
    if len(missing) == len(other) == 1:
        mapping[other.pop()] = missing.pop()
    return mapping
