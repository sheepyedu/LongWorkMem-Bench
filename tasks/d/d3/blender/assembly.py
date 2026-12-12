"""Inspect the visible assembly and exercise its saved joint states."""

from itertools import combinations
from math import floor
from mathutils import Quaternion, Vector

import bpy

from fabrication import measurements
from geometry import (DENSITY, EPS, JointContact, Shape, collision, digest, margin, mass_properties,
                      numbers, outer_diameter, self_collision, support)

ROOT = "lamp__root"
ROLES = tuple(DENSITY)
POSES = ("POSE_NEUTRAL", "POSE_STORAGE", "POSE_WORK", "POSE_READ")
CHAIN = ("root_base", "arm_lower", "arm_upper", "wrist", "shade")
LINKS = {"base": "root_base", "arm_lower": "arm_lower", "joint_elbow": "arm_upper",
         "arm_upper": "arm_upper", "joint_wrist": "wrist", "shade": "shade",
         "bulb": "shade", "filament": "shade", "socket": "shade", "counterweight": "counterweight"}
ATTACHMENT_BONES = {
    "joint_elbow": ("arm_lower", "arm_upper"),
    "joint_wrist": ("arm_upper", "wrist"),
}
CONTACTS = {
    frozenset(("base", "arm_lower")): ("arm_lower", .038),
    frozenset(("arm_lower", "arm_upper")): ("arm_upper", .030),
    frozenset(("arm_lower", "joint_elbow")): ("arm_upper", .037),
    frozenset(("arm_upper", "joint_elbow")): ("arm_upper", .037),
    frozenset(("arm_upper", "joint_wrist")): ("wrist", .033),
    frozenset(("arm_upper", "shade")): ("wrist", .027),
    frozenset(("joint_wrist", "shade")): ("wrist", .035),
}


def lamp():
    scene = bpy.context.scene
    root = scene.objects.get(ROOT)
    if not root or root.type != "EMPTY" or root.parent:
        return None, None, {}
    children = set(root.children_recursive)
    rig = scene.objects.get(ROOT + "__rig")
    if rig not in children or rig.type != "ARMATURE":
        rig = None
    parts = {name: scene.objects.get(f"{ROOT}__{name}") for name in (*ROLES, "prop_plaque")}
    qualified = {name:obj for name,obj in parts.items()
                 if obj and obj.type == "MESH" and (obj in children or name == "prop_plaque")}
    return root, rig, qualified


def clear_channels(rig):
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.rotation_axis_angle = (0, 0, 1, 0)


def choose_pose(rig, name, *, frame=1):
    if not rig or name not in bpy.data.actions:
        return False
    action = bpy.data.actions[name]
    anim = rig.animation_data_create()
    anim.action = None
    anim.use_nla = False
    clear_channels(rig)
    anim.action = action
    if not action.fcurves:
        return False
    base_frame = floor(frame)
    bpy.context.scene.frame_set(base_frame, subframe=frame-base_frame)
    bpy.context.view_layer.update()
    return True


def about_matrix(root):
    return all(abs(root.matrix_world[i][j] - (i == j)) <= 1e-5 for i in range(4) for j in range(4))


def self_contained():
    return not (bpy.data.libraries or any(
        image.source in {"FILE", "TILED", "SEQUENCE", "MOVIE"} and not image.packed_files
        for image in bpy.data.images if image.users)
        or any(sound.filepath and not sound.packed_file for sound in bpy.data.sounds if sound.users)
        or any(font.filepath not in ("", "<builtin>") and not font.packed_file
               for font in bpy.data.fonts if font.users))


def structure(rig, objects):
    if not rig or not all(bone in rig.pose.bones for bone in (*CHAIN, "counterweight")):
        return False
    bones = rig.data.bones
    if (not about_matrix(rig) or any(not bones[name].use_deform or bones[name].length < .002
                                    for name in (*CHAIN, "counterweight"))):
        return False
    for parent, child in zip(CHAIN, CHAIN[1:]):
        previous, following = bones[parent], bones[child]
        endpoints = (previous.head_local, previous.tail_local) if child == "shade" else (previous.tail_local,)
        if following.parent != previous or min((following.head_local-end).length for end in endpoints) > .001:
            return False
    if not bones["counterweight"].parent or bones["counterweight"].parent.name not in CHAIN[1:4]:
        return False
    if any(b.constraints for b in rig.pose.bones):
        return False
    for obj in bpy.context.scene.objects:
        animation = obj.animation_data
        drivers = animation and animation.drivers
        if obj == objects.get("button") and drivers:
            drivers = any(curve.data_path not in {"location", "delta_location"} or curve.array_index != 2
                          for curve in drivers)
        if obj.constraints or obj.instance_type != "NONE" or (animation and (drivers or animation.nla_tracks or
                                               obj != rig and animation.action)):
            return False
    return all(attachment(rig, objects.get(role), role) for role in LINKS)


def attachment(rig, obj, role):
    """Identify the physical link, accepting either side of a pinned hinge."""
    if not obj or obj.data.shape_keys:
        return None
    choices = ATTACHMENT_BONES.get(role, (LINKS[role],))
    if obj.parent == rig and obj.parent_type == "BONE":
        return obj.parent_bone if obj.parent_bone in choices else None
    if not any(modifier.type == "ARMATURE" and modifier.object == rig for modifier in obj.modifiers):
        return None
    groups = {group.index: group.name for group in obj.vertex_groups}
    # Rigid bind to one allowed linkage. Unused vertex groups, including zero weights,
    # are common on exported parts and do not change pose authority.
    used = {groups.get(weight.group) for vertex in obj.data.vertices
            for weight in vertex.groups if weight.weight > 1e-6}
    linked = used.intersection(choices)
    return next(iter(linked)) if len(used) == 1 and len(linked) == 1 else None


def deformation(rig, objects):
    checks = {}
    anim = rig.animation_data_create()
    anim.action = None
    anim.use_nla = False
    for name in LINKS:
        bone_name = attachment(rig, objects[name], name)
        clear_channels(rig)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        old = Shape.read(objects.get(name), graph)
        bone = rig.pose.bones[bone_name]
        baseline = rig.matrix_world @ bone.matrix
        bone.rotation_mode = "QUATERNION"
        bone.rotation_quaternion = Quaternion((1, 0, 0), .23)
        bpy.context.view_layer.update()
        new = Shape.read(objects.get(name), graph)
        motion = rig.matrix_world @ bone.matrix @ baseline.inverted_safe()
        checks[name] = bool(old and new and len(old.vertices) == len(new.vertices) and
                            max((Vector(a)-Vector(b)).length
                                for a, b in zip(old.vertices, new.vertices)) >= .0005
                            and all((motion @ Vector(a)-Vector(b)).length < .0002
                                    for a,b in zip(old.vertices,new.vertices))
                            and abs(new.volume-old.volume) <= old.volume*.008 + 1e-9)
    clear_channels(rig)
    return checks


def hinge_contact(roles, axes, bones, parts, rig, objects):
    def contact(anchor, radius, joint=None):
        center = Vector(axes[anchor]["head"])
        owner = attachment(rig, objects.get(joint), joint) if joint and rig else None
        if not owner or owner not in axes or joint not in parts:
            return JointContact(center,radius)
        matrix = rig.matrix_world @ bones[owner].matrix
        axis = matrix.to_3x3().col[0].normalized()
        half_pin = min(.075,max(abs((Vector(point)-center).dot(axis)) for point in parts[joint].vertices))
        return JointContact(center,radius,axis,half_pin)

    fixed = CONTACTS.get(roles)
    if fixed and fixed[0] in axes:
        joint = next((role for role in sorted(roles) if role.startswith("joint_")),None)
        return contact(*fixed,joint)
    if "counterweight" not in roles or "counterweight" not in axes:
        return None
    bone = bones["counterweight"]
    if not bone.parent:
        return None
    point = Vector(axes["counterweight"]["head"])
    other = next(iter(roles - {"counterweight"}))
    if other == bone.parent.name and bone.parent.name in axes:
        host = axes[bone.parent.name]
        along = (point - Vector(host["head"])).dot(Vector(host["axis"]))
        distance = (point - Vector(host["head"]) - along * Vector(host["axis"])).length
        if -.005 <= along <= host["length"] + .005 and distance <= .020:
            return JointContact(point,.033)
    for role, anchor in (("base", "arm_lower"), ("joint_elbow", "arm_upper"), ("joint_wrist", "wrist")):
        if role == other and anchor in axes and (point - Vector(axes[anchor]["head"])).length <= .008:
            return contact(anchor,.033,role if role.startswith("joint_") else None)
    return None


def pack_pose(rig, objects, *, public=False):
    graph = bpy.context.evaluated_depsgraph_get()
    parts = {role: s for role, obj in objects.items() if (s := Shape.read(obj, graph))}
    if not parts:
        return {"parts": {}, "triangles": 0}, parts
    base = parts.get("base")
    bones = (rig.evaluated_get(graph).pose.bones if rig else {})
    axes = {}
    for name in (*CHAIN, "counterweight"):
        if name in bones:
            bone = bones[name]
            matrix = rig.matrix_world @ bone.matrix
            start = rig.matrix_world @ bone.head
            direction = (rig.matrix_world @ bone.tail - start).normalized()
            axes[name] = dict(head=numbers(start), axis=numbers(direction), length=float(bone.length),
                              matrix=[numbers(row) for row in matrix])
    data = dict(parts={role: value.report() for role, value in parts.items()},
                triangles=sum(len(s.triangles) for name, s in parts.items() if name in ROLES),
                bounds=None, axes=axes)
    lamp_parts = [s for role, s in parts.items() if role in ROLES]
    if lamp_parts:
        data["bounds"] = [[min(p.bounds[0][i] for p in lamp_parts) for i in range(3)],
                          [max(p.bounds[1][i] for p in lamp_parts) for i in range(3)]]
    if "shade" in parts and "shade" in bones:
        inv = (rig.matrix_world @ bones["shade"].matrix).inverted_safe()
        points = [inv @ Vector(v) for v in parts["shade"].vertices]
        data["diameter"] = outer_diameter([(v.x, v.z) for v in points])
        bulb = parts.get("bulb")
        if bulb and bulb.center:
            optical = inv @ Vector(bulb.center)
            data["light_axis_agreement"] = optical.y / optical.length if optical.length > .005 else None
    if public:
        return data, parts
    data["base_contact"] = support(base) if base else []
    data["mass"], data["com"] = mass_properties(parts)
    data["margin"] = margin(data["com"], data["base_contact"]) if data["com"] else None
    collisions = []
    for a, b in combinations(parts, 2):
        allowed = hinge_contact(frozenset((a, b)),axes,bones,parts,rig,objects)
        if collision(parts[a], parts[b], allowed):
            collisions.append([a, b])
    data["collisions"] = sorted(collisions)
    data["self_intersections"] = [role for role, value in parts.items() if self_collision(value)]
    return data, parts


def action_contract(rig, name):
    action = bpy.data.actions.get(name)
    if not action or not action.fcurves:
        return False
    rotating = {}
    for curve in action.fcurves:
        path = curve.data_path
        if not path.startswith('pose.bones["') or '"].rotation_' not in path:
            return False
        bone, kind = path[len('pose.bones["'):].split('"].', 1)
        if bone not in rig.pose.bones or kind not in {"rotation_quaternion", "rotation_euler", "rotation_axis_angle"}:
            return False
        if (not curve.keyframe_points or curve.modifiers or max(
                abs(curve.evaluate(float(key.co.x))-curve.evaluate(1)) for key in curve.keyframe_points) > 1e-4
                or any(abs(curve.evaluate((float(a.co.x)+float(b.co.x))/2)-curve.evaluate(1)) > 1e-4
                       for a, b in zip(curve.keyframe_points, curve.keyframe_points[1:]))):
            return False
        for before, after in zip(curve.keyframe_points, curve.keyframe_points[1:]):
            if before.interpolation == "BEZIER":
                if (abs(before.handle_right.y - before.co.y) > 1e-4 or
                        abs(after.handle_left.y - after.co.y) > 1e-4):
                    return False
            elif before.interpolation not in {"LINEAR", "CONSTANT"}:
                return False
        rotating.setdefault(bone, set()).add(curve.array_index)
    return all(rotating.get(bone, set()) == set(range(
        3 if rig.pose.bones[bone].rotation_mode not in ("QUATERNION", "AXIS_ANGLE") else 4))
        for bone in (*CHAIN[1:], "counterweight"))



def same_mesh_at_pose(first, second):
    return (first.poly_topology == second.poly_topology and len(first.vertices) == len(second.vertices)
            and all((Vector(a)-Vector(b)).length <= .000025 for a,b in zip(first.vertices,second.vertices)))

def rigidity(first, second):
    """Check all vertices against four affinely independent neutral anchors."""
    if len(first.vertices) != len(second.vertices) or first.poly_topology != second.poly_topology:
        return False
    a, b = [list(map(Vector, shape.vertices)) for shape in (first,second)]
    anchor = a[0]
    i = max(range(1,len(a)), key=lambda i: (a[i]-anchor).length_squared)
    line = a[i]-anchor
    j = max(range(1,len(a)), key=lambda j: line.cross(a[j]-anchor).length_squared)
    normal = line.cross(a[j]-anchor)
    k = max(range(1,len(a)), key=lambda k: abs(normal.dot(a[k]-anchor)))
    if abs(normal.dot(a[k]-anchor)) < 1e-12:
        return False
    return all(abs((p-a[t]).length-(q-b[t]).length) <= .00015
               for t in (0,i,j,k) for p,q in zip(a,b))


def signature(data):
    return digest({name: data.get(name) for name in ("parts", "axes", "bounds", "triangles")})


def studio():
    scene = bpy.context.scene
    camera = scene.camera
    lights = [obj for obj in scene.objects if obj.type == "LIGHT"]
    return (scene.render.engine == "CYCLES" and camera is not None and bool(lights)
            and all(not set(camera.users_collection).intersection(obj.users_collection) for obj in lights))


def flat_studio_floor(obj, root):
    if (obj.type != "MESH" or obj.parent is not None or obj.animation_data or obj.modifiers or
            obj.constraints or obj.data.shape_keys or not obj.data.polygons):
        return False
    # A scene-level photographic receiver below the physical datum cannot
    # supply lamp support or contribute to the evaluated rigid-body mass.
    if root and obj in root.children_recursive:
        return False
    heights = [(obj.matrix_world @ vertex.co).z for vertex in obj.data.vertices]
    return bool(heights and max(heights) <= EPS and max(heights)-min(heights) <= EPS)


def examine(names, exercise=False, allow_studio=False):
    root, rig, objects = lamp()
    details = dict(root=bool(root and about_matrix(root)), self_contained=self_contained(),
                   extras=sorted(obj.name for obj in bpy.context.scene.objects
                                 if obj.type in {"MESH", "CURVE", "SURFACE", "FONT", "META", "VOLUME", "POINTCLOUD"}
                                 and obj not in objects.values()
                                 and not (allow_studio and studio() and flat_studio_floor(obj,root))),
                   studio=studio(), poses={}, actions={}, motion={})
    scene = bpy.context.scene
    saved, saved_shapes = pack_pose(rig, objects)
    details["saved"] = saved
    details["active"] = rig.animation_data.action.name if rig and rig.animation_data and rig.animation_data.action else None
    details["frame"] = scene.frame_current + scene.frame_subframe
    details["rig"] = structure(rig, objects)
    details["role_binding"] = {role:attachment(rig,obj,role) for role,obj in objects.items()
                               if rig and role in LINKS}
    if not rig:
        return details, {}
    if exercise and details["rig"]:
        modes = {bone.name: bone.rotation_mode for bone in rig.pose.bones}
        details["motion"] = deformation(rig, objects)
        for name, mode in modes.items():
            rig.pose.bones[name].rotation_mode = mode
    shapes = {}
    for name in names:
        details["actions"][name] = action_contract(rig, name)
        if choose_pose(rig, name):
            details["poses"][name], shapes[name] = pack_pose(rig, objects)
            pose = details["poses"][name]
            pose["fabrication"] = measurements(objects, shapes[name], pose["axes"])
            pose["button_mounted"] = bool(objects.get("button") and objects["button"].parent == root)
    reference = shapes.get("POSE_NEUTRAL", {})
    neutral_axes = details["poses"].get("POSE_NEUTRAL", {}).get("axes", {})
    details["neutral_replayed"] = bool(reference and reference.keys() == saved_shapes.keys() and
        len(neutral_axes) == len(saved["axes"]) and all(
            abs(a-b) <= 2e-6
            for name, bone in saved["axes"].items() for row, replayed in
            zip(bone["matrix"],neutral_axes[name]["matrix"]) for a,b in zip(row,replayed)
        ) and all(same_mesh_at_pose(saved_shapes[role],shape) for role,shape in reference.items()))
    details["rigidity"] = {
        name:{role:rigidity(reference[role],parts[role]) for role in ROLES
              if role in reference and role in parts} for name,parts in shapes.items()}
    return details, shapes
