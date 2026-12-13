"""Measure evaluated geometry and round-trip exports in a fresh Blender process."""

from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import numpy as np

ROLES = ("body", "head", "ear_l", "ear_r", "eye_l", "eye_r", "nose",
         "paw_fl", "paw_fr", "paw_bl", "paw_br", "tail", "collar", "bell",
         "tuft_l", "tuft_r", "support")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def numbers(values, places=6):
    return [round(float(value), places) for value in values]


def matrix(value):
    return [numbers(row) for row in value]


def as_value(value):
    if isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return round(value, 6) if math.isfinite(value) else None
    try:
        return numbers(value)
    except (TypeError, ValueError):
        return None


def pbr(material):
    if not material or not material.node_tree:
        return {}
    nodes = material.node_tree.nodes
    output = next((node for node in nodes if node.type == "OUTPUT_MATERIAL" and node.is_active_output), None)
    if output is None:
        return {}
    queue = [link.from_node for link in output.inputs["Surface"].links]
    visited = set()
    while queue:
        node = queue.pop(0)
        if node.name in visited:
            continue
        visited.add(node.name)
        if node.type == "BSDF_PRINCIPLED":
            names = ("Base Color", "Metallic", "Roughness", "Subsurface Weight", "Emission Color", "Emission Strength")
            return {name: as_value(node.inputs[name].default_value) for name in names}
        queue.extend(link.from_node for slot in node.inputs for link in slot.links)
    return {}


def material_signature(material):
    def tree_content(tree, visiting):
        if tree is None or tree.as_pointer() in visiting:
            return [], []
        visiting = visiting | {tree.as_pointer()}
        nodes = []
        for node in sorted(tree.nodes, key=lambda item: item.name):
            image = getattr(node, "image", None)
            ramp = getattr(node, "color_ramp", None)
            image_data = None
            if image:
                if image.packed_files:
                    source = [sha256(item.packed_file.data).hexdigest() for item in image.packed_files]
                elif image.source == "GENERATED":
                    pixels = np.empty(len(image.pixels), dtype=np.float32)
                    image.pixels.foreach_get(pixels)
                    source = sha256(pixels.tobytes()).hexdigest()
                else:
                    source = image.filepath
                image_data = [image.source, image.colorspace_settings.name, source]
            nodes.append([node.name, node.bl_idname,
                          [(slot.identifier, as_value(getattr(slot, "default_value", None))) for slot in node.inputs],
                          image_data,
                          getattr(node, "operation", None),
                          getattr(node, "blend_type", None),
                          getattr(node, "interpolation", None),
                          [(round(element.position, 6), numbers(element.color)) for element in ramp.elements] if ramp else None,
                          tree_content(getattr(node, "node_tree", None), visiting)])
        links = sorted([link.from_node.name, link.from_socket.identifier, link.to_node.name,
                        link.to_socket.identifier] for link in tree.links)
        return nodes, links

    return digest([as_value(material.diffuse_color), tree_content(material.node_tree, set())]) if material else None


def descendants(root):
    return [root, *root.children_recursive]


def bounds(vertices):
    return [numbers(vertices.min(axis=0)), numbers(vertices.max(axis=0))] if len(vertices) else None


def sample_surface(vertices, triangles, seed=17217, count=1536):
    if not len(triangles):
        return []
    vectors = vertices[triangles]
    areas = np.linalg.norm(np.cross(vectors[:, 1] - vectors[:, 0], vectors[:, 2] - vectors[:, 0]), axis=1)
    if not areas.sum():
        return []
    rng = np.random.default_rng(seed)
    vectors = vectors[rng.choice(len(triangles), size=count, p=areas / areas.sum())]
    factors = rng.random((count, 2))
    factors[factors.sum(axis=1) > 1] = 1 - factors[factors.sum(axis=1) > 1]
    points = (vectors[:, 0] + factors[:, :1] * (vectors[:, 1] - vectors[:, 0])
              + factors[:, 1:] * (vectors[:, 2] - vectors[:, 0]))
    return points.round(6).tolist()


def mesh_data(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        mesh_vertices = np.asarray([list(evaluated.matrix_world @ vertex.co) for vertex in mesh.vertices]).reshape(-1, 3)
        if not np.isfinite(mesh_vertices).all():
            return {"finite": False}, np.empty((0, 3)), []
        triangles = np.asarray([tri.vertices[:] for tri in mesh.loop_triangles], dtype=int).reshape(-1, 3)
        if not len(mesh_vertices):
            return {"finite": True, "triangles": 0}, mesh_vertices, triangles
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bm.verts.index_update()
            bm.faces.index_update()
            parents = list(range(len(bm.verts)))

            def representative(item):
                while parents[item] != item:
                    parents[item] = parents[parents[item]]
                    item = parents[item]
                return item

            for edge in bm.edges:
                a, b = edge.verts
                parents[representative(a.index)] = representative(b.index)
            components = len({representative(vertex.index) for vertex in bm.verts})
            manifold = sum(not edge.is_manifold for edge in bm.edges)
            inconsistent = sum(edge.is_manifold and not edge.is_contiguous for edge in bm.edges)
            euler = len(bm.verts) - len(bm.edges) + len(bm.faces)
            signed_volume = float(bm.calc_volume(signed=True))
            edges = len(bm.edges)
        finally:
            bm.free()

        materials = [slot.material for slot in evaluated.material_slots]
        used = {face.material_index for face in mesh.polygons}
        material_indices = [number for number in sorted(used) if number < len(materials) and materials[number]]
        actual_materials = [materials[number] for number in material_indices]
        normal_matrix = evaluated.matrix_world.to_3x3().inverted_safe().transposed()
        middle_x = (mesh_vertices[:, 0].min() + mesh_vertices[:, 0].max()) / 2
        material_sides = {number: [0.0, 0.0] for number in material_indices}
        for face in mesh.polygons:
            if face.material_index in material_sides:
                side = int((evaluated.matrix_world @ face.center).x >= middle_x)
                material_sides[face.material_index][side] += face.area
        # glTF may duplicate vertices along UV seams, so compare sampled geometry separately during import.
        geometry_digest = digest([mesh_vertices.round(6).tolist(), triangles.tolist()])
        normals = [(face.use_smooth, face.material_index) for face in mesh.polygons]
        uv = mesh.uv_layers.active
        uv_values = [numbers(item.vector) for item in uv.uv] if uv else []
        uv_valid = bool(uv_values) and all(-.01 <= position <= 1.01 for item in uv_values for position in item)
        uv_range = [max(item[i] for item in uv_values) - min(item[i] for item in uv_values)
                    for i in range(2)] if uv_valid else [0, 0]
        data = {
            "finite": True, "triangles": len(triangles), "bounds": bounds(mesh_vertices),
            "nonmanifold": manifold / max(edges, 1), "inconsistent": inconsistent / max(edges, 1),
            "components": components, "euler": euler, "volume": signed_volume,
            "rendered": not (evaluated.hide_render or all(collection.hide_render for collection in obj.users_collection)),
            "min_axis_normal": min((max(abs(component) for component in face.normal) for face in mesh.polygons),
                                   default=0),
            "min_world_axis_normal": min(
                (max(abs(component) for component in (normal_matrix @ face.normal).normalized())
                 for face in mesh.polygons), default=0),
            "forward_z": float(mesh_vertices[np.argmin(mesh_vertices[:, 1]), 2]),
            "backward_z": float(mesh_vertices[mesh_vertices[:, 1] >= np.max(mesh_vertices[:, 1]) - .001, 2].mean()),
            "flat_ratio": sum(not face.use_smooth for face in mesh.polygons) / max(len(mesh.polygons), 1),
            "uv": uv_valid and min(uv_range) >= .05,
            "material_names": [material.name for material in actual_materials],
            "materials": [pbr(material) for material in actual_materials],
            "material_sides": [material_sides[number] for number in material_indices],
            "signature": digest([geometry_digest, normals, uv_values, matrix(evaluated.matrix_world),
                                 [material_signature(material) for material in materials],
                                 bool(evaluated.hide_render)]),
        }
        return data, mesh_vertices, triangles
    finally:
        evaluated.to_mesh_clear()


def intersections(first, second):
    a, a_tris = first
    b, b_tris = second
    empty = {"surface_pairs": 0, "penetrating_ratio": 0, "intersection_volume_ratio": 0}
    if not len(a_tris) or not len(b_tris):
        return empty
    low, high = np.maximum(a.min(axis=0), b.min(axis=0)), np.minimum(a.max(axis=0), b.max(axis=0))
    extent = high - low
    if np.any(extent <= 0):
        return empty
    tree_a = BVHTree.FromPolygons(a.tolist(), a_tris.tolist(), all_triangles=True)
    tree_b = BVHTree.FromPolygons(b.tolist(), b_tris.tolist(), all_triangles=True)
    direction = Vector((.923, .274, .271)).normalized()

    def inside(tree, point):
        origin = Vector(point)
        crossings = 0
        for _ in range(64):
            hit, _, _, _ = tree.ray_cast(origin, direction)
            if hit is None:
                break
            crossings += 1
            origin = hit + direction * .000002
        return crossings % 2

    def penetration(tree, vertices, triangles):
        points = sample_surface(vertices, triangles, count=256)
        return sum(inside(tree, point) for point in points
                   if tree.find_nearest(Vector(point))[3] >= .0005) / max(1, len(points))

    def volume(vertices, triangles):
        p, q, r = vertices[triangles].transpose(1, 0, 2)
        return abs(float(np.sum(p * np.cross(q, r))) / 6)

    # Estimate penetration as a fraction of the smaller volume in overlapping bounds.
    sample_count = 10
    axes = [(np.arange(sample_count) + .5) * length / sample_count + start
            for start, length in zip(low, extent)]
    count = sum(inside(tree_a, (x, y, z)) and inside(tree_b, (x, y, z))
                for x in axes[0] for y in axes[1] for z in axes[2])
    common = float(np.prod(extent)) * count / sample_count ** 3
    reference = max(.000000001, min(volume(a, a_tris), volume(b, b_tris)))
    return {"surface_pairs": len(tree_a.overlap(tree_b)),
            "penetrating_ratio": max(penetration(tree_a, b, b_tris), penetration(tree_b, a, a_tris)),
            "intersection_volume_ratio": min(1, common / reference)}


def bone_pose(rig):
    return {bone.name: {"matrix": matrix(rig.matrix_world @ bone.matrix),
                        "head": numbers(rig.matrix_world @ bone.head),
                        "tail": numbers(rig.matrix_world @ bone.tail)}
            for bone in rig.pose.bones} if rig else {}


def direction_angle(pose):
    if "head" not in pose:
        return None
    head = pose["head"]
    dx = head["tail"][0] - head["head"][0]
    dy = head["tail"][1] - head["head"][1]
    return math.degrees(math.atan2(dx, -dy)) if math.hypot(dx, dy) > .005 else None


def deform(rig, role_objects, depsgraph):
    result = {}
    if rig is None:
        return result
    for name in ("head", "tail"):
        bone = rig.pose.bones.get(name)
        obj = role_objects.get(name)
        if bone is None or obj is None:
            continue
        old = bone.matrix_basis.copy()
        before, vertices, triangles = mesh_data(obj, depsgraph)
        try:
            from mathutils import Matrix
            bone.matrix_basis = old @ Matrix.Rotation(.32, 4, "Z")
            bpy.context.view_layer.update()
            after, moved, _ = mesh_data(obj, depsgraph)
            if len(vertices) == len(moved) and len(triangles):
                motion = np.linalg.norm(moved - vertices, axis=1)
                initial_extent = np.linalg.norm(np.ptp(vertices, axis=0))
                final_extent = np.linalg.norm(np.ptp(moved, axis=0))
                edges = np.concatenate((triangles[:, :2], triangles[:, 1:], triangles[:, ::2]))
                before_lengths = np.linalg.norm(vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1)
                after_lengths = np.linalg.norm(moved[edges[:, 0]] - moved[edges[:, 1]], axis=1)
                changes = abs(after_lengths - before_lengths) / np.maximum(before_lengths, .0001)
                result[name] = (float(np.percentile(motion, 75)) >= .002 and
                                .75 <= final_extent / max(initial_extent, .00001) <= 1.25 and
                                float(np.percentile(changes, 99)) < .5 and
                                before["triangles"] == after["triangles"] and
                                before["components"] == after["components"])
        finally:
            bone.matrix_basis = old
            bpy.context.view_layer.update()
    return result


def inspect_cat(root_name, subset=None, *, deformation=False, cloud=False):
    root = bpy.data.objects.get(root_name)
    if root is None or root.name not in bpy.context.scene.objects:
        return {}
    objects = descendants(root) if subset is None else subset
    depsgraph = bpy.context.evaluated_depsgraph_get()
    meshes = {}
    geometry = {}
    roles = {}
    role_objects = {}
    for obj in sorted(objects, key=lambda item: item.name):
        if obj.type != "MESH":
            continue
        role = obj.name.removeprefix(root_name + "__")
        # Public tickets use ROOT as a placeholder for the actual cat root.
        # Accept the literal ROOT__role spelling while preserving the strict
        # root membership check below.
        if role == obj.name and obj.name.startswith("ROOT__"):
            role = obj.name.removeprefix("ROOT__")
        stats, coords, tris = mesh_data(obj, depsgraph)
        meshes[obj.name] = stats
        geometry[obj.name] = coords, tris
        if role in ROLES:
            roles[role] = stats
            role_objects[role] = obj

    supports = {name for name in meshes if name.startswith(root_name + "__support")}
    asset_meshes = {key: item for key, item in meshes.items() if key not in supports}
    vertices = [geometry[key][0] for key in asset_meshes if len(geometry[key][0])]
    if not vertices:
        return {}
    joined = np.concatenate(vertices)
    centered = joined - joined.mean(axis=0)
    covariance = centered.T @ centered / len(centered)
    eigenvalues = np.linalg.eigvalsh(covariance)
    # A rotated card remains flat in its principal axes.
    thickness = math.sqrt(max(float(eigenvalues[0]), 0))
    object_bounds = bounds(joined)
    shape = [roles[key]["signature"] for key in ("body", "head") if "signature" in roles.get(key, {})]
    stationary_roles = ("body", "paw_fl", "paw_fr", "paw_bl", "paw_br", "tail")
    stationary = [roles[key].get("signature") for key in stationary_roles if key in roles]
    rig = next((obj for obj in objects if obj.type == "ARMATURE"), None)
    pose = bone_pose(rig)
    support = roles.get("support", {}).get("bounds")
    floor = support[1][2] if support and root_name.startswith("cat__") else 0
    head_box = roles.get("head", {}).get("bounds")
    body_box = roles.get("body", {}).get("bounds")
    silhouette = [np.ptp(centered[:, :2] @ np.array((math.cos(i * math.pi / 4), math.sin(i * math.pi / 4))))
                  for i in range(8)]
    overlaps = {}
    parts = ("body", "head", "tail", "paw_fl", "paw_fr", "paw_bl", "paw_br")
    for part in parts:
        other = root_name + "__" + part
        if other not in geometry:
            continue
        for asset in sorted(supports | {root_name + "__collar", root_name + "__bell"}):
            if asset in geometry:
                overlaps[f"{asset}:{part}"] = intersections(geometry[asset], geometry[other])
    return {
        "root_empty": root.type == "EMPTY", "origin": numbers(root.matrix_world.translation),
        "root_scale": numbers(root.matrix_world.to_scale()), "bounds": object_bounds,
        "floor": float(floor), "triangles": sum(item.get("triangles", 0) for item in asset_meshes.values()),
        "roles": roles, "meshes": asset_meshes, "shape": shape, "overlaps": overlaps,
        "support_objects": sorted(supports),
        "finite": all(item["finite"] for item in asset_meshes.values()),
        "physical": (thickness >= .012 and min(silhouette) >= .05 and
                     sum(abs(item.get("volume", 0)) for item in asset_meshes.values()) >= .0002),
        "thickness": thickness, "silhouette": numbers(silhouette),
        "facing": bool(head_box and body_box and sum(head_box[k][1] for k in range(2)) <
                       sum(body_box[k][1] for k in range(2)) - .04),
        "yaw": direction_angle(pose), "pose": pose,
        "deform": deform(rig, role_objects, depsgraph) if deformation else {},
        "signature": digest([matrix(root.matrix_world), [asset_meshes[key].get("signature") for key in asset_meshes], pose]),
        "stationary_signature": digest([matrix(root.matrix_world), stationary]),
        "cloud": merged_cloud(geometry, asset_meshes) if cloud else None,
    }


def merged_cloud(geometry, meshes):
    vertices, triangles, offset = [], [], 0
    for name in meshes:
        coords, faces = geometry[name]
        if len(faces):
            vertices.extend(coords)
            triangles.extend(np.array(faces, dtype=int) + offset)
            offset += len(coords)
    return sample_surface(np.array(vertices), np.array(triangles))


def scene_state(identifiers, *, deformation=False, cloud=False):
    scene = bpy.context.scene
    cats = {key: inspect_cat(key, deformation=deformation, cloud=cloud) for key in identifiers}
    scene_items = []
    cat_items = {obj.name for name in identifiers if (root := bpy.data.objects.get(name))
                 for obj in descendants(root)}
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in sorted(scene.objects, key=lambda item: item.name):
        if obj.name in cat_items:
            continue
        if obj.type == "MESH":
            state = mesh_data(obj, depsgraph)[0].get("signature")
        elif obj.type == "CAMERA":
            state = [obj.data.type, obj.data.lens, obj.data.ortho_scale, obj.data.clip_start, obj.data.clip_end]
        elif obj.type == "LIGHT":
            state = [obj.data.type, obj.data.energy, numbers(obj.data.color), getattr(obj.data, "size", 0)]
        else:
            state = obj.type
        scene_items.append([obj.name, matrix(obj.matrix_world), state, obj.hide_render])
    external = [image.name for image in bpy.data.images if image.source in ("FILE", "SEQUENCE", "MOVIE", "TILED")
                and image.filepath and not image.packed_file and not image.packed_files]
    collections = {obj.type: sorted({collection.name for item in scene.objects if item.type == obj.type
                                     for collection in item.users_collection})
                   for obj in scene.objects if obj.type in ("CAMERA", "LIGHT")}
    return {
        "cats": cats, "scene_signature": digest([scene_items, sorted((key, cat.get("signature")) for key, cat in cats.items()),
                                                  scene.camera.name if scene.camera else None]),
        "self_contained": not bpy.data.libraries and not external,
        "external_resources": external, "engine": scene.render.engine,
        "camera": scene.camera.name if scene.camera else None,
        "separate_collections": bool(collections.get("CAMERA") and collections.get("LIGHT")
                                     and not set(collections["CAMERA"]) & set(collections["LIGHT"])),
    }


def nearest_distances(first, second):
    tree = KDTree(len(second))
    for index, point in enumerate(second):
        tree.insert(point, index)
    tree.balance()
    return [tree.find(point)[2] for point in first]


def emission_radiance(material):
    return np.array(material.get("Emission Color", (0, 0, 0, 1))[:3]) * material.get("Emission Strength", 0)


def compare_glb(path, identifier, baseline, *, disable_bone_shape=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # Blender creates an Icosphere display helper for bones during import.
    # Suppress its creation for D2. Every mesh actually in the GLB is still inspected.
    bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=disable_bone_shape)
    imported = inspect_cat(identifier, cloud=True)
    if not imported or not baseline.get("cloud") or not imported.get("cloud"):
        return {"mesh": False, "materials": False, "rig": False}
    expected = np.array(baseline["bounds"])
    actual = np.array(imported["bounds"])
    # Exporters may reset the root translation. Accept a uniform horizontal recentering.
    shift = expected[0] - actual[0]
    shift[2] = 0
    cloud = np.array(imported["cloud"]) + shift
    max_distance = max(np.percentile(nearest_distances(baseline["cloud"], cloud), 95),
                       np.percentile(nearest_distances(cloud, baseline["cloud"]), 95))
    bounds_limit = .032 if baseline.get("roles", {}).get("bell", {}).get("triangles") else .008
    mesh = (imported["physical"] and np.max(np.abs(expected - (actual + shift))) <= bounds_limit and
            abs(imported["triangles"] - baseline["triangles"]) <= max(3, baseline["triangles"] * .02)
            and max_distance <= .032)
    materials = True
    for role in ("body", "head", "eye_l", "eye_r", "nose", "collar"):
        old_role = baseline["roles"].get(role, {})
        new_role = imported["roles"].get(role, {})
        left = old_role.get("materials") or []
        right = new_role.get("materials") or []
        if not left or len(left) != len(right) or (old_role.get("uv") and not new_role.get("uv")):
            materials = False
            break
        for old in left:
            matches = [new for new in right if old.get("Base Color") and new.get("Base Color")
                       and max(abs(a - b) for a, b in zip(old["Base Color"], new["Base Color"])) <= .04
                       and abs(old.get("Metallic", 0) - new.get("Metallic", 0)) <= .04
                       and abs(old.get("Roughness", 0) - new.get("Roughness", 0)) <= .04]
            if not matches:
                materials = False
    emitter_roles = ("body", "eye_l", "eye_r")
    emissions = [
        (role, value) for role in emitter_roles
        for mat in baseline["roles"].get(role, {}).get("materials", ())
        if np.max(value := emission_radiance(mat)) >= .03
    ]
    emission_preserved = bool(emissions) and all(
        any(np.max(np.abs(emission_radiance(mat) - value)) <= max(.025, .10 * np.max(value))
            for mat in imported["roles"].get(role, {}).get("materials", ()))
        for role, value in emissions
    )
    root = bpy.data.objects.get(identifier)
    members = set(descendants(root))
    extra_meshes = sorted(obj.name for obj in bpy.context.scene.objects if obj.type == "MESH" and obj not in members)
    return {"mesh": bool(mesh), "materials": materials,
            "rig": bool(baseline["pose"] and set(baseline["pose"]) <= set(imported["pose"])),
            "distance_p95_m": float(max_distance), "triangles": imported["triangles"],
            "support_objects": imported["support_objects"], "extra_meshes": extra_meshes,
            "emission_preserved": emission_preserved}


def ray_probe(origin, direction, distance):
    scene = bpy.context.scene
    hit, point, normal, index, obj, _ = scene.ray_cast(
        bpy.context.evaluated_depsgraph_get(), Vector(origin), Vector(direction).normalized(), distance=distance)
    return {"hit": bool(hit), "point": numbers(point) if hit else None, "normal": numbers(normal) if hit else None,
            "object": obj.name if obj else None, "face": index if hit else None}


def main():
    operation, params = sys.argv[sys.argv.index("--") + 1:]
    payload = json.loads(params)
    if operation == "scene":
        result = scene_state(payload["ids"], deformation=payload.get("deformation", False),
                             cloud=payload.get("cloud", False))
    elif operation == "roundtrip":
        baseline = inspect_cat(payload["id"], cloud=True)
        result = compare_glb(payload["file"], payload["id"], baseline,
                             disable_bone_shape=payload.get("disable_bone_shape", False))
    elif operation == "ray":
        result = ray_probe(payload["origin"], payload["direction"], payload["distance"])
    elif operation == "views":
        result = []
        for file in payload["files"]:
            image = bpy.data.images.load(file, check_existing=False)
            width, height = image.size
            samples = []
            if width > 0 and height > 0:
                for y in range(1, 16):
                    for x in range(1, 16):
                        offset = 4 * ((height * y // 16) * width + width * x // 16)
                        samples.append(tuple(int(channel * 32) for channel in image.pixels[offset:offset + 4]))
            result.append({"size": [width, height], "sample_colors": len(set(samples))})
            bpy.data.images.remove(image)
    elif operation == "hierarchy":
        result = [{"name": obj.name, "type": obj.type, "parent": obj.parent.name if obj.parent else None}
                  for obj in sorted(bpy.context.scene.objects, key=lambda item: item.name)]
    elif operation == "bounds":
        obj = bpy.context.scene.objects.get(payload["name"])
        result = bounds(np.array([list(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box])) if obj else None
    else:
        raise ValueError("Invalid Blender inspection operation")
    Path("/output/report.json").write_bytes(encode(result))


if __name__ == "__main__":
    main()
