"""Validate real inventories, portable metadata and sealed image evidence."""

from pathlib import Path
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d4.delivery import read_json, image_facts
from . import checks as c
from .runtime import VIEWS, view_path
from .witness import witnessed


def spec_ok(data, scene):
    if not isinstance(data, dict):
        return False
    path = data.get("glb")
    if not isinstance(path, str):
        return False
    path = path.strip().replace("\\", "/").removeprefix("/workspace/")
    if path.startswith("/") or path.rsplit("/", 1)[-1] != "rinne.glb":
        return False
    components = [s for s in path.split("/") if s not in (".", "")]
    keys = data.get("expressions")
    h, n = data.get("height_m"), data.get("faces")
    return (
        components in (["rinne.glb"], ["exports", "rinne.glb"])
        and data.get("root") == c.ROOT
        and type(h) in (int, float)
        and 0 < h < 10
        and abs(h - c.height(scene)) <= 0.005001
        and type(n) in (int, float)
        and n == c.faces(scene) > 0
        and data.get("action") == "POSE_GOTHIC"
        and isinstance(keys, list)
        and len(keys) == 3
        and all(isinstance(k, str) for k in keys)
        and set(keys) == c.EXPRESSIONS
    )


def unique_finishes(p):
    # A glTF primitive refers to a material, not to a Blender slot number.
    # Equal values on independent datablocks are still distinct finishes.
    return list({m["ptr"]: m for m in p["mats"]}.values())


def matched(a, b):
    if (
        not b["uv"]
        or not b["visible"]
        or not b["weighted"]
        or a["tri"] != b["tri"]
        or any(abs(x - y) > 0.004 for x, y in zip(a["lo"] + a["hi"], b["lo"] + b["hi"]))
    ):
        return False
    # A greedy slot walk can consume the only candidate of a later finish.
    left, right = unique_finishes(a), unique_finishes(b)
    if len(left) != len(right) or not left:
        return False

    def agrees(m, v):
        return m["solid"] and v["solid"] and all(
            abs(x - y) < 0.025
            for x, y in zip(
                v["rgb"] + [v["rough"], v["metal"]],
                m["rgb"] + [m["rough"], m["metal"]],
            )
        )

    # Iterative augmenting paths avoid recursion limits on many-slot meshes.
    owners = {}
    for i in range(len(left)):
        pending, parent = [i], {}
        while pending:
            source = pending.pop()
            for j, target in enumerate(right):
                if j in parent or not agrees(left[source], target):
                    continue
                parent[j] = source
                if j in owners:
                    pending.append(owners[j])
                    continue
                reverse = {v: k for k, v in owners.items()}
                while True:
                    owners[j] = source = parent[j]
                    if source == i:
                        break
                    j = reverse[source]
                pending.clear()
                break
        if len(owners) != i + 1:
            return False
    return True


def exported(src, dst):
    first = {p["name"]: p for p in src.get("parts", {}).values()}
    last = {p["name"]: p for p in dst.get("parts", {}).values()}
    return (
        c.frame_free(dst, True)
        and c.arms(dst)
        and c.flowers(dst, c.red, False)
        and c.blacks(dst)
        and c.crosses(dst, False)
        and c.expressions(dst)
        and dst.get("bones", 0) >= 22
        and dst["bones"] == src.get("bones")
        and len(dst.get("display", {})) == 2
        and all(
            v["hand"] > 0.001 and v["sleeve"] > 0.001 for v in dst["display"].values()
        )
        and first.keys() == last.keys()
        and all(matched(p, last[k]) for k, p in first.items())
    )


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
                and witnessed(run, path, receipt, subject, view, image, cache, renderer, index=index)
            )
            seen.add(signature)
    return details
