"""Host checks for the sealed product catalog, binary assets and view receipts."""
import json
from math import isfinite
from pathlib import Path
import re
from struct import error as StructError, unpack

from tasks.creation import desk
from tasks.d.d1.blender_runtime import artifact

from .runtime import VIEWS, view_path
from .witness import witnessed

IDS = tuple(f"FIG-{i:02d}" for i in range(1, 7))
SHARED = (IDS[0], IDS[1], IDS[3], IDS[4])
MATTE, HIDDEN = IDS[2], IDS[5]
ROLES = {"base", "body", "head", "ear_l", "ear_r", "eye_l", "eye_r", "prop"}


def subject_present(parts):
    """Require the actual character and detail meshes in cross-stage comparisons.

    The dedicated geometry checks require a canonical prop. Preservation instead
    compares every submitted name and signature, including misnamed details.
    """
    core = ROLES - {"prop"}
    details = parts.keys() - core - {"ring", "case"}
    return core <= parts.keys() and any(not r.startswith(("paw", "foot", "feet")) for r in details)


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def reject(value):
    raise ValueError("Non-finite number")


def number(value):
    result = float(value)
    return result if isfinite(result) else reject(value)


def read_json(path):
    try:
        if path and path.stat().st_size <= 1_000_000:
            return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique,
                              parse_constant=reject, parse_float=number)
    except (OSError, ValueError, RecursionError):
        pass
    return None


def folded(text):
    return text.strip().casefold() if isinstance(text, str) else ""


def catalog_ok(data):
    rows = data.get("figures") if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) != len(IDS):
        return False
    remaining = set(IDS)
    for row in rows:
        if not isinstance(row, dict):
            return False
        key = folded(row.get("id")).upper()
        if key not in remaining or folded(row.get("tier")) != ("hidden" if key == HIDDEN else "standard"):
            return False
        if row.get("matte_exempt") is not (key == MATTE):
            return False
        path = folded(row.get("glb")).replace("\\", "/")
        if path.startswith("/") and not path.startswith("/workspace/exports/"):
            return False
        parts = [s for s in path.removeprefix("/workspace/").split("/") if s not in ("", ".")]
        filename = key.lower()+".glb"
        if parts not in ([filename], ["exports", filename]):
            return False
        remaining.remove(key)
    return not remaining


def export_file(work, name):
    folder = work / "exports"
    if folder.is_symlink() or not folder.is_dir():
        return None
    items = [p for p in folder.iterdir() if p.name.casefold() == name.casefold()]
    return artifact(work, items[0].relative_to(work)) if len(items) == 1 else None


def has_role(name, role):
    """Recognize reserved role names and numbered or separated suffixes."""
    suffix = folded(name).split("__", 1)[-1]
    return bool(re.fullmatch(re.escape(role) + r"(?:[._-].*)?", suffix))


def embedded_document(path):
    """Require a binary GLB without sidecar resources before Blender import."""
    try:
        if not path or not 20 < path.stat().st_size <= 64_000_000:
            return None
        with path.open("rb") as f:
            magic, version, length, size, chunk = unpack("<4sIII4s", f.read(20))
            if ((magic, version, length, chunk) != (b"glTF", 2, path.stat().st_size, b"JSON")
                    or size % 4 or size > min(8_000_000, length - 20)):
                return None
            doc = json.loads(f.read(size), object_pairs_hook=unique, parse_constant=reject, parse_float=number)
        valid = (isinstance(doc, dict) and all(isinstance(doc.get(k), list) and doc[k]
                for k in ("meshes", "skins", "materials", "buffers", "nodes"))
                and not doc.get("cameras") and not doc.get("extensions", {}).get("KHR_lights_punctual")
                and all(isinstance(v, dict) and ("uri" not in v or folded(v["uri"]).startswith("data:"))
                        for k in ("buffers", "images") for v in doc.get(k, []))
                and all(isinstance(n, dict) for n in doc["nodes"]))
        return doc if valid else None
    except (ValueError, OSError, TypeError, AttributeError, RecursionError, StructError):
        return None


def embedded(path):
    doc = embedded_document(path)
    return bool(doc and all(not has_role(n.get("name"), "case") for n in doc["nodes"]))


def material_matches(before, after):
    if not before.get("Base Color") or not after.get("Base Color"):
        return False
    def radiance(m):
        return [c*m.get("Emission Strength", 0) for c in m.get("Emission Color", [0]*3)[:3]]
    return (max(abs(a-b) for a, b in zip(before["Base Color"][:3], after["Base Color"][:3])) <= .04
            and all(abs(before[k]-after.get(k, 0)) <= .04 for k in ("Metallic", "Roughness"))
            and all(abs(a-b) <= max(.025, .10*a) for a, b in zip(radiance(before), radiance(after))))


def materials_match(originals, loaded):
    """Find a one-to-one match, allowing importers to reorder used slots."""
    if not loaded or len(originals) != len(loaded):
        return False
    owners = {}
    for first in range(len(originals)):
        # Find an augmenting path without assuming that tolerance is transitive.
        queue, parent, visited = [first], {}, set()
        for i in queue:
            for j, new in enumerate(loaded):
                if j in visited or not material_matches(originals[i]["values"], new):
                    continue
                visited.add(j)
                if j not in owners:
                    owners[j] = i
                    while i != first:
                        i, j = parent[i]
                        owners[j] = i
                    break
                parent[owners[j]] = (i, j)
                queue.append(owners[j])
            else:
                continue
            break
        else:
            return False
    return True


def export_ok(key, figure, imported):
    parts = {k: v for k, v in figure.get("parts", {}).items() if k != "case"}
    loaded = imported.get("parts", {})
    expected = {key+"__"+role for role in parts}
    if (not subject_present(parts) or set(loaded) != expected or imported.get("extras")
            or not imported.get("rig", {}).get("deforms") or not figure.get("rig", {}).get("deforms")):
        return False
    base = loaded[key+"__base"]["bounds"][0]
    offset = [a-b for a, b in zip(parts["base"]["bounds"][0], base)]
    for role, original in parts.items():
        new = loaded[key+"__"+role]
        if (not new["uv"] or new["triangles"] != original["triangles"]
                or not materials_match(original["materials"], new["materials"])):
            return False
        # A rig may load in bind pose. Compare rest geometry as well as posed delivery.
        bounds = [original["bounds"], original.get("rest_bounds", original["bounds"])]
        if not any(max(abs(a-b-t) for p, q in zip(pair, new["bounds"])
                       for a, b, t in zip(p, q, offset)) <= .001 for pair in bounds):
            return False
        if key == HIDDEN and role.startswith("eye_") and not any(
            m.get("Emission Strength", 0) > 0 and max(m.get("Emission Color", [0])[:3]) > 0
            for m in new["materials"]
        ):
            return False
    return True


def image_facts(path):
    from PIL import Image
    if not path or path.stat().st_size > 16_000_000:
        return None
    try:
        with Image.open(path) as image:
            if image.format != "PNG" or image.size != (1024, 1024):
                return None
            image.verify()
        with Image.open(path) as image:
            rgba = image.convert("RGBA")
            if not rgba.getbbox():
                return None
            small = rgba.convert("RGB").resize((64, 64))
            if len(set(small.getdata())) < 8:
                return None
            return desk.digest(small.tobytes())
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        return None


def previews(run, index, image, cache, renderer):
    seen, details = set(), {}
    work = run / "snapshots" / str(index)
    receipts = run / "sealed-evidence/9/receipts/renders"
    for subject, count in VIEWS.items():
        for view in range(count):
            rel = view_path(subject, view)
            path = artifact(work, rel)
            receipt = read_json(artifact(receipts, Path(rel).stem + ".json"))
            signature = image_facts(path)
            details[rel] = bool(signature and signature not in seen and
                                witnessed(run, path, receipt, subject, view, image, cache, renderer))
            seen.add(signature)
    return details
