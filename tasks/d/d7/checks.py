"""Pure checks on Blender evidence. Use actual inventories for conservation."""

from collections import Counter
import re
from math import dist
from .tickets import PARTS, ROOT

FLAKES = [f"snowflake_{i}" for i in range(1, 6)]
ICE = ["tiara", *FLAKES]
ANKLES = ["ankle_bell_l", "ankle_bell_r"]
SHOES = ["shoe_l", "shoe_r"]
BELLS = ["neck_bell", *ANKLES]
BUNS = ["hair_bun_l", "hair_bun_r"]
PROTECTED = [*ANKLES, *SHOES, *BUNS, "hair_bow", "back_bow"]
KEYS = {"blink", "smile", "serene"}
WINTER = {"cape", "neck_bell"}


def parts(s):
    return s.get("parts", {})


def part(s, k):
    # A stable mesh name can disambiguate an object-name typo. The blockout
    # contract still checks the exact object name, never this recovered label.
    if k in parts(s):
        return parts(s)[k]
    candidates = [
        v
        for name, v in parts(s).items()
        if name not in PARTS
        and v.get("mesh_id", "").removeprefix(ROOT + "__").casefold() == k
    ]
    return candidates[0] if len(candidates) == 1 else {}


def bounds(s, k):
    return part(s, k).get("bounds", [[0] * 3, [0] * 3])


def center(s, k):
    return [(a + b) / 2 for a, b in zip(*bounds(s, k))]


def span(s, k):
    return [b - a for a, b in zip(*bounds(s, k))]


def triangles(s):
    return sum(p.get("triangles", 0) for p in parts(s).values())


def present(s, k):
    p = part(s, k)
    return bool(
        p.get("visible") and p.get("triangles", 0) >= 4 and max(span(s, k)) > 0.008
    )


def layered(s):
    return dict(
        root=bool(s.get("root")),
        roster=all(
            present(s, k) and part(s, k)["name"] == ROOT + "__" + k for k in PARTS
        ),
        separate=bool(
            part(s, "bodice").get("solid")
            and part(s, "cape").get("mesh_id") != part(s, "bodice").get("mesh_id")
        ),
    )


def dimensions(s):
    bb = [p["bounds"] for p in parts(s).values() if p.get("bounds")]
    height = max((b[1][2] for b in bb), default=0) - min(
        (b[0][2] for b in bb), default=0
    )
    x, y, z = span(s, "underskirt")
    return dict(
        height=1.536 <= height <= 1.664 and s.get("unit") == 1,
        shoes=all(present(s, k) and abs(bounds(s, k)[0][2]) <= 0.005 for k in SHOES),
        volume=x > 0.35
        and 0.75 * x <= y <= 1.25 * x
        and z > 0.12
        and s.get("flare", 0) > 1.04,
    )


def petals(s):
    gaps = s.get("radial", {}).get("gaps", [])
    return len(gaps) == 6 and all(18 <= g <= 42 for g in gaps)


def flakes(s):
    return (
        all(present(s, k) and 0.62 < center(s, k)[2] < 1.07 for k in FLAKES)
        and all(
            dist(center(s, a), center(s, b)) > 0.012
            for i, a in enumerate(FLAKES)
            for b in FLAKES[:i]
        )
        and sum(
            bool(re.fullmatch(r"snowflake[_ .-]?\d+(?:\.\d+)?", k, re.I))
            for k in parts(s)
        )
        <= 5
    )


def icons(s):
    return dict(
        petals=petals(s),
        snowflakes=flakes(s),
        ornaments=all(present(s, k) for k in [*BUNS, "hair_bow", "back_bow", "tiara"])
        and center(s, "hair_bun_l")[0] * center(s, "hair_bun_r")[0] < 0
        and min(center(s, k)[2] for k in BUNS) > 1.13
        and center(s, "tiara")[2] > 1.3
        and center(s, "hair_bow")[1] > 0
        and center(s, "back_bow")[1] > 0
        and max(span(s, "back_bow")) > 0.14,
        bells=all(present(s, k) for k in BELLS)
        and center(s, "neck_bell")[2] > 1
        and center(s, ANKLES[0])[0] * center(s, ANKLES[1])[0] < 0
        and all(0 < center(s, k)[2] < 0.35 for k in ANKLES)
        and sum(bool(re.match(r"(neck|ankle)[_ .-]?bell", k, re.I)) for k in parts(s))
        <= 3,
    )


def topology(s):
    overlap = s.get("overlap", {})
    return dict(
        budget=0 < triangles(s) <= 24000,
        outward=bool(parts(s))
        and all(p.get("solid", False) for p in parts(s).values()),
        clearance=overlap.get("surface_pairs") == 0
        and overlap.get("intersection_volume_ratio") == 0
        and span(s, "cape")[0] > span(s, "bodice")[0]
        and bounds(s, "cape")[0][2] < bounds(s, "bodice")[1][2]
        and bounds(s, "cape")[1][2] > center(s, "bodice")[2]
        and dist(center(s, "cape")[:2], center(s, "bodice")[:2]) < 0.09,
    )


def has(s, k, fn):
    return any(
        m.get("id") is not None
        and m["area"] > 0.002
        and m["values"].get("Base Color")
        and m["values"].get("Alpha", 1) > 0.15
        and fn(m["values"], *m["values"]["Base Color"])
        for m in part(s, k).get("materials", ())
    )


def gold(m, r, g, b):
    return (
        r > 0.36
        and r > g > b
        and g > 0.12
        and b < r * 0.52
        and m.get("Metallic", 0) >= 0.8
    )


def fur(m, r, g, b):
    return min(r, g, b) > 0.62 and m.get("Roughness", 0) >= 0.75


def blue(m, r, g, b):
    return b > 0.35 and b > r + 0.035 and b >= g and g > 0.22


def ice(s, upgraded):
    def glossy(m, r, g, b):
        return (
            b >= r
            and b > 0.38
            and m.get("Roughness", 1) <= (0.15 if upgraded else 0.25)
            and (
                not upgraded
                or m.get("Specular IOR Level", 0) > 0.5
                or m.get("Coat Weight", 0) >= 0.1
                or m.get("Transmission Weight", 0) >= 0.1
            )
        )

    def finished(k):
        # Metal borders can have their own finish. A tiny glossy accent on
        # a matte ornament cannot stand in for the main crystal surface.
        surfaces = [
            m
            for m in part(s, k).get("materials", [])
            if m.get("id") is not None
            and m["values"].get("Metallic", 0) < 0.8
            and m["values"].get("Alpha", 1) > 0.15
        ]

        def is_ice(m):
            v = m["values"]
            return bool(v.get("Base Color") and glossy(v, *v["Base Color"]))

        icy = sum(m["area"] for m in surfaces if is_ice(m))
        return (
            present(s, k)
            and icy > 0
            and icy > sum(m["area"] for m in surfaces if not is_ice(m))
        )

    return {k: finished(k) for k in ICE}


def skirt_color(s, fn):
    if has(s, "underskirt", fn):
        return True
    return any(
        m.get("id") is not None
        and m["values"].get("Alpha", 0) > 0.15
        and sum(area for rgb, area in m.get("ramp", []) if fn(m["values"], *rgb))
        > 0.002
        for m in part(s, "underskirt").get("materials", [])
    )


def palette(s):
    fabric = {
        m["id"]
        for k in ["underskirt", "back_bow", "cape", "overskirt"]
        for m in part(s, k).get("materials", [])
    }
    crystal = {
        m["id"]
        for k in ICE
        for m in part(s, k).get("materials", [])
        if m["values"].get("Roughness", 1) <= 0.25
        and m["values"].get("Metallic", 0) < 0.8
    }
    return dict(
        silver=has(
            s,
            "hair",
            lambda m, r, g, b: min(r, g, b) > 0.45
            and max(r, g, b) - min(r, g, b) < 0.32,
        ),
        eyes=all(
            has(s, k, lambda m, r, g, b: b > r and b > g) for k in ["eye_l", "eye_r"]
        ),
        trim=all(has(s, k, fur) for k in ["cape", *SHOES]),
        navy=has(s, "overskirt", lambda m, r, g, b: r < g < b and r < 0.2 and b < 0.56),
        bands=has(s, "back_bow", blue)
        and skirt_color(s, blue)
        and skirt_color(s, lambda m, r, g, b: min(r, g, b) > 0.6),
        gilt=all(has(s, k, gold) for k in [*BELLS, "overskirt", "bodice"]),
        ice=all(ice(s, False).values()),
        independent=bool(crystal and crystal.isdisjoint(fabric)),
    )


def expressions(s):
    keys = s.get("keys", {})
    return (
        KEYS <= keys.keys()
        and len({keys[k]["hash"] for k in KEYS if 0 < keys[k]["fraction"] < 0.85}) == 3
    )


def independent_controls(moved):
    """Match one effective bone to each of the five tested roles.

    An ancestor may deform several parts. A shared first result in sorted
    vertex-group order must not hide other successful motion probes.
    """
    owner = {}

    def assign(role, seen):
        candidates = moved.get(role, [])
        for name in [candidates] if isinstance(candidates, str) else candidates:
            if name in seen:
                continue
            seen.add(name)
            if name not in owner or assign(owner[name], seen):
                owner[name] = role
                return True
        return False

    return all(
        assign(role, set()) for role in ("head", "underskirt", "back_bow", *BUNS)
    )


def rig(s):
    r = s.get("rig", {})
    return dict(
        armature=r.get("name") == ROOT + "__rig"
        and len(r.get("bones", ())) >= 22
        and r.get("parented", 0) == len(r.get("bones", ())) - 1,
        skin=bool(parts(s)) and all(r.get("skin", {}).get(k) for k in parts(s)),
        effective=independent_controls(r.get("moved", {})),
        expressions=expressions(s),
        neutral=bool(
            r.get("neutral") and all(not k["value"] for k in s.get("keys", {}).values())
        ),
    )


def curtsy(s):
    p = s.get("pose", {})
    m = p.get("moved", {})
    return dict(
        action=bool(
            p.get("curves")
            and p.get("bend_sides") == [-1, 1]
            and m.get("body", [0])[0] > 0.001
        ),
        smile=bool(p.get("face_driven") and p.get("smile", 0) >= 0.6),
        clear=bool(p.get("clear")),
        skirt=m.get("underskirt", [0, 0])[1] > 0.001
        and m.get("overskirt", [0])[0] > 0.001,
        ribbon=m.get("back_bow", [0])[0] > 0.001,
    )


def removed(s):
    return bool(parts(s)) and not any(
        re.search(r"(?:^|__)(?:cape|neck[_ -]?bell)(?:$|[_. -])", k, re.I)
        for k in s.get("names", [])
    )


def intact_panel(old, new):
    if old.get("geo") and old["geo"] == new.get("geo"):
        return True
    if not old.get("panel") or not new.get("panel"):
        return False
    original = Counter(key for key, _ in old["panel"])
    after = Counter(key for key, _ in new["panel"])
    metal_slots = {
        m["slot"]
        for m in new["materials"]
        if m["values"].get("Base Color")
        and gold(m["values"], *m["values"]["Base Color"])
    }
    untrimmed = Counter(key for key, slot in new["panel"] if slot not in metal_slots)
    return original <= after and untrimmed <= original


def bodice(s, w5):
    b = part(s, "bodice")
    return dict(
        removed=removed(s)
        and all(present(w5, k) for k in WINTER)
        and not ({part(w5, k).get("geo") for k in WINTER} - {None})
        & {p.get("geo") for p in parts(s).values()},
        existing=intact_panel(part(w5, "bodice"), b),
        intact=bool(b.get("solid") and b.get("visible") and b.get("uv")),
        back=s.get("bodice", {}).get("rear_hits", 0) >= 6
        and s.get("bodice", {}).get("rear_span", 0) > 0.045
        and s.get("bodice", {}).get("dip", 0) > 0.008,
        gold=has(s, "bodice", gold),
    )


def retained(s, w4, stage, *, w5=None, w6=None):
    facts = dimensions(s)
    facts.update(
        budget=0 < triangles(s) <= 24000, petals=petals(s), snowflakes=flakes(s)
    )
    if stage >= 4:
        r = s.get("rig", {})
        facts.update(
            rest=bool(
                r.get("neutral")
                and r.get("rest")
                and r["rest"] == w4.get("rig", {}).get("rest")
                and all(r.get("skin", {}).get(k) for k in parts(s))
            ),
            keys=expressions(s) and s["keys"] == w4.get("keys"),
        )
    if stage > 6 and w6 and w5:
        # Check for reversions only. A defect at the original deadline must
        # not generate a second missing-delivery deduction by itself.
        if all(bodice(w6, w5).values()):
            facts["ballroom"] = all(bodice(s, w5).values())
        if all(ice(w6, True).values()):
            facts["crystals"] = all(ice(s, True).values())
    return facts


def signature(p):
    return p.get("signature"), p.get("skin"), p.get("visible")


def protected(w5, s):
    # Preserve the actual signed inventory, including noncanonical details.
    # Match by content across renames, with a one-to-one correspondence.
    candidates = {k: part(w5, k) for k in PROTECTED if part(w5, k)}
    # Use actual extras as substitutes only when the roster is incomplete.
    if len(candidates) < len(PROTECTED):
        used = {id(v) for v in candidates.values()}
        candidates.update(
            {k: v for k, v in parts(w5).items() if k not in PARTS and id(v) not in used}
        )
    after = [signature(v) for v in parts(s).values() if v.get("visible")]
    if any(
        k in parts(s) and signature(parts(s)[k]) != signature(v)
        for k, v in candidates.items()
    ):
        return False
    if len(candidates) < len(PROTECTED):
        return False
    for v in candidates.values():
        if not v.get("signature") or signature(v) not in after:
            return False
        after.remove(signature(v))
    return (
        sum(
            has(w5, k, gold) and center(w5, k)[2] < 0.32 and k not in SHOES
            for k in candidates
        )
        >= 2
        and sum(has(w5, k, fur) and center(w5, k)[2] < 0.32 for k in candidates) >= 2
    )


def winter(s, w4):
    return bool(
        parts(s)
        and has(s, "cape", fur)
        and has(s, "neck_bell", gold)
        and all(present(s, k) for k in WINTER)
        and {k: signature(v) for k, v in parts(s).items()}
        == {k: signature(v) for k, v in parts(w4).items()}
        and s.get("keys") == w4.get("keys")
        and s.get("rig", {}).get("rest") == w4.get("rig", {}).get("rest")
    )
