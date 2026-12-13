"""Optional sampled study of rigid joint travel. Run on trusted gold scenes only.

This reads the artist's saved Actions. It never changes a snapshot or the D11 grade.
"""

from itertools import combinations
from pathlib import Path
from math import atan2
import json
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

DENSITY = dict(
    base=7800,
    arm_lower=2700,
    arm_upper=2700,
    joint_elbow=8500,
    joint_wrist=8500,
    shade=7800,
    counterweight=7800,
    bulb=2700,
    socket=8500,
    button=1200,
    filament=19300,
)
prefix = "lamp__root__"
rig = bpy.data.objects[prefix + "rig"]
active = rig.animation_data
motors = {}
for act in sorted(bpy.data.actions, key=lambda a: a.name):
    active.action = act
    bpy.context.scene.frame_set(1)
    motors[act.name] = {p.name: p.rotation_quaternion.copy() for p in rig.pose.bones}
active.action = None
pieces = {
    o.name[len(prefix) :]: o
    for o in bpy.context.scene.objects
    if o.type == "MESH" and o.name.startswith(prefix)
}
assert set(pieces) == set(DENSITY) | ({"prop_plaque"} if len(motors) == 4 else set())
contacts = sorted(
    [(v.co.x, v.co.y) for v in pieces["base"].data.vertices if abs(v.co.z) < 1e-7],
    key=lambda p: atan2(p[1], p[0]),
)
floor = np.array(contacts)
edges = np.roll(floor, -1, axis=0) - floor
normal = np.column_stack((-edges[:, 1], edges[:, 0])) / np.linalg.norm(edges, axis=1)[:, None]


def geometry(ob, graph):
    obj = ob.evaluated_get(graph)
    mesh = obj.data
    pts = np.empty(3 * len(mesh.vertices), np.float32)
    mesh.vertices.foreach_get("co", pts)
    world = np.array(obj.matrix_world)
    pts = pts.reshape((-1, 3)) @ world[:3, :3].T + world[:3, 3]
    tris = np.empty(3 * len(mesh.loop_triangles), np.int32)
    mesh.loop_triangles.foreach_get("vertices", tris)
    tris = tris.reshape((-1, 3))
    origin = pts.mean(axis=0)
    a, b, c = (pts[tris[:, j]] - origin for j in range(3))
    dv = (np.cross(a, b) * c).sum(axis=1) / 6
    assert dv.sum() > 0
    center = origin + ((a + b + c) * dv[:, None]).sum(axis=0) / (4 * dv.sum())
    tree = BVHTree.FromPolygons(pts.tolist(), tris.tolist(), all_triangles=True)
    return tree, dv.sum(), center, pts.min(axis=0), pts.max(axis=0)


def sweep(start, end, steps, via=None, clip=False):
    pairs = set()
    margin = 1.0
    lo, hi = np.ones(3), -np.ones(3)
    drift = 0.0
    volumes = {}
    for i in range(steps + 1):
        if clip:
            bpy.context.scene.frame_set(i + 1)
        else:
            interpolate(start, end, i / steps, via)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        trees = {}
        first = np.zeros(3)
        mass = 0
        for name in pieces:
            ob = bpy.data.objects[prefix + name]
            tree, v, center, b, t = geometry(ob, graph)
            trees[name] = tree
            drift = max(drift, abs(v / volumes.setdefault(name, v) - 1))
            if name in DENSITY:
                first += center * v * DENSITY[name]
                mass += v * DENSITY[name]
                lo = np.minimum(lo, b)
                hi = np.maximum(hi, t)
        for a, b in combinations(trees, 2):
            if trees[a].overlap(trees[b]):
                pairs.add((a, b))
        margin = min(margin, ((first[:2] / mass - floor) * normal).sum(axis=1).min())
    return dict(
        start=start,
        end=end,
        samples=steps + 1,
        lowest_margin_mm=round(float(margin) * 1000, 4),
        envelope_mm=np.round(1000 * np.array([lo, hi]), 3).tolist(),
        intersections=sorted(pairs),
        largest_relative_volume_drift=round(float(drift), 7),
    )


def interpolate(start, end, t, via=None):
    if via:
        start, end, t = (start, via, t * 2) if t < 0.5 else (via, end, t * 2 - 1)
    for key, q in motors[start].items():
        rig.pose.bones[key].rotation_quaternion = q.slerp(motors[end][key], t)


def cycle(path):
    """Bake at every integer sample to keep the actual mechanical arcs."""
    sc = bpy.context.scene
    sc.frame_start = 1
    sc.frame_end = 264
    sc.render.fps = 24
    sc.render.resolution_x = sc.render.resolution_y = 1280
    sc.render.filepath = "//turns/m11_"
    sc.camera.location = (-1.17, -0.53, 0.59)
    sc.camera.rotation_euler = (
        (Vector((0, -0.066, 0.23)) - sc.camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    sc.camera.data.lens = 75
    if "prop_plaque" in pieces:
        prop = pieces["prop_plaque"]
        prop.hide_render = True
        prop.hide_set(True)
    button = pieces["button"]
    stops = [
        (1, "STORAGE"),
        (11, "STORAGE"),
        (58, "NEUTRAL"),
        (68, "NEUTRAL"),
        (104, "READ"),
        (116, "READ"),
        (163, "WORK"),
        (175, "WORK"),
        (208, "NEUTRAL"),
        (253, "STORAGE"),
        (264, "STORAGE"),
    ]
    for i, (f, label) in enumerate(stops):
        if i % 2 == 0 or f == 253:
            sc.timeline_markers.new(label, frame=f)
    active.action = bpy.data.actions.new("Meridian • linkage study")
    for (f, a), (g, b) in zip(stops, stops[1:]):
        for frame in range(f, g + 1):
            t = (frame - f) / (g - f)
            interpolate("POSE_" + a, "POSE_" + b, t * t * t * (10 - 15 * t + 6 * t * t))
            for pb in rig.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=pb.name)
    for curve in active.action.fcurves:
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
    for f, val in [(1, 0), (52, 1), (213, 0)]:
        button["power"] = val
        button.keyframe_insert(data_path='["power"]', frame=f)
    for curve in button.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.interpolation = "CONSTANT"
    sc.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    # Reopen without an external script and exercise the saved animation.
    bpy.ops.wm.open_mainfile(filepath=str(path))
    sc = bpy.context.scene
    from bpy_extras.object_utils import world_to_camera_view

    bounds = [1, 0]
    output = bpy.data.objects[prefix + "filament"].data.materials[0].node_tree.nodes["Principled BSDF"]
    for f in range(1, 265):
        sc.frame_set(f)
        power = int(52 <= f < 213)
        btn = bpy.data.objects[prefix + "button"]
        assert btn["power"] == power
        assert abs(btn.matrix_world.translation.z - (0.0117 - 0.002 * power)) < 1e-6
        assert abs(output.inputs["Emission Strength"].default_value - 82 * power) < 1e-5
        graph = bpy.context.evaluated_depsgraph_get()
        for role in DENSITY:
            item = bpy.data.objects[prefix + role].evaluated_get(graph)
            for corner in item.bound_box:
                x, y, z = world_to_camera_view(sc, sc.camera, item.matrix_world @ Vector(corner))
                assert z > 0
                bounds = [min(x, y, bounds[0]), max(x, y, bounds[1])]
    assert bounds[0] >= 0 and bounds[1] <= 1, bounds
    return {"frames": 264, "fps": 24, "power_on": [52, 212], "camera_extent": bounds, "stops": stops}


out, n, *options = sys.argv[sys.argv.index("--") + 1 :]
results = {"collection": bpy.path.basename(bpy.data.filepath), "paths": []}
for power in [0, 1]:
    button = pieces["button"]
    button["power"] = power
    button.update_tag()
    for a, b in combinations(motors, 2):
        detour = ["POSE_NEUTRAL"] if {a, b} == {"POSE_WORK", "POSE_STORAGE"} else []
        if detour and power:
            results["direct_example"] = sweep(a, b, int(n))
        report = sweep(a, b, int(n) * (len(detour) + 1), *detour)
        results["paths"].append(dict(report, power=power, via=detour))
        assert not report["intersections"] and report["lowest_margin_mm"] >= 15, report
        lo, hi = report["envelope_mm"]
        assert min(*lo[:2]) >= -350 and max(*hi[:2]) <= 350 and lo[2] >= 0 and hi[2] <= 650
if options:
    results["tour"] = cycle(Path(options[0]))
    results["tour"]["clearance"] = sweep("cycle", "cycle", 263, clip=True)
    assert not results["tour"]["clearance"]["intersections"]
Path(out).write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
