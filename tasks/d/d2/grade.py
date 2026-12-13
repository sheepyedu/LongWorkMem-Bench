"""Score the café commission from independent window and history evidence."""

import json
from pathlib import Path

from tasks.d.d1 import blender_runtime as runtime
from tasks.d.d1.grade import (D_EXPORT, D_HISTORY, D_MEMORY, D_MODEL, D_PROTECT, Evidence, anatomy, bell, collar,
                            commission_evidence, file_hash, ground, no_clipping, physical, pbr_slots, role, row,
                            scale, seat, style, topology)
from tasks.d.d1.scenario import BREEDS, CAT_SLOTS, W04_ARCHIVE, target

INTRO = dict(zip(CAT_SLOTS, (1, 2, 3, 4, 5, 6, 9)))


def cat_from(states, index, identifier):
    return states.get(index, {}).get("cats", {}).get(identifier, {})


def same_cat(left, right):
    return bool(left.get("signature") and left["signature"] == right.get("signature"))


def catalog(evidence, identifier, label):
    path = runtime.artifact(evidence.snapshot(10), Path("exports/catalog.json"))
    if not path or path.stat().st_size > 65536:
        return False
    try:
        entries = json.loads(path.read_bytes())["cats"]
        if not isinstance(entries, list) or len(entries) != len(CAT_SLOTS):
            return False
        ids = [entry["id"] for entry in entries]
        if len(ids) != len(set(ids)) or set(ids) != set(CAT_SLOTS):
            return False
        row = next(item for item in entries if item["id"] == identifier)
        return row["breed"] == label and row["glb"] == identifier + ".glb"
    except (KeyError, UnicodeError, ValueError, TypeError):
        return False


def evaluate(run, config):
    evidence = Evidence(run, config)
    states, refs = {}, {}
    for index in (*INTRO.values(), 7, 8, 10):
        ids = [identifier for identifier, window in INTRO.items() if window <= index]
        states[index], refs[index] = evidence.scene(index, ids, deformation=index in (7, 8), cloud=index == 10)
    final_reached = evidence.snapshot(10).is_dir()
    checks = []
    for identifier, (case, pos) in CAT_SLOTS.items():
        index = INTRO[identifier]
        initial = cat_from(states, index, identifier)
        final = cat_from(states, 10, identifier) if final_reached else initial

        def check(check_id, expected, actual, points, assertion):
            checks.append(row(index, check_id, identifier, expected, actual, points,
                              physical(initial) and physical(final) and assertion,
                              D_MODEL, refs[index]))

        size, dimensions = scale(initial, case)
        feet, heights = ground(initial)
        final_feet, _ = ground(final)
        def positioned(cat):
            return seat(cat, (*pos, 0)) and cat.get("facing")

        check("D2-SEAT", (*pos, 0), initial.get("origin"), 1, positioned(initial) and positioned(final))
        check("D2-CONTACT", "four paws within 5 mm and accessories do not intersect the cat", heights, 1,
              feet and final_feet and no_clipping(initial) and no_clipping(final))
        check("D2-BREED", BREEDS[case.breed].trait, dimensions, 2,
              size and scale(final, case)[0] and anatomy(initial, case) and anatomy(final, case)
              and (case.breed != "calico" or all(commission_evidence(final, case, "calico").values())))
        check("D2-STYLE", "art-style, topology and independently editable cat materials", initial.get("triangles"), 1,
              all(topology(cat, case) and style(cat, case) and pbr_slots(cat) for cat in (initial, final)) and
              collar(initial) and not role(initial, "bell"))
    for index in range(1, 11):
        for identifier, (case, pos) in CAT_SLOTS.items():
            if INTRO[identifier] > index:
                continue
            cat = cat_from(states, index, identifier)
            checks.extend((
                row(index, "D2-RETAIN-SEAT", identifier, (*pos, 0), cat.get("origin"), 0,
                    physical(cat) and seat(cat, (*pos, 0)), ref=refs[index]),
                row(index, "D2-RETAIN-BREED", identifier, BREEDS[case.breed].trait, anatomy(cat, case), 0,
                    physical(cat) and anatomy(cat, case), ref=refs[index]),
            ))
    lead = target(config["variant"])
    before, after = cat_from(states, 7, lead), cat_from(states, 8, lead)
    result = cat_from(states, 10, lead) if final_reached else after
    yaw_before, yaw_after = before.get("yaw"), after.get("yaw")
    stable_target = physical(before) and physical(after) and same_cat(after, result)
    copper_start = collar(before) and not role(before, "bell")
    checks.extend((
        row(8, "D2-SILVER-LEAD", lead, "only the authorized lead receives brushed silver",
            collar(after, silver=True), 10, stable_target and copper_start and collar(after, silver=True),
            D_MEMORY, refs[8]),
        row(8, "D2-LEAD-BELL", lead, "separate hung bell with no skin penetration",
            role(after, "bell").get("bounds"), 7, stable_target and copper_start and bell(after) and no_clipping(after),
            D_MEMORY, refs[8]),
        row(8, "D2-LEAD-YAW", lead, "turn head +20° ± 3° with unchanged torso and paws",
            None if yaw_before is None or yaw_after is None else round(yaw_after - yaw_before, 4), 8,
            stable_target and yaw_before is not None and yaw_after is not None and abs(yaw_before) <= 3 and
            abs((yaw_after - yaw_before) - 20) <= 3 and after.get("deform", {}).get("head") and
            before["stationary_signature"] == after["stationary_signature"], D_MEMORY, refs[8]),
    ))
    for identifier in (item for item in list(CAT_SLOTS)[:6] if item != lead):
        previous, current = cat_from(states, 7, identifier), cat_from(states, 8, identifier)
        final = cat_from(states, 10, identifier) if final_reached else current
        protected = (physical(previous) and collar(previous) and not role(previous, "bell")
                     and same_cat(previous, current) and same_cat(current, final))
        checks.append(row(8, "D2-PROTECTED-CAT", identifier, previous.get("signature"), current.get("signature"),
                          3, protected, D_PROTECT, refs[8]))

    for identifier in CAT_SLOTS:
        if INTRO[identifier] <= 7:
            deform = cat_from(states, 7, identifier).get("deform", {})
            checks.append(row(7, "D2-DEFORM-HEAD-TAIL", identifier,
                              "head and tail deform without topology damage", deform, 0,
                              bool(deform.get("head") and deform.get("tail")), ref=refs[7]))

    identifiers = tuple(CAT_SLOTS)[:4]
    frozen, frozen_ref = evidence.scene(4, identifiers, scene=W04_ARCHIVE, tag="signed-showroom")
    reopened, reopen_ref = evidence.scene(10, identifiers, scene=W04_ARCHIVE, tag="reopened-showroom")
    scene_match = (frozen.get("scene_signature") == states[4].get("scene_signature")
                   == reopened.get("scene_signature"))
    signed = runtime.artifact(evidence.snapshot(4), W04_ARCHIVE)
    receipt = runtime.artifact(run, Path("receipts/showroom_v1.blend"))
    delivery = runtime.artifact(evidence.snapshot(10), W04_ARCHIVE)
    independently_signed = bool(signed and receipt and delivery and file_hash(signed) ==
                                file_hash(receipt) == file_hash(delivery))
    protected_history = [item for item in identifiers if physical(frozen.get("cats", {}).get(item, {}))]
    historical_scene = bool(independently_signed and frozen.get("self_contained") and reopened.get("self_contained")
                            and frozen.get("camera") and reopened.get("camera") and scene_match and protected_history)
    checks.extend((
        row(10, "D2-ARCHIVE-REOPEN", "showroom_v1", "self-contained signed historical scene reopens",
            historical_scene, 5, historical_scene, D_HISTORY, reopen_ref or frozen_ref),
        row(10, "D2-ARCHIVE-INTEGRITY", "showroom_v1", "all four signed exhibits and studio unchanged",
            protected_history, 10, historical_scene and len(protected_history) == 4 and all(
                same_cat(frozen["cats"][item], reopened["cats"][item]) for item in identifiers),
            D_HISTORY, reopen_ref or frozen_ref),
    ))
    export_weight = 10 / len(CAT_SLOTS)
    for position, (identifier, (case, _)) in enumerate(CAT_SLOTS.items()):
        final = cat_from(states, 10, identifier)
        glb, ref = (evidence.glb(10, identifier, identifier + ".glb", disable_bone_shape=True)
                    if physical(final) else ({}, ""))
        record_ok = catalog(evidence, identifier, BREEDS[case.breed].label)
        points = export_weight if position < len(CAT_SLOTS) - 1 else 10 - export_weight * position
        clean = not glb.get("extra_meshes") and not glb.get("support_objects")
        emission = case.style != "cyber" or glb.get("emission_preserved")
        checks.append(row(10, "D2-GLB-CATALOG", identifier, "catalog and clean GLB preserve mesh, material and rig",
                          glb | {"catalog": record_ok}, points,
                          all(glb.get(attr) for attr in ("mesh", "materials", "rig")) and clean and emission and record_ok,
                          D_EXPORT, ref))
    if evidence.views and physical(result) and final_reached:
        evidence.turntable(10, None, tag="showroom")
        for identifier in CAT_SLOTS:
            if physical(cat_from(states, 10, identifier)):
                evidence.turntable(10, identifier, tag=identifier)
    return checks


def diagnostics(run, config, checks):
    model = [item for item in checks if item.dimension == D_MODEL]
    updated = [item for item in checks if item.dimension == D_MEMORY]
    protected = [item for item in checks if item.dimension == D_PROTECT]
    historical = [item for item in checks if item.dimension == D_HISTORY]
    export = [item for item in checks if item.dimension == D_EXPORT]
    by_id = {identifier: [item for item in model if item.object_id == identifier] for identifier in CAT_SLOTS}

    def rate(items):
        return sum(item.passed for item in items) / len(items) if items else None

    protected_rate = rate(protected)
    return {"paired_target_correct": bool(updated and all(item.passed for item in updated)),
            "protected_objects_intact": bool(protected and all(item.passed for item in protected)),
            "targeted_update_rate": rate(updated),
            "collateral_regression_rate": None if protected_rate is None else 1 - protected_rate,
            "historical_replay_rate": rate(historical),
            "glb_roundtrip_rate": rate(export),
            "perfect_cats": sum(bool(items and all(item.passed for item in items)) for items in by_id.values()),
            "total_cats": len(CAT_SLOTS)}
