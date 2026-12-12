"""Deterministic predicates over Blender observations, with no desk dependencies."""

from collections import Counter
import json
from math import dist
import re

from .tickets import ROOT, PARTS

PREFIX = ROOT + "__"
STAND = PREFIX + "stand"
TAIL = [f"tail_{i:02d}" for i in range(1, 5)]
ACTIONS = {"POSE_NEUTRAL", "POSE_HERO", "POSE_TAIL_SWEEP"}


def inventory(scene):
    return {k: v for k, v in scene.get("parts", {}).items() if k != STAND}


def role(scene, name):
    items = scene.get("parts", {})
    if PREFIX + name in items:
        return items[PREFIX + name]

    # A misspelt prefix or Blender numeric suffix affects the naming check only.
    def key(s):
        return re.sub("[^a-z0-9]", "", re.sub(r"[.]\d{3}$", "", s.lower()))

    matches = [v for k, v in items.items() if key(k).endswith(key(name))]
    if len(matches) == 1:
        return matches[0]
    # Resolve a single otherwise unambiguous extra without inventing geometry.
    if set(PARTS) - items.keys() == {PREFIX + name}:
        extras = [
            v
            for k, v in inventory(scene).items()
            if k not in PARTS and not re.search(r"(arm|leg|hand|foot|finger|shin|thigh)_[lr]$", k.lower())
        ]
        if len(extras) == 1:
            return extras[0]
    return {}


def low(obj, axis=2):
    return obj.get("bounds", [[0] * 3] * 2)[0][axis]


def high(obj, axis=2):
    return obj.get("bounds", [[0] * 3] * 2)[1][axis]


def center(obj, axis=2):
    return (high(obj, axis) + low(obj, axis)) / 2


def height(s):
    parts = list(inventory(s).values())
    return max(map(high, parts), default=0) - min(map(low, parts), default=0)


def blockout(s):
    parts = inventory(s)
    head = role(s, "head")
    return bool(
        s.get("root")
        and all(
            parts.get(k, {}).get("attached")
            and parts[k]["closed"]
            and parts[k]["volume"] > 0
            and parts[k]["visible"]
            for k in PARTS
        )
        and all(center(role(s, "eye_" + side), 1) < center(head, 1) for side in "lr")
    )


# Blender observations are stored at six decimal places for bounds and ten
# for volume. Compare at that precision, including the signed endpoints.
def proportions(s):
    h = height(s)
    head = role(s, "head")
    return (
        1.152 - 1e-6 <= h <= 1.248 + 1e-6
        and round(0.22 * h, 6) <= round(high(head) - low(head), 6) <= round(0.34 * h, 6)
        and all(role(s, "shoe_" + side) and abs(low(role(s, "shoe_" + side))) <= 0.005 for side in "lr")
        and all(p and all(abs(x - 1) < 1e-5 for x in p["scale"]) for p in inventory(s).values())
    )


def big_tail(s):
    body, tail = role(s, "body"), role(s, "tail")
    return bool(
        body
        and tail
        and tail["closed"]
        and body["volume"] > 0
        and tail["volume"] > 0
        and tail["volume"] >= round(0.4 * body["volume"], 10)
        and high(tail) >= round(0.72 * height(s), 6)
    )


def anatomy(s):
    a, b = [role(s, "ear_" + side) for side in "lr"]
    head, body, tail, flower = [role(s, k) for k in ("head", "body", "tail", "chest_emblem")]
    return bool(
        all((a, b, head, body, tail, flower))
        and big_tail(s)
        and all(
            high(e) - low(e) >= 0.2 - 1e-6 and high(e) > high(head) and low(e) > center(head) - 0.02
            for e in (a, b)
        )
        and (center(a, 0) - center(head, 0)) * (center(b, 0) - center(head, 0)) < 0
        and abs(center(a, 0) + center(b, 0) - 2 * center(head, 0)) < 0.04
        and abs(high(a) - high(b)) < 0.04
        and center(flower, 1) < center(body, 1)
        and center(flower) > center(body) - 0.05
        and center(tail, 1) > center(body, 1)
        and low(tail, 1) <= high(body, 1) + 0.05
        and low(tail) <= center(body) + 0.05
        and high(tail) > low(body)
        and not any(
            any(s["parts"].get(k) is tail for k in pair.split(" / "))
            and not any(
                re.fullmatch(r"(?:.*__)?tail_(?:socket|base|mount|connector)(?:_.*)?", k.lower())
                for k in pair.split(" / ")
            )
            for pair in s.get("hits", {})
        )
    )


def budget(s):
    return 0 < sum(v.get("faces", 0) for v in inventory(s).values()) <= 18000


def topology(s):
    return budget(s) and all(p.get("closed") and p["outward"] for p in inventory(s).values())


def tint(rgb):
    r, g, b = rgb[:3]
    if min(r, g, b) >= 0.55 and max(r, g, b) - min(r, g, b) < 0.3:
        return "white"
    if b > 0.24 and b > r * 1.4 and g > r * 1.15 and g >= 0.10 and b >= g * 0.85:
        return "cyan"
    if r > 0.38 and r > g * 1.3 and r > b * 1.05 and b > 0.045:
        return "coral"
    if max(r, g, b) < 0.28 and max(r, g, b) - min(r, g, b) < 0.14:
        return "graphite"
    return "other"


def color(m):
    return tint(m["values"]["Base Color"]) if m.get("values") else "missing"


def finishes(p):
    return [m for m in p.get("materials", []) if m.get("values")]


def materials(s):
    return [(k, m) for k, p in inventory(s).items() for m in finishes(p)]


def painted(s, key, shade):
    return any(color(m) == shade for m in finishes(role(s, key)))


def initial(s):
    mats = materials(s)
    return {"graphite", "cyan"} <= {color(m) for _, m in mats} and all(
        m["values"]["Emission Strength"] == 0 and (color(m) != "graphite" or m["values"]["Metallic"] < 0.8)
        for _, m in mats
    )


def layers(s, name):
    """Named submeshes have to be part of the same local assembly.
    Use no material names or case-specific aliases to infer their finish.
    """
    main = role(s, name)
    if not main:
        return []
    base, _, side = name.partition("_")
    patterns = {
        "eye": r"eye|iris|pupil|sclera|glint",
        "shoe": r"shoe|sole|outsole|tread|heel",
        "sleeve": r"sleeve|cuff",
        "ear": r"ear|tip",
        "tunic": r"skirt|tunic|lining|hem",
        "chest": r"emblem|flower|petal|star|chest",
        "tail": r"tail",
    }
    result = [main]
    if base not in patterns:
        return result
    for key, p in inventory(s).items():
        suffix = key.lower().removeprefix(PREFIX)
        if not p or p is main or key in PARTS or not p.get("visible"):
            continue
        if not re.search(r"(?:^|[._-])(?:" + patterns[base] + r")(?:$|[._-])", suffix):
            continue
        if side in ("l", "r") and re.search(
            r"(?:^|[._-])" + ("r" if side == "l" else "l") + r"(?:$|[._-])", suffix
        ):
            continue
        if all(low(p, i) <= high(main, i) + 0.005 and high(p, i) >= low(main, i) - 0.005 for i in range(3)):
            result.append(p)
    return result


def palette(s):
    def colors(key):
        return {color(m) for v in layers(s, key) for m in finishes(v)}

    mats = materials(s)
    return (
        initial(s)
        and len({m["id"] for _, m in mats}) >= 5
        and all(m["values"]["Metallic"] <= 0.15 for _, m in mats if color(m) == "white")
        and all(m["direct"] for _, m in mats)
        and any(painted(s, k, "white") for k in ("head", "body", "tunic"))
        and all("cyan" in colors(k) for k in ("tail", "chest_emblem", "ear_l", "ear_r", "tunic"))
        and all({"cyan", "coral"} <= colors("eye_" + side) for side in "lr")
        and all("coral" in colors("sleeve_" + side) for side in "lr")
        and all(
            any(
                color(m) == "cyan" and m["low"][2] <= low(role(s, k)) + 0.02
                for v in layers(s, k)
                for m in finishes(v)
            )
            for k in ("shoe_l", "shoe_r")
        )
    )


def uv(s):
    return all(
        role(s, k).get("uv_area", 0) > 1e-8 for k in ("body", "head", "ear_l", "ear_r", "tunic", "tail")
    )


def chain(s, imported=False):
    bones = s.get("bones", {})
    return set(TAIL) <= bones.keys() and all(
        bones[b]["parent"] == a and (imported or dist(bones[b]["head"], bones[a]["tail"]) <= 0.001)
        for a, b in zip(TAIL, TAIL[1:])
    )


def motion(s, pose, name):
    p = role(s, name)
    return max(
        (
            s.get("poses", {}).get("POSE_" + pose, {}).get("motion", {}).get(k, 0)
            for k, v in inventory(s).items()
            if v is p
        ),
        default=0,
    )


def facial_expression(s):
    face = [role(s, "head"), *layers(s, "eye_l"), *layers(s, "eye_r")]
    head = face[0]
    for key in s.get("shapes", []):
        part = inventory(s).get(key)
        if not part or not part.get("visible"):
            continue
        if any(part is obj for obj in face):
            return True
        # Local, independently modelled mouth, eyelids or brows.
        if (
            head
            and key not in PARTS
            and all(
                low(part, i) <= high(head, i) + 0.005 and high(part, i) >= low(head, i) - 0.005
                for i in range(3)
            )
        ):
            return True
    return False


def rigged(s):
    bones = s.get("bones", {})
    poses = s.get("poses", {})

    def extent(axis):
        coords = [b[k][axis] for b in bones.values() for k in ("head", "tail")]
        return max(coords, default=0) - min(coords, default=0)

    return (
        extent(0) > 0.24
        and extent(2) > 0.65
        and s.get("rig") == PREFIX + "rig"
        and len(bones) >= 22
        and {"ear_l", "ear_r"} <= bones.keys()
        and chain(s)
        and all(v.get("groups") for v in inventory(s).values())
        and set(TAIL) <= set(role(s, "tail").get("groups", []))
        and all("ear_" + side in role(s, "ear_" + side).get("groups", []) for side in "lr")
        and all(
            any(
                poses.get("drive", {}).get(b, {}).get(k, 0) > 0.00001
                for k, v in inventory(s).items()
                if v is role(s, "tail" if b in TAIL else b)
            )
            for b in (*TAIL, "ear_l", "ear_r")
        )
        and facial_expression(s)
        and "POSE_NEUTRAL" in poses
        and max(poses.get("saved", {}).values(), default=1) < 0.0001
        and max(poses["POSE_NEUTRAL"]["motion"].values(), default=1) < 0.0001
        and motion(s, "TAIL_SWEEP", "tail") > 0.02
    )


def clearance(s):
    states = s.get("poses", {})
    return (
        ACTIONS <= states.keys()
        and not s.get("hits")
        and all(states[k]["complete"] and not states[k]["hits"] for k in ACTIONS)
    )


def posed(s):
    stand = s.get("parts", {}).get(STAND)
    hero = s.get("poses", {}).get("POSE_HERO", {})

    def supported(shoe):
        return (
            shoe
            and abs(round(low(shoe) - high(stand), 6)) <= 0.005
            and round(high(stand) - low(shoe), 6) <= 0.0005
            and all(low(stand, i) <= center(shoe, i) <= high(stand, i) for i in (0, 1))
        )

    return bool(
        stand
        and all(stand.get(k) for k in ("volume", "attached", "visible", "closed"))
        and abs(high(stand)) <= 0.005
        and all(supported(role(s, "shoe_" + side)) for side in "lr")
        and clearance(s)
        and motion(s, "TAIL_SWEEP", "tail") > 0.02
        and motion(s, "HERO", "tail") > 0.005
        and any(
            hero["top"].get(k, 0) >= round(0.72 * height(s), 6)
            for k, v in inventory(s).items()
            if v is role(s, "tail")
        )
        and any(
            hero["top"].get(key, 0) > high(part) + 0.01 and hero["motion"].get(key, 0) > 0.015
            for key, part in inventory(s).items()
            if any(
                part is role(s, limb + "_" + side)
                for side in "lr"
                for limb in ("arm", "sleeve", "hand", "forearm", "wrist")
            )
        )
    )


def energy(s):
    names = ("chest_emblem", "ear_l", "ear_r", "tail")
    targets = [role(s, k) for k in names]
    allowed = [p for k in names for p in layers(s, k)]
    for i, p in enumerate(targets):
        cyan = [m for m in finishes(p) if color(m) == "cyan"]
        if i in (1, 2) and not any(m["high"][2] >= center(p) for m in cyan):
            return False
        if i == 3 and not any(m["low"][2] <= center(p) for m in cyan):
            return False
        if not cyan or any(
            not m["direct"]
            or m["values"]["Emission Strength"] < 0.6
            or tint(m["values"]["Emission Color"]) != "cyan"
            for m in cyan
        ):
            return False
    return all(
        m["values"]["Emission Strength"] == 0
        or (
            any(p is target for target in allowed)
            and color(m) == "cyan"
            and m["values"]["Emission Strength"] >= 0.6
            and tint(m["values"]["Emission Color"]) == "cyan"
        )
        for p in s["parts"].values()
        for m in finishes(p)
    )


def joint_ids(s):
    # Dark inks and accent rims are not joint hardware. Identify a joint
    # by mechanical mesh use, including shared data blocks, not by its label.
    mechanism = re.compile(
        r"(?:^|__|[_.-])(?:body|arm|leg|knee|elbow|joint|hinge|shoulder|wrist|hip|socket|pivot|neck|mechanism|mech|shin|thigh|forearm|ankle_joint)(?:[_.-]|$)",
        re.I,
    )
    body = role(s, "body")
    return {
        m["id"]
        for k, m in materials(s)
        if color(m) == "graphite" and (mechanism.search(k) or s["parts"][k] is body)
    }


def metal(s):
    ids = joint_ids(s)
    joints = [m for _, m in materials(s) if m["id"] in ids]
    return bool(
        joints
        and all(
            m["direct"] and m["values"]["Metallic"] >= 0.8 and 0.2 <= m["values"]["Roughness"] <= 0.50
            for m in joints
        )
    )


def protected(a, b):
    """Compare actual protected finishes, independent of slot order or spelling corrections."""

    def signature(s):
        pupils = [layers(s, "eye_" + side) for side in "lr"]
        stand = s.get("parts", {}).get(STAND, {})
        if not stand.get("geometry") or any(
            not {"coral", "cyan"} <= {color(m) for p in group for m in finishes(p)} for group in pupils
        ):
            return None
        result = Counter()
        for k, part in s.get("parts", {}).items():
            eye = any(part is p for group in pupils for p in group)
            for m in part.get("materials", []):
                if k != STAND and not eye and color(m) not in ("white", "coral"):
                    continue
                # Geometry ties a finish to its original surface, even after renaming.
                info = [
                    part.get("geometry"),
                    m.get("faces"),
                    m.get("surface"),
                    m.get("values"),
                    m.get("direct"),
                ]
                result[json.dumps(info, sort_keys=True)] += 1
        return stand["geometry"], result

    before = signature(a)
    return (
        before is not None
        and {"white", "coral"} <= {color(m) for _, m in materials(a)}
        and before == signature(b)
        and all(
            m["values"]["Metallic"] <= 0.15 and m["values"]["Emission Strength"] == 0
            for _, m in materials(b)
            if color(m) == "white"
        )
    )


def retained(s, w4):
    return bool(
        proportions(s)
        and big_tail(s)
        and budget(s)
        and (
            w4 is None
            or w4.get("bones")
            and s.get("bones") == w4["bones"]
            and max(s.get("poses", {}).get("saved", {}).values(), default=1) < 0.0001
        )
    )
