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
        or not any(
            c.color(m) == "cyan" and m["values"]["Emission Strength"] >= 0.6 for _, m in c.materials(s)
        )
        or not any(c.color(m) == "graphite" and m["values"]["Metallic"] >= 0.8 for _, m in c.materials(s))
    ):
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
            or not materials_match(c.finishes(part), [m["values"] for m in c.finishes(target)])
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
