"""Physical fabrication probes on the evaluated lamp, in metres."""

from math import cos, hypot, pi, sin

import bpy
from mathutils import Matrix, Vector

from geometry import Shape, collision, outer_diameter, triangle_contacts


def directions(count):
    for index in range(count):
        angle = (index + .317) * 2 * pi / count
        yield Vector((cos(angle), 0, sin(angle)))


def connected(shape):
    adjacent = [set() for _ in shape.vertices]
    for first, second, third in shape.triangles:
        adjacent[first].update((second, third))
        adjacent[second].update((first, third))
        adjacent[third].update((first, second))
    pending = [0]
    seen = set()
    while pending:
        vertex = pending.pop()
        if vertex not in seen:
            seen.add(vertex)
            pending.extend(adjacent[vertex] - seen)
    return len(seen) == len(adjacent)


def extent(points):
    return min(point.y for point in points), max(point.y for point in points)


def wall(shape, points, frame):
    rear, rim = extent(points)
    depth = rim - rear
    rotation = frame.to_3x3()
    samples = []
    for band in range(7):
        fraction = min(.7999, max(.2001, .2 + .1 * band))
        origin = frame @ Vector((0, rear + depth * fraction, 0))
        for radial in directions(24):
            ray = rotation @ radial
            hit, normal, _, _ = shape.tree.ray_cast(origin, ray)
            if hit is None or normal.dot(ray) >= 0:
                continue
            outward = -normal
            exit_point, facing, _, _ = shape.tree.ray_cast(hit + outward * 2e-6, outward)
            if exit_point is not None and facing.dot(outward) > 0:
                samples.append((exit_point-hit).length)
    open_mouth = all(shape.tree.ray_cast(
        frame @ (Vector((0, rear + depth * .8, 0)) + radial * radius),
        rotation @ Vector((0, 1, 0)))[0] is None
        for radius in (0, .010, .01999) for radial in directions(16))
    return dict(depth=depth, open_mouth=open_mouth, samples=len(samples),
                minimum=min(samples, default=0), maximum=max(samples, default=0),
                continuous=connected(shape))


def incandescent(parts, local, frame):
    bulb, wire, socket = (parts[name] for name in ("bulb", "filament", "socket"))
    def diameter(name):
        return outer_diameter([(point.x, point.z) for point in local[name]])

    neck, tip = extent(local["bulb"])
    back, front = extent(local["socket"])
    start, end = extent(local["filament"])
    axis_error = max(hypot(point.x, point.z) for shape in (bulb, wire, socket)
                     for point in (frame.inverted_safe() @ Vector(shape.center),))
    center = Vector(wire.center)
    def cavity_radius(direction):
        ray = frame.to_3x3() @ direction
        hit, normal, _, distance = bulb.tree.ray_cast(center, ray)
        return distance if hit is not None and normal.dot(ray) < 0 else 0

    radii = [cavity_radius(ray) for ray in directions(16)]
    widths = [left+right for left,right in zip(radii[:8],radii[8:])]
    vertices = local["filament"]
    first = max(vertices, key=lambda point: (point-vertices[0]).length_squared)
    last = max(vertices, key=lambda point: (point-first).length_squared)
    chord = (last-first).normalized()
    bend = max((point-first).cross(chord).length for point in vertices)
    return dict(glass_width=diameter("bulb"), glass_length=tip-neck,
                socket_width=diameter("socket"), socket_length=front-back, gap=neck-front,
                wire_width=diameter("filament"), wire_length=end-start, bend=bend,
                wire_volume=wire.volume, axis_error=axis_error,
                continuous=connected(wire) and connected(socket),
                inside=(neck < start and end < min(tip, extent(local["shade"])[1])
                        and cavity_radius(Vector((0, 1, 0))) > 0 and min(radii) > 0
                        and min(widths) >= .85*max(widths)
                        and not collision(wire, bulb) and not collision(socket, bulb)))


def joint_gap(first, second, pivot):
    def local(point):
        return pivot is None or (point-pivot).length <= .035001

    for left, right in first.tree.overlap(second.tree):
        first_face = [Vector(first.vertices[index]) for index in first.triangles[left]]
        second_face = [Vector(second.vertices[index]) for index in second.triangles[right]]
        if any(local(hit) for hit in triangle_contacts(first_face, second_face)):
            return 0.0
    nearest = None
    for source, target in ((first, second), (second, first)):
        for vertex in source.vertices:
            point = Vector(vertex)
            if local(point):
                hit, _, _, distance = target.tree.find_nearest(point)
                if hit is not None and local(hit) and (nearest is None or distance < nearest):
                    nearest = distance
    return nearest


def linkage(parts, axes):
    connections = (
        ("base", "arm_lower", "arm_lower"),
        ("arm_lower", "joint_elbow", "arm_upper"),
        ("arm_upper", "joint_elbow", "arm_upper"),
        ("arm_upper", "joint_wrist", "wrist"),
        ("shade", "joint_wrist", "wrist"),
    )
    required = {name for pair in connections for name in pair[:2]} | {"socket","counterweight"}
    if not required <= parts.keys() or not all(anchor in axes for _,_,anchor in connections):
        return {}
    gaps = {left+"-"+right:joint_gap(parts[left],parts[right],Vector(axes[anchor]["head"]))
            for left,right,anchor in connections}
    for name, targets in (("counterweight", ("arm_lower","arm_upper","joint_elbow","joint_wrist")),
                          ("socket", ("joint_wrist","shade"))):
        distances = [joint_gap(parts[name], parts[target], None) for target in targets]
        gaps[name] = min((value for value in distances if value is not None),default=None)
    return {"gaps":gaps,"disconnected":sorted(name for name in required
                                              if not parts[name].solid() or not connected(parts[name]))}


def guide(base, pressed, raised):
    if not connected(base) or not connected(pressed):
        return {}
    low, high = map(Vector, raised.bounds)
    center = (low+high)/2
    radii, gaps = [], []
    for height in (.0001,.0005,.00079):
        center.z = low.z + height
        for radial in directions(16):
            ray = Vector((radial.x,radial.z,0))
            post, normal, _, radius = base.tree.ray_cast(center,ray)
            if post is None or normal.dot(ray) <= 0:
                return {}
            radii.append(radius)
            for cap in (pressed,raised):
                bore, facing, _, distance = cap.tree.ray_cast(center,ray)
                if bore is None or facing.dot(ray) >= 0:
                    return {}
                gaps.append(distance-radius)
    return {"radius":[min(radii),max(radii)],"clearance":[min(gaps),max(gaps)]}


def seat(base, button):
    low, high = map(Vector, button.bounds)
    middle = (low+high)/2
    down = Vector((0,0,-1))
    gaps = []
    for offset in (Vector(), *(ray*.34 for ray in directions(8))):
        origin = Vector((middle.x+offset.x*(high.x-low.x), middle.y+offset.z*(high.y-low.y), high.z+.001))
        hit = base.tree.ray_cast(origin, down)[0]
        if hit is None:
            return {}
        bottom = button.tree.ray_cast(hit, -down)[0]
        if bottom is None:
            return {}
        gaps.append(bottom.z-hit.z)
    return dict(size=list(high-low), minimum=min(gaps), maximum=max(gaps))


def power_cycle(objects, parts):
    button = objects["button"]
    saved = button.get("power")
    if type(saved) is not int or saved != 1 or not button.animation_data or not button.animation_data.drivers:
        return {}
    pressed = parts["button"]
    result = {"seat":seat(parts["base"],pressed)}
    def switch(value):
        button["power"] = value
        button.update_tag()
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        return (Shape.read(button, graph), Shape.read(objects["filament"], graph))

    try:
        raised, dark = switch(0)
        if (raised and dark and raised.solid() and raised.poly_topology == pressed.poly_topology
                and dark.vertices == parts["filament"].vertices and dark.visible):
            travel = raised.center[2] - pressed.center[2]
            result["guide"] = guide(parts["base"],pressed,raised)
            delta = Vector((0,0,travel))
            result.update(travel=travel, translation=len(raised.vertices) == len(pressed.vertices)
                          and all((Vector(off)-Vector(on)-delta).length < .00001
                                  for off,on in zip(raised.vertices,pressed.vertices)),
                          off=[mat.get("Emission Strength") for mat in dark.materials],
                          clear=not any(collision(raised, shape) for name,shape in parts.items()
                                        if name != "button"))
    finally:
        restored, bright = switch(saved)
    result["restored"] = bool(restored and bright and restored.signature() == pressed.signature()
                              and bright.signature() == parts["filament"].signature())
    return result


def measurements(objects, parts, axes):
    results = {"linkage":linkage(parts,axes)}
    names = ("shade", "bulb", "filament", "socket")
    if "shade" in axes and "shade" in parts and parts["shade"].solid():
        frame = Matrix(axes["shade"]["matrix"])
        inverse = frame.inverted_safe()
        local = {name:[inverse @ Vector(vertex) for vertex in parts[name].vertices]
                 for name in names if name in parts and parts[name].solid()}
        results["wall"] = wall(parts["shade"],local["shade"],frame)
        if len(local) == len(names):
            results["incandescent"] = incandescent(parts,local,frame)
    if all(name in parts and parts[name].solid() for name in ("base","button","filament")):
        results["switch"] = power_cycle(objects,parts)
    return results
