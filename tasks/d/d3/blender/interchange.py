"""Validate Blender GLB import against the signed pose surfaces and actual animation clips."""

from collections import Counter
import json
from pathlib import Path
from struct import unpack

import bpy
from mathutils import Vector

from assembly import CHAIN, POSES, ROLES, ROOT, choose_pose, lamp, pack_pose


def glb_document(path):
    with path.open("rb") as stream:
        magic, version, length = unpack("<4sII", stream.read(12))
        chunk, kind = unpack("<I4s", stream.read(8))
        if magic != b"glTF" or version != 2 or length != path.stat().st_size or kind != b"JSON":
            raise ValueError("Invalid GLB header")
        if not 2 <= chunk <= min(8_000_000, length-20):
            raise ValueError("Invalid GLB JSON length")
        value = json.loads(stream.read(chunk))
        if not isinstance(value, dict):
            raise ValueError("GLB JSON must contain an object")
        return value


def material_match(left, right, role):
    if not left.materials or not right.materials or (left.uv and not right.uv):
        return False

    def close(a, b):
        if not a or not b:
            return False
        for key in ("Base Color", "Metallic", "Roughness"):
            if key not in a or key not in b:
                return False
            u, v = a[key], b[key]
            if (max(abs(x-y) for x, y in zip(u, v)) if isinstance(u, list) else abs(u-v)) > .045:
                return False
        if role == "bulb" and abs(a.get("Transmission Weight", 0)-b.get("Transmission Weight", 0)) > .045:
            return False
        if role == "filament":
            u = [v*a.get("Emission Strength", 0) for v in a.get("Emission Color", [0]*4)[:3]]
            v = [v*b.get("Emission Strength", 0) for v in b.get("Emission Color", [0]*4)[:3]]
            if max(abs(x-y) for x, y in zip(u, v)) > max(.02, .07*max(u)) or max(v) < .04:
                return False
        return True

    return all(any(close(a, b) for b in right.materials) for a in left.materials) and all(
        any(close(a, b) for a in left.materials) for b in right.materials)


def surface_error(left, right):
    if len(left.triangles) != len(right.triangles):
        return None

    def directed(a, b):
        points = [Vector(v) for v in a.vertices]
        samples = points + [sum((points[i] for i in t), Vector())/3 for t in a.triangles]
        return max(b.tree.find_nearest(p)[3] for p in samples)

    return max(directed(left, right), directed(right, left))


def compare(path, reference):
    doc = glb_document(path)
    if any(item.get("uri") for item in doc.get("buffers", []) + doc.get("images", [])):
        return {"error": "The GLB references an external resource"}
    nodes = doc.get("nodes", [])
    mesh_names = Counter(item.get("name") for item in nodes if "mesh" in item)
    expected = Counter(ROOT + "__" + name for name in ROLES)
    clips = doc.get("animations", [])
    names = [anim.get("name") for anim in clips]
    if mesh_names != expected or set(names) != set(POSES) or len(names) != 4:
        return dict(meshes=sorted(str(k) for k in mesh_names), clips=names, clean=False)
    joints = set()
    for skin in doc.get("skins", []):
        joints.update(nodes[index].get("name") for index in skin["joints"])
    if not set((*CHAIN, "counterweight")) <= joints or doc.get("cameras"):
        return {"rig": sorted(str(joint) for joint in joints), "clean": False}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path), disable_bone_shape=True)
    root, rig, objects = lamp()
    # Some exporter layouts name the armature after its mesh or skin. Accept a unique
    # descendant armature as long as the entire physical lamp lives under its root.
    if root and not rig:
        rigs = [obj for obj in root.children_recursive if obj.type == "ARMATURE"]
        rig = rigs[0] if len(rigs) == 1 else None
    extras = [obj.name for obj in bpy.context.scene.objects
              if obj.type in {"MESH", "CAMERA", "LIGHT"} and obj not in objects.values()]
    if not root or not rig or set(objects) != set(ROLES) or extras:
        return {"clean": False, "extras": extras, "parts": sorted(objects)}
    tracks = rig.animation_data.nla_tracks if rig.animation_data else ()
    imported = {track.name: track.strips[0].action for track in tracks if len(track.strips)==1}
    roundtrip = {}
    for pose in POSES:
        poses = {role: shape for role, shape in reference.get(pose, {}).items() if role in ROLES}
        action = imported.get(pose) or bpy.data.actions.get(pose)
        if set(poses) != set(ROLES) or not action or not choose_pose(rig, action.name, frame=float(action.frame_range[0])):
            roundtrip[pose] = {"ok": False}
            continue
        _, actual = pack_pose(rig, objects, public=True)
        if actual.keys() != poses.keys():
            roundtrip[pose] = {"ok": False}
            continue
        errors = {role: surface_error(poses[role], actual[role]) for role in ROLES}
        materials = {role: material_match(poses[role], actual[role], role) for role in ROLES}
        bound = all(err is not None and err <= .002 for err in errors.values())
        neutral = all(materials.values())
        roundtrip[pose] = {"ok": bool(bound and neutral), "surface_error_m": errors, "materials": materials}
    return {"clean": True, "clips": names, "poses": roundtrip}
