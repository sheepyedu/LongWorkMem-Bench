"""Host-only evidence. Never loaded by the editing tools."""
import json
from math import atan2, degrees, pi
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector
import numpy as np

sys.path.insert(0, "/scripts")
from measure import (bounds, deform, digest, intersections, matrix, mesh_data, numbers)

FIGURES = [f"FIG-{i:02d}" for i in range(1, 7)]


def visible(obj):
    return not obj.hide_render and obj.visible_get() and any(not c.hide_render for c in obj.users_collection)


def topology(mesh, transform):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.transform(transform)
        bm.normal_update()
        if not bm.faces or any(not v.is_manifold for v in bm.verts) or any(
                not e.is_contiguous for e in bm.edges):
            return False
        # Test signed volume component by component. A large shell must not mask an inverted one.
        remaining = set(bm.faces)
        while remaining:
            stack = [remaining.pop()]
            vol = 0.
            origin = stack[0].verts[0].co.copy()
            while stack:
                face = stack.pop()
                area = face.calc_area()
                if area <= 0:
                    return False
                vol += area * face.normal.dot(face.calc_center_median() - origin)
                for edge in face.edges:
                    for neighbor in edge.link_faces:
                        if neighbor in remaining:
                            remaining.remove(neighbor)
                            stack.append(neighbor)
            if vol <= 0:
                return False
        return True
    finally:
        bm.free()


def shader(mat):
    if not mat or not mat.use_nodes:
        return {}
    output = mat.node_tree.get_output_node("CYCLES")
    links = output.inputs["Surface"].links if output else []
    if not links or links[0].from_node.type != "BSDF_PRINCIPLED":
        return {}
    sockets = links[0].from_node.inputs
    names = ("Base Color", "Roughness", "Metallic", "Emission Color", "Emission Strength", "Alpha", "Transmission Weight")
    if any(sockets[k].is_linked for k in names):
        return {}
    return {k: numbers(sockets[k].default_value)[:3] if "Color" in k else round(sockets[k].default_value, 6)
            for k in names}


def uv_valid(mesh):
    uv = mesh.uv_layers.active
    if not uv:
        return False
    mesh.calc_loop_triangles()
    points = np.array([p.uv[:] for p in uv.data])
    indices = np.asarray([tri.loops[:] for tri in mesh.loop_triangles])
    if not len(indices) or not np.isfinite(points).all():
        return False
    a, b, c = points[indices].transpose(1, 0, 2)
    return bool(np.abs(np.cross(b-a, c-a)).sum() > 1e-9)


def points_on_star(vertices):
    # Measure the frontal silhouette: separated radial peaks and intervening valleys.
    xz = vertices[:, (0, 2)]
    xy = xz-(xz.max(0)+xz.min(0))/2
    angles = np.arctan2(xy[:, 1], xy[:, 0])
    radii = np.linalg.norm(xy, axis=1)
    if radii.max() == 0:
        return 0
    # Projected fan outline, including extruded stars with bevelled edges.
    candidates = sorted((round(float(t), 2), float(r)) for t, r in zip(angles, radii))
    sectors = {}
    for angle, radius in candidates:
        index = round(angle*60/pi)%120
        sectors[index] = max(sectors.get(index, 0), radius)
    high = [sectors[i] > radii.max()*.76 for i in sorted(sectors)]
    return int(sum(value and not high[i-1] for i,value in enumerate(high)))


def record(obj, graph, ids):
    info, vertices, triangles = mesh_data(obj, graph)
    if not len(triangles) or not info.get("finite"):
        raise ValueError("Empty geometry")
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.data
    indices = sorted({p.material_index for p in mesh.polygons})
    materials = []
    for k in indices:
        slot = evaluated.material_slots[k] if k < len(evaluated.material_slots) else None
        mat = slot.material.original if slot and slot.material else None
        # Save equivalence classes, never process-specific pointer values.
        match = bool(mat and k < len(obj.material_slots) and obj.material_slots[k].material
                     and obj.material_slots[k].material.as_pointer() == mat.as_pointer())
        materials.append(dict(id=ids.get(mat.as_pointer()) if match else None,
                              name=mat.name if mat else None, values=shader(mat)))
    valid = uv_valid(mesh)
    keep = {k: info[k] for k in ("triangles", "components", "signature", "bounds", "nonmanifold", "inconsistent")}
    keep.update(rest_bounds=bounds(np.array([list(obj.matrix_world @ v.co) for v in obj.data.vertices])),
                materials=materials, solid=topology(mesh, evaluated.matrix_world),
                uv=valid, visible=visible(obj), local=digest(
                    [numbers(v.co) for v in obj.data.vertices]))
    if obj.name.startswith("FIG-06__eye_"):
        keep["points"] = points_on_star(vertices)
    return keep, (vertices, triangles)


def rig_info(head, graph):
    rigs = [m.object for m in head.modifiers if m.type == "ARMATURE" and m.object and m.show_viewport
            and m.show_render and m.object.type == "ARMATURE" and "head" in m.object.pose.bones]
    if len(rigs) != 1:
        return {}
    rig = rigs[0]
    bone = rig.pose.bones["head"]
    if not bone.bone.use_deform:
        return {}
    rest = rig.matrix_world @ bone.bone.matrix_local
    pose = rig.matrix_world @ bone.matrix
    delta = (pose @ rest.inverted_safe()).to_3x3()
    forward = delta @ Vector((0, -1, 0))
    moved = deform(rig, {"head": head}, graph)
    return dict(name=rig.name, rest=matrix(rest), pose=matrix(pose),
                yaw=round(degrees(atan2(forward.x, -forward.y)), 5),
                vertical=numbers(delta @ Vector((0, 0, 1))),
                deforms=bool(moved.get("head")))


def circular(vertices):
    lower, upper = vertices.min(0), vertices.max(0)
    xy = vertices[:, :2] - ((lower + upper) / 2)[:2]
    radius = np.linalg.norm(xy, axis=1)
    ring = xy[radius >= .97*radius.max()]
    angles = np.sort(np.arctan2(ring[:, 1], ring[:, 0]))
    return bool(len(angles) and np.max(np.diff(np.append(angles, angles[0]+2*np.pi))) <= .8)


def shape(geometry):
    facts = {}
    if "base" in geometry:
        base = geometry["base"][0]
        facts["round"] = circular(base)
        z = base[:, 2].max()
        paws = [g[0] for role, g in geometry.items() if "paw" in role or "foot" in role or "feet" in role]
        if not paws and "body" in geometry:
            paws = [geometry["body"][0]]
        if paws:
            points = np.vstack(paws)
            center = (base.min(0) + base.max(0)) / 2
            facts["contacts"] = []
            for sx in (1, -1):
                for sy in (1, -1):
                    q = points[((points[:, 0]-center[0])*sx > .001) & ((points[:, 1]-center[1])*sy > .001)]
                    facts["contacts"].append(round(float(q[:, 2].min()-z), 6) if len(q) else None)
        if "ring" in geometry:
            pts = geometry["ring"][0]
            center = (base.min(0) + base.max(0)) / 2
            facts["trim"] = dict(round=circular(pts), inner=round(float(
                np.linalg.norm(pts[:, :2]-center[:2], axis=1).min()), 6))
    if "head" in geometry:
        points = geometry["head"][0]
        facts["head_sample"] = points[::max(1, len(points)//64)][:64].round(6).tolist()
    if all(k in geometry for k in ("head", "eye_l", "eye_r")):
        center = lambda x: (x.max(0)+x.min(0))/2
        direction = (center(geometry["eye_l"][0])+center(geometry["eye_r"][0]))/2-center(geometry["head"][0])
        facts["face"] = round(degrees(atan2(direction[0], -direction[1])), 4)
    return facts


def figure(root, graph, ids):
    objs = {o.name.removeprefix(root.name+"__"): o for o in root.children_recursive if o.type == "MESH"}
    if len(objs) > 160 or sum(len(o.data.polygons) for o in objs.values()) > 100000:
        raise ValueError("Oversized figure")
    parts, geometry = {}, {}
    for role, obj in sorted(objs.items()):
        parts[role], geometry[role] = record(obj, graph, ids)
    contacts = {}
    for key in sorted(geometry):
        if not key.startswith(("prop", "halo", "crown", "ring", "case")):
            continue
        contacts[key] = {}
        for other, points in geometry.items():
            if key != other:
                ratio = intersections(geometry[key], points)["intersection_volume_ratio"]
                if ratio:
                    contacts[key][other] = ratio
    return dict(root=matrix(root.matrix_world), empty=root.type == "EMPTY", parts=parts,
                rig=rig_info(objs["head"], graph) if "head" in objs else {},
                overlaps=contacts, **shape(geometry))


def examine():
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    materials = sorted(bpy.data.materials, key=lambda m: (m.name, m.library.filepath if m.library else ""))
    ids = {m.as_pointer(): i for i, m in enumerate(materials)}
    master = bpy.data.materials.get("MAT_STD_VINYL")
    figs = {}
    for key in FIGURES:
        root = scene.objects.get(key)
        if root:
            try:
                figs[key] = figure(root, graph, ids)
            except Exception as exc:
                figs[key] = {"error": type(exc).__name__ + ": " + str(exc)[:160]}
    cams = [o for o in scene.objects if o.type == "CAMERA"]
    lights = [o for o in scene.objects if o.type == "LIGHT" and visible(o) and o.data.energy > 0]
    collections = lambda objs: {c.name for obj in objs for c in obj.users_collection}
    studio = bool(scene.camera in cams and lights and collections(cams).isdisjoint(collections(lights))
                  and scene.render.engine == "CYCLES")
    packed = not bpy.data.libraries and all(
        img.packed_files or img.source not in ("FILE", "TILED", "SEQUENCE", "MOVIE") or not img.users
        for img in bpy.data.images)
    return dict(figures=figs, master=ids[master.as_pointer()] if master else None,
                unit=scene.unit_settings.scale_length, packed=packed, studio=studio,
                camera=bool(scene.camera), floor=any(o.type == "MESH" and not o.name.startswith("FIG-")
                    and min(abs((o.matrix_world @ Vector(c)).z) for c in o.bound_box) <= .005
                    and min(o.dimensions[:2]) >= .6 for o in scene.objects),
                names=sorted(bpy.data.objects.keys()))


def exports(files):
    results = {}
    for key, name in files.items():
        try:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath="/workspace/" + name)
            graph = bpy.context.evaluated_depsgraph_get()
            helpers = {b.custom_shape for o in bpy.context.scene.objects if o.type == "ARMATURE"
                       for b in o.pose.bones if b.custom_shape}
            meshes = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH" and o not in helpers}
            parts = {}
            for obj in meshes.values():
                item, points, _ = mesh_data(obj, graph)
                parts[obj.name] = dict(bounds=item["bounds"], triangles=item["triangles"],
                                       materials=item["materials"], uv=uv_valid(obj.data))
            head = meshes.get(key+"__head")
            results[key] = dict(parts=parts, rig=rig_info(head, graph) if head else {},
                                extras=[o.name for o in bpy.context.scene.objects if o.type in ("CAMERA", "LIGHT")])
        except Exception as exc:
            results[key] = {"error": type(exc).__name__ + ": " + str(exc)[:160]}
    return results


job = json.loads(sys.argv[-1])
try:
    result = exports(job["files"]) if "files" in job else examine()
    data = json.dumps(result, allow_nan=False)
except Exception as exc:
    data = json.dumps({"error": type(exc).__name__ + ": " + str(exc)[:160]})
Path("/output/report.json").write_text(data)
