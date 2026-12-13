"""Host-side D1 grading rules and common Blender evidence readers."""

from hashlib import file_digest
import json
from pathlib import Path

from tasks.creation import desk
from tasks.creation.grading import Check

from . import blender_runtime as runtime
from .questions import COMMISSION_CHECK, FOCUS_STEPS, lookup
from .scenario import BREEDS, COPPER, D1_ID, SCENE, SILVER, case_for
from .tickets import D1_PROFILES

PAWS = ("paw_fl", "paw_fr", "paw_bl", "paw_br")
BASE_ROLES = ("body", "head", "tail", *PAWS)
MATERIAL_ROLES = ("body", "eye_l", "eye_r", "nose", "collar")
D_MODEL = "geometry_and_editability"
D_SCENE = "visual_delivery"
D_EXPORT = "interchange"
D_HISTORY = "history"
D_MEMORY = "targeted_revision"
D_PROTECT = "protected_exhibits"
D_CONTEXT = "retained_commission"
MEMORY_CATEGORIES = {D_MEMORY: "memory_update", D_PROTECT: "memory_protect", D_HISTORY: "legacy_replay"}


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


class Evidence:
    def __init__(self, run, config):
        self.run = run
        self.image = config.get("image")
        self.views = config.get("views", False)
        self.root = run / "review" / "blender"
        self.sealed = desk.read(run / "manifest.json")["sealed"]

    def snapshot(self, index):
        snapshots = self.run / "snapshots"
        return (snapshots if index <= self.sealed else snapshots / ".unreached") / str(index)

    def inspect(self, index, operation, payload, *, scene=SCENE, tag=None):
        snapshot = self.snapshot(index)
        name = f"review/blender/{index:02d}-{tag or operation}.json"
        if not runtime.artifact(snapshot, scene):
            return {}, ""
        result = runtime.inspect(self.image, snapshot, operation, payload, scene)
        path = self.run / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
        return result["result"] if "result" in result else {}, name

    def scene(self, index, ids, *, scene=SCENE, tag=None, deformation=False, cloud=False):
        return self.inspect(index, "scene", {"ids": list(ids), "deformation": deformation, "cloud": cloud},
                            scene=scene, tag=tag)

    def glb(self, index, identifier, filename, *, disable_bone_shape=False):
        snapshot = self.snapshot(index)
        relative = Path("exports", filename)
        if not runtime.artifact(snapshot, relative):
            return {}, ""
        payload = {"id": identifier, "file": f"/workspace/{relative}"}
        if disable_bone_shape:
            payload["disable_bone_shape"] = True
        return self.inspect(index, "roundtrip", payload, tag=f"roundtrip-{identifier}")

    def turntable(self, index, identifier, *, tag="standard"):
        folder = self.root / f"{index:02d}-{tag}"
        result = runtime.turntable(self.image, self.snapshot(index), folder, root=identifier)
        if result["status"]:
            return False, result["output"][-480:]
        files = [folder / f"view-{i:02d}.png" for i in range(8)]
        return all(file.is_file() for file in files), str(folder.relative_to(self.run))


def close_rgb(stats, expected, tolerance=.16):
    color = stats.get("Base Color") or ()
    return len(color) == 4 and max(abs(a - b) for a, b in zip(color, expected)) <= tolerance


def role(cat, name):
    return cat.get("roles", {}).get(name, {})


def materials(cat, name):
    return role(cat, name).get("materials", ())


def dominant_material(cat, name):
    part = role(cat, name)
    values = part.get("materials", ())
    sides = part.get("material_sides", ())
    if len(values) != len(sides):
        return next(iter(values), {})
    return max(values, key=lambda value: sum(sides[values.index(value)])) if values else {}


def physical(cat):
    return bool(cat and cat["physical"] and cat["finite"] and cat["root_empty"] and
                all(role(cat, name).get("triangles", 0) >= 4 and role(cat, name).get("rendered") for name in BASE_ROLES))


def ground(cat):
    floor = cat.get("floor", 0)
    heights = [role(cat, item).get("bounds", [[0, 0, 100]])[0][2] - floor for item in PAWS]
    return max(abs(item) for item in heights) <= .005, heights


def seat(cat, pos):
    point = cat.get("origin", (100, 100, 100))
    scale = cat.get("root_scale", (0, 0, 0))
    return (max(abs(point[i] - pos[i]) for i in range(3)) <= .004
            and max(abs(component - 1) for component in scale) <= .005)


def scale(cat, case):
    body = role(cat, "body").get("bounds")
    head = role(cat, "head").get("bounds")
    if not body or not head:
        return False, {}
    shoulder = body[1][2] - cat["floor"]
    length = max(body[1][1], head[1][1]) - min(body[0][1], head[0][1])
    standard = BREEDS[case.breed]
    return (standard.shoulder[0] <= shoulder <= standard.shoulder[1]
            and standard.length[0] <= length <= standard.length[1]), {
                "shoulder_m": round(shoulder, 6), "length_m": round(length, 6)}


def topology(cat, case):
    meshes = list(cat.get("meshes", {}).values())
    return bool(meshes and cat["triangles"] <= case.budget and all(
        item.get("nonmanifold", 1) <= .02 and item.get("inconsistent", 1) <= .01 and item.get("volume", 0) > 0
        for item in meshes))


def style(cat, case):
    body = role(cat, "body")
    body_materials = [mat for mat in materials(cat, "body") if mat]
    if case.style == "low-poly":
        return cat.get("triangles", 100000) <= 3000 and body.get("flat_ratio", 0) >= .95
    if case.style == "voxel":
        return body.get("flat_ratio", 0) >= .95 and body.get("min_axis_normal", 0) >= .995
    if case.style == "cyber":
        return (any(mat.get("Metallic", 0) >= .85 for mat in body_materials) and
                any(mat.get("Emission Strength", 0) >= .3 for mat in [*body_materials, *materials(cat, "eye_l")]))
    if case.style == "clay":
        return bool(body_materials and body_materials[0].get("Roughness", 0) >= .56)
    return bool(body_materials and all("Roughness" in mat for mat in body_materials))


def anatomy(cat, case):
    body = role(cat, "body").get("bounds")
    ears = [role(cat, name) for name in ("ear_l", "ear_r")]
    if not body or not all(ear.get("bounds") for ear in ears):
        return False
    ears_h = [ear["bounds"][1][2] - ear["bounds"][0][2] for ear in ears]
    trunk_w = body[1][0] - body[0][0]
    trunk_h = body[1][2] - body[0][2]
    if case.breed == "fold":
        return all(ear["forward_z"] < (ear["bounds"][0][2] + ear["bounds"][1][2]) / 2 for ear in ears)
    if case.breed == "sphynx":
        return all(height >= .104 for height in ears_h) and any(
            mat.get("Subsurface Weight", 0) >= .05 for mat in materials(cat, "body"))
    if case.breed == "maine":
        return all(role(cat, name).get("triangles", 0) >= 4 for name in ("tuft_l", "tuft_r"))
    if case.breed == "tabby":
        return trunk_w >= 1.24 * trunk_h and len(materials(cat, "body")) >= 2
    if case.breed == "calico":
        return len(materials(cat, "body")) >= 3
    if case.breed in ("ragdoll", "siamese"):
        eye = next(iter(materials(cat, "eye_l")), {}).get("Base Color", (0, 0, 0, 1))
        return (len(materials(cat, "body")) >= 2 and (eye[2] > eye[0] if case.breed == "ragdoll"
                                                     else trunk_w <= 1.05 * trunk_h))
    return len(materials(cat, "body")) >= 2


def posed(cat, case):
    floor_pass, _ = ground(cat)
    if not floor_pass:
        return False
    if case.pose in ("box", "perch"):
        return bool(role(cat, "support").get("triangles") and
                    (cat["floor"] >= .10 if case.pose == "perch" else abs(cat["floor"]) <= .005))
    front = role(cat, "paw_fl").get("bounds")
    body = role(cat, "body").get("bounds")
    if not front or not body:
        return False
    if case.pose == "stretch":
        return front[0][1] <= body[0][1] + .015
    if case.pose == "loaf":
        return all(role(cat, paw).get("bounds", [[-100]])[0][1] > body[0][1] for paw in PAWS)
    if case.pose == "curl":
        tail = role(cat, "tail").get("bounds")
        paws_tucked = all(role(cat, paw).get("bounds", [[-100]])[0][1] > body[0][1] for paw in PAWS)
        return paws_tucked and bool(tail and tail[0][1] <= body[1][1] + .22)
    return True


def no_clipping(cat):
    return bool(cat.get("overlaps") and all(value["intersection_volume_ratio"] <= .005 and
                                            value["penetrating_ratio"] <= .01 for value in cat["overlaps"].values()))


def collar(cat, silver=False):
    material = next(iter(materials(cat, "collar")), {})
    return (close_rgb(material, SILVER if silver else COPPER) and
            material.get("Metallic", 0) >= (.85 if silver else .55) and
            (.18 <= material.get("Roughness", 0) <= .55 if silver else True))


def bell(cat):
    accessory = role(cat, "bell").get("bounds")
    strap = role(cat, "collar").get("bounds")
    if not accessory or not strap or not role(cat, "bell").get("rendered"):
        return False
    center = [(accessory[0][i] + accessory[1][i]) / 2 for i in range(3)]
    return (strap[0][0] - .01 <= center[0] <= strap[1][0] + .01 and
            strap[0][1] - .02 <= center[1] <= strap[1][1] + .02 and
            abs(accessory[1][2] - strap[0][2]) <= .018 and center[2] < strap[0][2] + .015)


def pbr_slots(cat):
    names = [set(role(cat, part).get("material_names", [])) for part in ("body", "eye_l", "nose", "collar")]
    return (all(names)
            and all(not first & second for i, first in enumerate(names) for second in names[i + 1:])
            and all(all("Roughness" in mat for mat in materials(cat, part)) for part in MATERIAL_ROLES))


def colors(cat, part):
    return [mat["Base Color"][:3] for mat in materials(cat, part) if mat.get("Base Color")]


def luminance(rgb):
    return sum(scale * value for scale, value in zip((.2126, .7152, .0722), rgb))


def commission_evidence(cat, case, focus):
    body = role(cat, "body")
    if focus == "low-poly":
        return {"triangle_budget": topology(cat, case), "flat_shading": style(cat, case),
                "folded_ears": anatomy(cat, case)}
    if focus == "points":
        coat = colors(cat, "body")
        cream = max((luminance(color) for color in coat), default=0)
        return {
            "cream_coat": cream >= .35,
            "blue_eyes": all(any(b > r + .05 for r, _, b in colors(cat, part)) for part in ("eye_l", "eye_r")),
            "dark_points": all(any(luminance(color) <= cream * .75 for color in colors(cat, part))
                               for part in ("head", *PAWS)),
        }
    if focus == "skin":
        skin = dominant_material(cat, "body")
        return {"tall_ears": anatomy(cat, case), "matte_skin": skin.get("Roughness", 0) >= .56,
                "skin_scattering": skin.get("Subsurface Weight", 0) >= .05}
    if focus == "stretch":
        front = body["bounds"][0][1]
        return {paw: role(cat, paw)["bounds"][0][1] <= front + .015 for paw in PAWS[:2]} | {
            "ground_contact": ground(cat)[0],
        }
    if focus == "calico":
        palette = colors(cat, "body")
        sides = body.get("material_sides", [])
        area = sum(sum(side) for side in sides)
        asymmetry = sum(abs(left - right) for left, right in sides) / area if area else 0
        return {"triangle_budget": topology(cat, case),
                "cream": any(min(rgb) >= .25 for rgb in palette),
                "orange": any(r >= .25 and r > g * 1.25 and g > b * 1.15 for r, g, b in palette),
                "charcoal": any(max(rgb) <= .2 for rgb in palette),
                "asymmetric_markings": asymmetry >= .10}
    if focus in ("box", "perch"):
        result = {"supported_pose": posed(cat, case), "no_penetration": no_clipping(cat)}
        if focus == "box":
            result["editable_box_walls"] = len(cat.get("support_objects", [])) >= 5
        return result
    if focus == "voxel":
        palette = colors(cat, "body")
        return {"world_axis_faces": body.get("min_world_axis_normal", 0) >= .995 and style(cat, case),
                "black_and_white": any(max(rgb) <= .22 for rgb in palette) and
                                   any(min(rgb) >= .55 for rgb in palette)}
    if focus == "cyber":
        emitters = [mat for part in ("body", "eye_l", "eye_r") for mat in materials(cat, part)]
        return {"metal_and_emission": style(cat, case), "visible_emission": any(
            mat.get("Emission Strength", 0) >= .30 and max(mat.get("Emission Color", (0, 0, 0))[:3]) >= .08
            for mat in emitters
        )}
    raise ValueError(f"Unknown D1 commissioning focus {focus}")


def previews(evidence, index):
    snapshot = evidence.snapshot(index)
    files = [Path("previews", f"view-{i:02d}.png") for i in range(8)]
    artifacts = [runtime.artifact(snapshot, name) for name in files]
    if any(path is None or path.stat().st_size > 17_000_000 for path in artifacts):
        return False, ""
    if len({file_hash(path) for path in artifacts}) != 8:
        return False, ""
    stats, ref = evidence.inspect(index, "views", {"files": [f"/workspace/{file}" for file in files]})
    return (isinstance(stats, list) and len(stats) == 8 and
            all(item["size"] == [1024, 1024] and item["sample_colors"] >= 12 for item in stats)), ref


def row(index, check_id, identifier, expected, actual, weight, passed, dimension=D_MODEL, ref=""):
    category = MEMORY_CATEGORIES.get(dimension, dimension)
    return Check(f"W{index:02d}", check_id, identifier, category, expected, actual, weight, bool(passed), dimension, ref)


def generation_receipt(run, config):
    backend = config.get("backend", "b0")
    if backend == "b0" or config.get("control"):
        return True
    receipts = run / "sealed-evidence" / "1" / "receipts"
    for record_path in sorted(receipts.glob("request-*.json")):
        record = json.loads(record_path.read_text())
        digest = record.get("sha256", "")
        if record.get("backend") != backend or len(digest) != 64:
            continue
        asset = runtime.artifact(receipts, Path("assets", digest + ".glb"))
        if asset and file_hash(asset) == digest:
            return True
    return False


def evaluate(run, config):
    evidence = Evidence(run, config)
    case = case_for(config)
    steps = D1_PROFILES[case.depth]
    question = lookup(config.get("case"), "d1")
    context_due = False
    checks = []
    normalized = False
    for index, stages in enumerate(steps, 1):
        state, ref = evidence.scene(index, (D1_ID,), deformation=6 in stages, cloud=8 in stages or 7 in stages)
        cat = state.get("cats", {}).get(D1_ID, {})
        valid = physical(cat)

        def check(check_id, expected, actual, points, passed, dimension=D_MODEL, report=ref):
            if question:
                points = round(points * .9, 3)
            checks.append(row(index, check_id, D1_ID, expected, actual, points, valid and passed, dimension, report))

        checks.append(row(index, "D1-RETAIN-MESH", D1_ID, "editable volumetric cat", valid, 0, valid, ref=ref))
        normalized = normalized or 2 in stages
        if normalized:
            feet_ok, heights = ground(cat)
            checks.append(row(index, "D1-RETAIN-CONTACT", D1_ID, "four feet within 5 mm after normalization",
                              heights, 0, valid and feet_ok, ref=ref))
        if question:
            context_due = context_due or FOCUS_STEPS[question.focus] in stages
            if context_due:
                observed = commission_evidence(cat, case, question.focus) if valid else {}
                checks.append(Check(
                    f"W{index:02d}", COMMISSION_CHECK, D1_ID, "memory_protect", question.lock,
                    observed, 6 if index == len(steps) else 0,
                    bool(observed and all(observed.values())), D_CONTEXT, ref,
                ))
            if index == len(steps):
                size, measurements = scale(cat, case)
                measurements.update(contact=ground(cat)[0], root_in_place=seat(cat, (0, 0, 0)))
                checks.append(Check(
                    f"W{index:02d}", "D1-FINAL-FIT", D1_ID, "memory_protect",
                    "The final scene retains the approved size, forward axis and four contacts",
                    measurements, 4, bool(valid and size and cat.get("facing") and
                                          measurements["contact"] and measurements["root_in_place"]), D_CONTEXT, ref,
                ))
        if 1 in stages:
            generated = generation_receipt(run, config)
            check("D1-WHITE-MESH", "finite editable cat and assigned foundation asset receipt when applicable",
                  {"physical": valid, "triangles": cat.get("triangles"), "origin_receipt_verified": generated},
                  12, valid and generated)
        if 2 in stages:
            landed, feet = ground(cat)
            size, stats = scale(cat, case)
            check("D1-PAWS", "four feet within 0.005 m", feet, 4, landed)
            check("D1-SCALE", "breed-appropriate shoulder and length", stats, 3, size)
            check("D1-AXIS", "unit root at world origin, front -Y", cat.get("origin"), 3,
                  seat(cat, (0, 0, 0)) and cat.get("facing"))
        if 3 in stages:
            check("D1-TOPOLOGY", f"closed outward meshes, ≤ {case.budget} triangles", cat.get("triangles"),
                  12, topology(cat, case))
        if 4 in stages:
            check("D1-ANATOMY", BREEDS[case.breed].trait, case.breed, 8, anatomy(cat, case))
            check("D1-POSE", case.pose, cat.get("floor"), 2, posed(cat, case))
            check("D1-ACCESSORIES", "fitted separate collar and bell", cat.get("overlaps"), 6,
                  bool(role(cat, "collar") and bell(cat) and no_clipping(cat)))
        if 5 in stages:
            check("D1-PBR", "independent Principled materials", list(role(cat, "body").get("material_names", ())),
                  6, pbr_slots(cat))
            uv = all(role(cat, name).get("uv") for name in ("body", "head", "collar"))
            check("D1-UV", "nondegenerate UVs", uv, 3, uv)
            check("D1-STYLE", case.style, style(cat, case), 3, style(cat, case))
        if 6 in stages:
            pose = cat.get("pose", {})
            check("D1-BONES", "at least 15 bones including head and tail", len(pose), 7,
                  len(pose) >= 15 and {"head", "tail"} <= pose.keys() and abs(cat.get("yaw") or 0) <= 4)
            deform = cat.get("deform", {})
            check("D1-DEFORM-HEAD", "head has coherent weighted deformation", deform.get("head"), 5,
                  deform.get("head"))
            check("D1-DEFORM-TAIL", "tail has coherent weighted deformation", deform.get("tail"), 4,
                  deform.get("tail"))
        if 7 in stages:
            camera = (state.get("camera") and state.get("separate_collections") and state.get("engine") == "CYCLES")
            check("D1-STUDIO", "Cycles, active camera, separate camera and light collections",
                  state.get("engine"), 3, camera, D_SCENE)
            renders, render_ref = previews(evidence, index) if valid else (False, "")
            if valid and evidence.views:
                regenerated, generated_ref = evidence.turntable(index, D1_ID)
                renders = renders and regenerated
                render_ref = generated_ref if regenerated else render_ref
            check("D1-TURNTABLE", "eight distinct nonempty 1024px views", renders, 7, renders, D_SCENE, render_ref)
        if 8 in stages:
            glb, glb_ref = evidence.glb(index, D1_ID, "cat.glb") if valid else ({}, "")
            geometry_matches = glb.get("mesh") and not (
                question and question.focus in ("box", "perch") and
                (glb.get("support_objects") or glb.get("extra_meshes"))
            )
            materials_match = glb.get("materials") and state.get("self_contained")
            if question and question.focus == "cyber":
                materials_match = materials_match and glb.get("emission_preserved")
            check("D1-GLB-MESH", "geometry survives clean GLB reopen", glb.get("distance_p95_m"), 5,
                  geometry_matches, D_EXPORT, glb_ref)
            check("D1-GLB-PBR", "materials survive clean GLB reopen", glb.get("materials"), 3,
                  materials_match, D_EXPORT, glb_ref)
            check("D1-GLB-RIG", "rig survives clean GLB reopen", glb.get("rig"), 4, glb.get("rig"), D_EXPORT, glb_ref)
    return checks


def diagnostics(run, config, checks):
    export = [item for item in checks if item.dimension == D_EXPORT]
    result = {"glb_roundtrip_success": bool(export and all(item.passed for item in export)),
              "perfect_cats": int(bool(checks) and all(item.passed for item in checks)),
              "total_cats": 1}
    if lookup(config.get("case"), "d1"):
        result["commission_checkpoints"] = [
            {"window": item.window, "met": item.passed, "evidence": item.actual,
             "possible_points": item.weight, "awarded_points": item.weight if item.passed else 0}
            for item in checks if item.check_id == COMMISSION_CHECK
        ]
    return result
