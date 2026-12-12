"""Pure predicates over private Blender measurements and locked sheet samples."""

import math
from .tickets import ROOT, BASE
from .sheet import colors

PREFIX = ROOT + "__"


def closed(p):
    return (
        p.get("rendered")
        and p.get("editable")
        and not p["nonmanifold"]
        and not p["inconsistent"]
        and p["volume"] > 1e-10
        and p["faces"] >= 4
    )


def span(parts):
    boxes = [p["bounds"] for p in parts.values() if p["rendered"]]
    if not boxes:
        return 0, 0

    def axis(i):
        return max(b[1][i] for b in boxes) - min(b[0][i] for b in boxes)

    return axis(2), axis(0)


def center(p, i):
    return sum(row[i] for row in p["bounds"]) / 2


def anatomy(data):
    parts = data.get("parts", {})
    if not all(closed(parts.get(PREFIX + k, {})) for k in BASE):
        return False
    h, w = span(parts)
    role = lambda k: parts[PREFIX + k]
    head = role("head")["bounds"]
    return (
        1.52 * 0.96 <= h <= 1.52 * 1.04
        and 0.18 * h < w < 1.3 * h
        and 0.12 * h <= head[1][2] - head[0][2] <= 0.33 * h
        and sum(p["faces"] for p in parts.values()) <= 22000
        and all(abs(role("boot_" + s)["bounds"][0][2]) <= 0.005 for s in ("l", "r"))
        and center(role("basket"), 0) > center(role("body"), 0)
        and center(role("braid_l"), 0) > center(role("braid_r"), 0)
    )


def srgb(m):
    return [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in m.get("rgb", [])]


def tone(m, key):
    rgb = srgb(m)
    return len(rgb) == 3 and bool(colors([v * 255 for v in rgb])[key])


def accessories(parts, features):
    if not isinstance(features, list):
        return {}
    found = {}
    for key in ("hood_ears", "brooch"):
        for name in [PREFIX + key] + [
            n
            for n in features
            if isinstance(n, str) and n.startswith(PREFIX) and n[len(PREFIX) :] not in BASE
        ]:
            p = parts.get(name, {})
            if not closed(p) or name in found.values():
                continue
            lo, hi = p["bounds"]
            if key == "hood_ears":
                if (
                    lo[0] < -0.02
                    and hi[0] > 0.02
                    and center(p, 2) > 1.28
                    and p["components"] >= 2
                    and any(len(srgb(m)) == 3 for m in p["mats"])
                ):
                    found[key] = name
                    break
            elif (
                abs(center(p, 0)) < 0.16
                and 0.88 < center(p, 2) < 1.24
                and center(p, 1) < 0.025
                and any(tone(m, "gold") and m["metal"] >= 0.80 for m in p["mats"])
            ):
                found[key] = name
                break
    return found


def revision(data, features):
    parts = data.get("parts", {})
    cloak = parts.get(PREFIX + "cloak", {})
    mats = cloak.get("mats", [])
    basket = parts.get(PREFIX + "basket", {}).get("mats", [])
    return (
        len(accessories(parts, features)) == 2
        and mats
        and tone(max(mats, key=lambda m: m["area"]), "wine")
        and any(tone(m, "gold") and m["low"][2] < cloak["bounds"][0][2] + 0.14 for m in mats)
        and any(tone(m, "sky") for m in basket)
    )


def distinct_assignment(options):
    """Find a one-to-one match even when an early item has several valid candidates."""
    owner = {}

    def place(i, seen):
        for key in options[i]:
            if key in seen:
                continue
            seen.add(key)
            if key not in owner or place(owner[key], seen):
                owner[key] = i
                return True
        return False

    return all(place(i, set()) for i in sorted(range(len(options)), key=lambda i: len(options[i])))


def sync(data, sheet):
    parts = data.get("parts", {})
    h, w = span(parts)
    if not w or not sheet or not sheet.get("aspect") or abs(h / w / sheet["aspect"] - 1) > 0.15 + 1e-12:
        return False
    roles = ("body", "hair", "dress", "apron", "cloak", "basket", "cloth")
    options = []
    for key in roles:
        rgb = sheet.get("palette", {}).get(key)
        p = parts.get(PREFIX + ("basket" if key == "cloth" else key), {})
        if not rgb or not p.get("uv") or not p.get("mats"):
            return False
        candidates = sorted(p["mats"], key=lambda m: -m["area"])
        if key not in ("basket", "cloth"):
            candidates = candidates[:1]
        options.append(
            {
                m["name"]
                for m in candidates
                if len(srgb(m)) == 3 and math.dist(srgb(m), [v / 255 for v in rgb]) <= 0.16 + 1e-12
            }
        )
    return distinct_assignment(options)


def rigged(data):
    parts = data.get("parts", {})
    roles = ["braid_l", "braid_r", "cloak", "basket"]
    return (
        len(data.get("bones", [])) >= 22
        and len(data["weighted"]) >= 5
        and all(parts.get(PREFIX + k, {}).get("bound") for k in roles)
        and len({bone for k in roles for bone in parts[PREFIX + k]["weights"]}) >= 4
        and {"blink", "smile", "curious"} <= set(data["keys"])
        and "POSE_FOREST" in data["actions"]
        and data["active"] == "POSE_FOREST"
        and data["motion"].get(PREFIX + "body", 0) > 0.001
        and all(data["contacts"].get(k, 1.0) < 0.09 for k in ("basket", "cloak"))
        and data["motion"].get(PREFIX + "basket", 0) > 0.001
        and not data["collisions"]
        and data["neutral"]
    )


def exported(original, loaded):
    before, after = original.get("parts", {}), loaded.get("parts", {})
    if not before or len(before) != len(after):
        return False

    # Match physical inventory even if the source artist used a nonstandard name.
    def compatible(p, q):
        return (
            q["uv"]
            and q["triangles"] == p["triangles"]
            and all(math.dist(a, b) < 0.005 for a, b in zip(p["bounds"], q["bounds"]))
            and p["mats"]
            and all(
                any(
                    len(srgb(m)) == len(srgb(n)) == 3
                    and math.dist(srgb(m), srgb(n)) < 0.02
                    and abs(m["metal"] - n["metal"]) < 0.02
                    for n in q["mats"]
                )
                for m in p["mats"]
            )
        )

    if not distinct_assignment([[k for k, q in after.items() if compatible(p, q)] for p in before.values()]):
        return False
    return (
        any(tone(m, "gold") and m["metal"] >= 0.80 for p in after.values() for m in p["mats"])
        and len(loaded["bones"]) >= 22
        and loaded["weighted"]
        and {"blink", "smile", "curious"} <= set(loaded["keys"])
        and any("POSE_FOREST" in a for a in loaded["actions"])
    )
