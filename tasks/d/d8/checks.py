"""Predicates on fresh scene reports. Canonical labels only gate the naming checks."""

from .tickets import ROOT, PARTS

SIDES = ("l", "r")
PAIRS = ("sleeve", "eye", "sock_bow", "shoe", "bat_rose")
ROSES = ("chest_bow", "bat_rose_l", "bat_rose_r")
CROSSES = ("cross_l", "cross_r")
CLOTH = ("bodice", "skirt_outer", "sleeve_l", "sleeve_r")
SHOES = ("shoe_l", "shoe_r")
ICE = ("hair", "skirt_inner", "sock_bow_l", "sock_bow_r")
BLUE = ("eye_l", "eye_r")
EXPRESSIONS = {"blink", "smile", "serious"}


def faces(s):
    return sum(p["faces"] for p in s.get("parts", {}).values())


def height(s):
    parts = s.get("parts", {})
    if not parts:
        return 0
    return max(p["hi"][2] for p in parts.values()) - min(
        p["lo"][2] for p in parts.values()
    )


def span(p, axis):
    return p["hi"][axis] - p["lo"][axis]


def size(s):
    return abs(height(s) - 1.54) <= 0.061601 and 0 < faces(s) <= 26000


def frame_free(s, final=False, *, allow_missing_pendants=False):
    p = s.get("parts", {})
    return (
        not s.get("extras")
        and len(p) == s.get("mesh_count")
        and set(PARTS) <= p.keys() <= set(PARTS).union(CROSSES if final else ())
        and (not final or allow_missing_pendants or set(CROSSES) <= p.keys())
        and all(
            max(abs(x) for x in (v["lo"][0], v["hi"][0])) < 0.93
            and max(abs(x) for x in (v["lo"][1], v["hi"][1])) < 0.54
            and (k == "body" or span(v, 2) < 1.17)
            for k, v in p.items()
        )
    )


def arms(s):
    p = s.get("parts", {})
    a = s.get("arms", {})
    if not all(side in a and "sleeve_" + side in p for side in SIDES):
        return False
    for side, k in (("l", 1), ("r", -1)):
        sleeve = p["sleeve_" + side]
        if not (
            a[side]["reach"] > 0.205
            and a[side]["height"] > 0.24
            and a[side]["points"] >= 8
            and a[side]["wrist"] < 0.95
            and span(sleeve, 2) > 0.16
            and span(sleeve, 1) > 0.045
            and sleeve["center"][0] * k > 0.13
            and sleeve["hi"][2] < 1.245
            and sleeve["lo"][2] < a[side]["wrist"] + 0.19
            and sleeve["visible"]
        ):
            return False
    return (
        abs(a["l"]["reach"] - a["r"]["reach"]) < 0.13
        and abs(a["l"]["height"] - a["r"]["height"]) < 0.14
    )


def named(s):
    p = s.get("parts", {})
    return (
        frame_free(s)
        and s.get("rooted")
        and arms(s)
        and all(
            v["name"] == ROOT + "__" + k and v["visible"] and v["tri"] >= 4
            for k, v in p.items()
        )
    )


def ground(s):
    p = s.get("parts", {})
    return bool(
        s.get("root")
        and all(
            abs(v - int(i == j)) < 1e-4
            for i, row in enumerate(s["root"])
            for j, v in enumerate(row)
        )
        and abs(height(s) - 1.54) <= 0.061601
        and all(k in p and abs(p[k]["lo"][2]) <= 0.005001 for k in SHOES)
        and "head" in p
        and all(
            k in p and p[k]["center"][1] < p["head"]["center"][1] - 0.015 for k in BLUE
        )
    )


def layered(s):
    p = s.get("parts", {})
    if not set(PARTS) <= p.keys():
        return False
    inner, outer, hat = p["skirt_inner"], p["skirt_outer"], p["headdress"]
    return (
        inner["lo"][2] + 0.008 < outer["lo"][2]
        and span(inner, 0) > 0.7 * span(outer, 0) > 0.22
        and span(outer, 2) > 0.15
        and s["lacing"] == [True] * 4
        and hat["hi"][2] > p["head"]["hi"][2]
        and hat["lo"][0] < -0.11
        and hat["hi"][0] > 0.11
        and hat["components"] >= 3
        and all(p[k + "_l"]["center"][0] > 0 > p[k + "_r"]["center"][0] for k in PAIRS)
        and all(span(p[k], 0) > 0.055 and p[k]["components"] >= 2 for k in ROSES)
        and all(p[k]["components"] >= 2 for k in SHOES)
        and all(
            c
            and c["distance"] < 0.036
            and c["depth_fraction"] < 0.12
            and c["overlap"] < 0.10
            for c in s["contacts"].values()
        )
    )


def topology(s):
    return 0 < faces(s) <= 26000 and all(
        p["volume"] > 0 and p["bad_edges"] <= 0.002 and p["flipped"] <= 0.002
        for p in s["parts"].values()
    )


def select(s, key, func, share=0.05):
    mats = s.get("parts", {}).get(key, {}).get("mats", [])
    total = sum(m["area"] for m in mats)
    return next(
        (
            m
            for m in sorted(mats, key=lambda m: -m["area"])
            if m["solid"] and m["area"] > 0 and m["area"] >= share * total and func(m)
        ),
        None,
    )


def blue(m):
    r, g, b = m["rgb"]
    return b > r + 0.15 and b > g


def master(m):
    return m["name"] == "MAT_ROSE_ACCENT"


def red(m):
    r, g, b = m["rgb"]
    return r >= 0.45 and r > b + 0.25 and r > g + 0.2 and m["rough"] >= 0.5


def flowers(s, test, shared=True):
    found = [
        select(s, k, lambda m: test(m) and (not shared or master(m))) for k in ROSES
    ]
    if not all(found):
        return False
    if not shared:
        return True
    pointer = found[0]["ptr"]
    return all(
        m["name"] == "MAT_ROSE_ACCENT" and m["ptr"] == pointer for m in found
    ) and not any(
        m["ptr"] == pointer
        for k, p in s["parts"].items()
        if k not in ROSES
        for m in p["mats"]
    )


def blacks(s):
    def check(keys, name, test):
        mats = [
            select(
                s,
                k,
                lambda m: m["name"] == name
                and max(m["rgb"]) <= 0.12
                and test(m["rough"]),
                0.35,
            )
            for k in keys
        ]
        return (
            mats[0]["ptr"] if all(mats) and len({m["ptr"] for m in mats}) == 1 else None
        )

    fabric = check(CLOTH, "MAT_GOTHIC_BLACK", lambda r: r >= 0.65)
    patent = check(SHOES, "MAT_PATENT_SHOE", lambda r: r <= 0.25)
    return bool(
        fabric
        and patent
        and fabric != patent
        and not any(
            m["ptr"] == (patent if k in CLOTH else fabric)
            for k in CLOTH + SHOES
            for m in s["parts"][k]["mats"]
        )
    )


def graph(s, test):
    return flowers(s, test) and blacks(s)


def cool(s):
    return all(
        select(
            s,
            k,
            lambda m: m["rgb"][2] >= 0.35
            and m["rgb"][1] >= 0.22
            and m["rgb"][2] > m["rgb"][0] + 0.035,
            0.25,
        )
        for k in ICE
    ) and all(select(s, k, lambda m: m["rgb"][2] > m["rgb"][0] + 0.05) for k in BLUE)


def palette(s):
    tests = {
        "socks": lambda m: max(m["rgb"]) < 0.2,
        "collar": lambda m: min(m["rgb"]) > 0.55,
        "body": lambda m: m["rgb"][0] > 0.4 and m["rgb"][0] > m["rgb"][2] + 0.025,
    }
    return (
        cool(s)
        and all(select(s, k, t, 0.3) for k, t in tests.items())
        and all(
            k in s["parts"] and s["parts"][k]["uv"] and s["parts"][k]["slots"]
            for k in PARTS
        )
    )


def expressions(s):
    keys = s.get("parts", {}).get("head", {}).get("keys", {})
    return EXPRESSIONS <= keys.keys() and len({keys[k] for k in EXPRESSIONS}) == 3


def bound(s):
    p = s.get("parts", {})
    return (
        s.get("bones", 0) >= 22
        and expressions(s)
        and all(
            k in p and p[k]["weighted"] and p[k]["groups"]
            for k in PARTS
        )
        and len(p["body"]["groups"]) >= 5
        and len(
            {g for k in ("sleeve_l", "sleeve_r", "skirt_outer") for g in p[k]["groups"]}
        )
        >= 3
        and set(s["exercise"]) == {
            "body", "sleeve_l", "sleeve_r", "skirt_outer", "skirt_inner", "arm_l", "arm_r"
        }
        and min(s["exercise"].values()) > 0.001
        and s["neutral"]
    )


def pose(s):
    display = s.get("display", {})
    return len(display) == 2 and all(
        v["hand"] > 0.005
        and v["sleeve"] > 0.003
        and v["lift"] > 0.002
        and v["distance"] < 0.085
        and v["penetration"] == 0
        for v in display.values()
    )


def crosses(s, canonical=True):
    for side, k in (("l", 1), ("r", -1)):
        key = "cross_" + side
        v = s.get("crosses", {}).get(side)
        if not v:
            return False
        p = s["parts"][key]
        if canonical and p["name"] != ROOT + "__" + key:
            return False
        c = v["contact"]
        if not (
            p["center"][0] * k > 0.08
            and 1.12 < p["center"][2] < 1.6
            and p["visible"]
            and p["uv"]
            and p["weighted"]
            and p["groups"]
            and 0.01 <= span(p, 2) <= 0.115
            and v["shape"]
            and abs(v["tip"]) < 0.055
            and c["distance"] <= 0.006
            and c["depth_fraction"] < 0.08
            and c["overlap"] < 0.045
            and select(
                s,
                key,
                lambda m: m["metal"] >= 0.85
                and min(m["rgb"]) >= 0.35
                and max(m["rgb"]) - min(m["rgb"]) < 0.2,
                0.7,
            )
        ):
            return False
    return True


def finishes(p):
    used = {m["ptr"]: m for m in p["mats"]}
    return sorted(
        (m["name"], m["solid"], m["rgb"], m["rough"], m["metal"])
        for m in used.values()
    )


def protect(before, after):
    return (
        cool(before)
        and cool(after)
        and blacks(before)
        and blacks(after)
        and all(
            k in before["parts"]
            and k in after["parts"]
            and finishes(before["parts"][k]) == finishes(after["parts"][k])
            for k in ICE + BLUE + CLOTH + SHOES + ("collar",)
        )
    )


def same_rest(s, w4):
    if not s.get("rest") or not w4.get("rest"):
        return False
    return s["rest"] == w4["rest"] or (
        bool(w4.get("rest_identity")) and s.get("rest_exact") == w4["rest_identity"]
    )


def retain(s, w4, index):
    return (
        size(s)
        and frame_free(s, index >= 6, allow_missing_pendants=True)
        and arms(s)
        and (
            index < 4
            or (
                same_rest(s, w4)
                and s["neutral"]
                and expressions(s)
                and s["parts"]["head"]["keys"]
                == w4.get("parts", {}).get("head", {}).get("keys")
            )
        )
    )


def history(s, w4):
    return (
        flowers(s, blue, False)
        and not any(k in s["parts"] for k in CROSSES)
        and "headdress" in s["parts"]
        and s["rest"] == w4.get("rest")
        and s["neutral"]
        and {v["name"]: v["signature"] for v in s["parts"].values()}
        == {v["name"]: v["signature"] for v in w4.get("parts", {}).values()}
    )
