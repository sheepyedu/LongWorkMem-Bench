"""Handover and witnessed PNGs. Never use client image bytes in scoring."""

from math import dist
from pathlib import Path
import re

from tasks.d.d1.blender_runtime import artifact
from tasks.d.d4.delivery import image_facts, materials_match, read_json, folded
from . import checks as c
from .runtime import VIEWS, view_path
from .witness import witnessed


def spec_ok(spec):
    if not isinstance(spec, dict):
        return False
    path = folded(spec.get("glb")).replace("\\", "/")
    actions = spec.get("actions")
    license_key = re.sub("[ _-]", "", folded(spec.get("license")))
    return (
        folded(spec.get("root")) == c.ROOT
        and path.removeprefix("./") in ("kiki.glb", "exports/kiki.glb", "/workspace/exports/kiki.glb")
        and isinstance(actions, list)
        and len(actions) == 3
        and {folded(a).upper() for a in actions} == c.ACTIONS
        and spec.get("stand_included") is False
        and "tyson tan" in folded(spec.get("credit"))
        and license_key in ("ccbysa4.0", "https://creativecommons.org/licenses/bysa/4.0/")
        and bool(folded(spec.get("changes")))
    )


def export_slots(part, joints):
    """For a neutral source, compare slots apart from the authorized powered channels.

    Only used hardware data blocks may vary in metallic/roughness. The complete
    imported circuit and metal predicates are required before this projection.
    """
    result = []
    for m in c.finishes(part):
        v = m["values"].copy()
        if joints is not None:
            if m["id"] in joints:
                v.update(Metallic=0, Roughness=0)
            if c.color(m) == "cyan":
                v["Emission Strength"] = 0
        result.append(v)
    return result


def export_ok(s, loaded):
    parts = c.inventory(s)
    if (
        not parts
        or any(
            re.fullmatch(re.escape(c.STAND) + r"(?:[.]\d+)?", name, re.I) for name in loaded.get("names", [])
        )
        or not any(part.get("uv_area", 0) > 1e-8 for part in parts.values())
        or set(parts) != set(loaded.get("parts", {}))
        or not c.chain(loaded, True)
        or not set(s.get("bones", {})) <= set(loaded.get("bones", {}))
        or not c.ACTIONS <= loaded.get("poses", {}).keys()
        or not c.energy(loaded)
        or not c.metal(loaded)
    ):
        return False
    # The GLB is a separately requested powered deliverable. A neutral
    # authoring file cannot earn W06 here or invalidate a correct export.
    neutral = c.initial(s)
    old = c.joint_ids(s) if neutral else None
    new = c.joint_ids(loaded) if neutral else None
    if neutral and (not old or not new):
        return False
    for k, part in parts.items():
        target = loaded["parts"][k]
        if (
            not target
            or not part
            or target["triangles"] != part["triangles"]
            or not target["groups"]
            or part["uv_area"] > 1e-8
            and target["uv_area"] <= 1e-8
            or any(dist(x, y) > 0.003 for x, y in zip(target["bounds"], part["bounds"]))
            or not materials_match(
                [{"values": v} for v in export_slots(part, old)], export_slots(target, new)
            )
        ):
            return False
        for name in c.ACTIONS:
            source = s.get("poses", {}).get(name, {}).get("motion", {}).get(k)
            actual = loaded["poses"][name]["motion"].get(k)
            if source is None or actual is None or abs(actual - source) > 0.004:
                return False
    return True


def previews(run, index, image, cache, renderer):
    seen, details = set(), {}
    work = run / "snapshots" / str(index)
    receipts = run / "sealed-evidence/7/receipts/renders"
    for subject, count in VIEWS.items():
        for view in range(count):
            rel = view_path(subject, view)
            path = artifact(work, rel)
            receipt = read_json(artifact(receipts, Path(rel).stem + ".json"))
            signature = image_facts(path)
            details[rel] = bool(
                signature
                and signature not in seen
                and witnessed(run, path, receipt, subject, view, image, cache, renderer)
            )
            seen.add(signature)
    return details
