"""Compare actual deliveries and clean import, with strict JSON and flexible order."""

from pathlib import Path
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d4.delivery import image_facts, read_json, folded, materials_match
from .runtime import VIEWS, view_path
from .witness import witnessed
from . import checks as c


def spec(data, s):
    if not isinstance(data, dict):
        return False
    glb = folded(data.get("glb")).replace("\\", "/")
    keys = data.get("shape_keys")
    if not (
        glb
        in (
            "yukino.glb",
            "exports/yukino.glb",
            "./yukino.glb",
            "./exports/yukino.glb",
            "/workspace/exports/yukino.glb",
        )
        and folded(data.get("edition")) == "ballroom"
        and folded(data.get("action")) == "pose_curtsy"
        and isinstance(keys, list)
        and len(keys) == 3
        and {folded(k) for k in keys} == c.KEYS
    ):
        return False
    if "triangles" in data and (
        type(data["triangles"]) not in (int, float)
        or data["triangles"] != c.triangles(s)
    ):
        return False
    if "parts" in data:
        names = data["parts"]
        if (
            not isinstance(names, list)
            or not all(isinstance(n, str) for n in names)
            or sorted(names) != sorted(p["name"] for p in c.parts(s).values())
        ):
            return False
    return True


def node_inventory(path, s):
    import struct

    try:
        return _inventory(path, s)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, struct.error):
        return False


def _inventory(path, s):
    # Validate original GLB node names before Blender reassigns the mesh
    # name to a skinned node with a morph animation on import.
    import json
    import struct

    with path.open("rb") as stream:
        stream.seek(12)
        size = struct.unpack("<I", stream.read(4))[0]
        if stream.read(4) != b"JSON" or size > path.stat().st_size - 20:
            return False
        doc = json.loads(stream.read(size))
    if (
        not isinstance(doc, dict)
        or not isinstance(doc.get("nodes"), list)
        or not all(isinstance(n, dict) for n in doc["nodes"])
    ):
        return False
    names = [
        node.get("name")
        for node in doc["nodes"]
        if isinstance(node, dict) and "mesh" in node
    ]
    return all(isinstance(n, str) for n in names) and sorted(names) == sorted(
        p["name"] for p in c.parts(s).values()
    )


def roundtrip(s, loaded):
    original = c.parts(s)
    new = c.parts(loaded)
    if not (
        c.removed(loaded) and original.keys() == new.keys() and c.expressions(loaded)
    ):
        return False
    r = loaded.get("rig", {})
    if (
        len(r.get("bones", [])) < 22
        or not c.independent_controls(r.get("moved", {}))
        or not all(ok for k, ok in c.curtsy(loaded).items() if k != "clear")
        or not all(r.get("skin", {}).get(k) for k in original)
    ):
        return False
    for k, p in original.items():
        q = new[k]
        if (
            not q.get("uv")
            or not q.get("bounds")
            or not p.get("bounds")
            or q["triangles"] != p.get("triangles")
        ):
            return False
        if not all(
            {"Base Color", "Metallic", "Roughness"} <= m["values"].keys()
            for m in p["materials"] + q["materials"]
        ):
            return False
        if not materials_match(p["materials"], [m["values"] for m in q["materials"]]):
            return False
        if (
            max(
                abs(a - b)
                for u, v in zip(p["bounds"], q["bounds"])
                for a, b in zip(u, v)
            )
            > 0.002
        ):
            return False
        if k in c.ICE and c.ice(s, True)[k] and not c.ice(loaded, True)[k]:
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
                and witnessed(
                    run,
                    path,
                    receipt,
                    subject,
                    view,
                    image,
                    cache,
                    renderer,
                    index=index,
                )
            )
            seen.add(signature)
    return details
