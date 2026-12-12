"""D12 predicates over deterministic, pointer-normalized Blender measurements."""
from math import atan2, degrees, dist

from .delivery import HIDDEN, IDS, MATTE, ROLES, SHARED, has_role, subject_present

CREAM = (.86, .78, .68)
CELADON = (.58, .78, .74)
SKIN = ("body", "head")
EYES = ("eye_l", "eye_r")


def figure(scene, key):
    return scene.get("figures", {}).get(key, {})


def part(fig, role):
    return fig.get("parts", {}).get(role, {})


def size(item, axis):
    lo, hi = item["bounds"]
    return hi[axis] - lo[axis]


def center(item, axis):
    lo, hi = item["bounds"]
    return (hi[axis] + lo[axis]) / 2


def sole(fig, role):
    mats = part(fig, role).get("materials", [])
    return mats[0] if len(mats) == 1 else {}


def finishes(fig, roles=SKIN):
    return [sole(fig, r).get("values", {}) for r in roles]


def assigned(fig):
    a, b = [sole(fig, r).get("id") for r in SKIN]
    return a if a == b else None


def shared(scene, chase=True):
    master = scene.get("master")
    isolated = [assigned(figure(scene, k)) for k in ((MATTE, HIDDEN) if chase else (MATTE,))]
    return (master is not None and all(assigned(figure(scene, k)) == master for k in SHARED)
            and all(sole(figure(scene, k), r).get("name") == "MAT_STD_VINYL" for k in SHARED for r in SKIN)
            and None not in isolated and len(set([master]+isolated)) == 1+len(isolated))


def color(m, target, limit):
    return bool(m and max(abs(a-b) for a, b in zip(m["Base Color"], target)) <= limit + 1e-9)


def cream(fig):
    return all(color(m, CREAM, .04) and abs(m["Roughness"]-.45) <= .000001 for m in finishes(fig))


def glaze(scene):
    return all(color(m, CELADON, .14) and m["Roughness"] <= .22
               for k in SHARED for m in finishes(figure(scene, k)))


def matte(fig):
    return all(m and m["Roughness"] >= .62 and not color(m, CELADON, .14) for m in finishes(fig))


def hidden(fig):
    return (all(m and m["Metallic"] >= .85 and m["Base Color"][2] >= m["Base Color"][0] for m in finishes(fig))
            and all(part(fig, role).get("points", 0) >= 4 for role in EYES)
            and all(m and m["Emission Strength"] >= .40 and max(m["Emission Color"]) > 0
                    for m in finishes(fig, EYES)))


def case(fig):
    item = part(fig, "case")
    if not item.get("visible") or not item["materials"] or not part(fig, "head"):
        return False
    mats = [m["values"] for m in item["materials"]]
    if not all(m and (m["Transmission Weight"] >= .5 or 0 < m["Alpha"] <= .5) for m in mats):
        return False
    return (all(item["bounds"][0][a] <= part(fig, "head")["bounds"][0][a]
                and item["bounds"][1][a] >= part(fig, "head")["bounds"][1][a] for a in range(3))
            and not fig["overlaps"].get("case"))


def seat(scene, key, *, final=False):
    fig = figure(scene, key)
    base = part(fig, "base")
    if not fig.get("empty") or not base or not fig.get("round") or scene.get("unit") != 1:
        return False
    i = IDS.index(key)
    xy = ((i%3-1)*.30, (i//3)*.30, 0.)
    matrix = fig["root"]
    heading = fig.get("rig", {}).get("yaw", 0) if final and key == MATTE else 0
    return (all(abs(matrix[a][b] - float(a == b)) <= 1e-5 for a in range(3) for b in range(3))
            and all(abs(matrix[a][3]-xy[a]) <= .001 for a in range(3))
            and all(.12-1e-9 <= size(base, a) <= .14+1e-9 and abs(center(base, a)-xy[a]) <= .001
                    for a in range(2))
            and abs(size(base, 2)-.015) <= .000001 and abs(fig.get("face", 999)-heading) <= 3)


def contact(fig):
    base = part(fig, "base")
    return (base and abs(base["bounds"][0][2]) <= .005 and len(fig.get("contacts", [])) == 4
            and all(v is not None and abs(v) <= .005 for v in fig["contacts"])
            and part(fig, "prop") and all(v <= .005 for group in fig["overlaps"].values() for v in group.values()))


def prop(fig, key):
    parts = fig.get("parts", {})
    if not ROLES <= parts.keys() or not all(parts[r]["visible"] for r in ROLES):
        return False
    height = max(v["bounds"][1][2] for r, v in parts.items() if r != "case") - parts["base"]["bounds"][0][2]
    head, body, accessory = (parts[k] for k in ("head", "body", "prop"))
    hz = center(head, 2)
    if (not .18-1e-9 <= height <= .22+1e-9 or size(head, 0) <= size(body, 0)
            or center(body, 2) >= hz or not all(center(parts["ear_"+s], 2) > hz and
                center(parts["eye_"+s], 1) < center(head, 1) for s in ("l", "r"))
            or size(accessory, 0) < .01):
        return False
    z, y = center(accessory, 2), center(accessory, 1)
    if key == IDS[0]:
        return z > hz and accessory["bounds"][1][2] >= head["bounds"][1][2]-.01
    if key == IDS[1]:
        return center(body, 2) < z < hz and y < center(head, 1)
    if key == MATTE:
        return abs(z-center(parts["eye_l"], 2)) <= .018 and y < center(head, 1) and size(accessory, 0) >= .03
    if key == IDS[3]:
        return center(body, 2)-.015 < z < hz and size(accessory, 0) >= .03
    if key == IDS[4]:
        return z > center(body, 2) and size(accessory, 0) >= size(head, 0)*.85
    # A joined crown and halo or separate named meshes are both acceptable.
    return (accessory["bounds"][1][2] >= head["bounds"][1][2] and case(fig)
            and any(v["bounds"][1][1] > head["bounds"][1][1] and size(v, 0) >= .03
                    for r, v in parts.items() if r.startswith(("prop", "halo", "star"))))


def topology(fig):
    parts = fig.get("parts", {})
    return (ROLES <= parts.keys() and sum(v["triangles"] for v in parts.values()) <= 3500
            and all(v["solid"] and v["uv"] and not v["nonmanifold"] and not v["inconsistent"]
                    for v in parts.values()))


def ring(fig):
    item = part(fig, "ring")
    base = part(fig, "base")
    values = sole(fig, "ring").get("values")
    trim = fig.get("trim", {})
    if not (item.get("visible") and item["solid"] and base and trim.get("round") and values):
        return False
    r, g, b = values["Base Color"]
    return (values["Metallic"] >= .8 and r >= g > b and r > b
            and abs(trim["inner"]-size(base, 0)/2) <= .005
            and base["bounds"][0][2] <= center(item, 2) <= base["bounds"][1][2]
            and not fig["overlaps"].get("ring"))


def signature(fig, exclude=()):
    return {k: v["signature"] for k, v in fig.get("parts", {}).items() if k not in exclude}


def neutral(fig):
    rig = fig.get("rig", {})
    return rig.get("deforms") and abs(rig["yaw"]) <= .001 and abs(fig.get("face", 999)) <= 3


def rollback(before, after):
    chase = figure(after, HIDDEN)
    old = figure(before, HIDDEN)
    if not all(ring(figure(before, k)) for k in IDS) or not ring(chase) or not case(chase):
        return False
    if any(name.split("__", 1)[0].upper() in IDS[:5] and has_role(name, "ring")
           for name in after["names"]):
        return False
    for k in IDS[:5]:
        current = figure(after, k)
        if not part(current, "base"):
            return False
        previous = part(figure(before, k), "ring")
        # A rename and a new finish still leave the same trim around the base.
        if any(v["signature"] == previous["signature"]
               or (v["local"] == previous["local"] and v["bounds"] == previous["bounds"])
               for v in current["parts"].values()):
            return False
    return (old.get("root") == chase.get("root") and signature(old) == signature(chase)
            and old.get("rig") == chase.get("rig"))


def measured_turn(old, new):
    a, b = old.get("head_sample", []), new.get("head_sample", [])
    if not a or len(a) != len(b) or part(old, "head")["local"] != part(new, "head")["local"]:
        return None
    def centered(points):
        x, y = [sum(p[i] for p in points)/len(points) for i in (0, 1)]
        return [(p[0]-x, p[1]-y) for p in points]
    pairs = list(zip(centered(a), centered(b)))
    return degrees(atan2(sum(x*v-y*u for (x, y), (u, v) in pairs),
                         sum(x*u+y*v for (x, y), (u, v) in pairs)))


def yaw(before, after):
    if not all(neutral(figure(before, k)) for k in IDS):
        return False
    old, new = figure(before, MATTE), figure(after, MATTE)
    rig = new.get("rig", {})
    if not rig.get("deforms") or not 15 <= rig["yaw"] <= 21 or rig["rest"] != old["rig"]["rest"]:
        return False
    turn = measured_turn(old, new)
    return (turn is not None and 15 <= round(turn, 3) <= 21 and abs(turn-rig["yaw"]) <= .1
            and dist(rig["vertical"], (0, 0, 1)) < .001 and 15 <= new.get("face", 999) <= 21
            and old["root"] == new["root"] and all(part(old, k).get("signature") and
                part(old, k)["signature"] == part(new, k).get("signature") for k in ("body", "base"))
            and all(neutral(figure(after, k)) and figure(before, k)["rig"]["pose"] == figure(after, k)["rig"]["pose"]
                    for k in IDS if k != MATTE))


def unchanged(old, new):
    return (neutral(old) and neutral(new) and old["root"] == new["root"] and old["rig"] == new["rig"]
            and subject_present(old["parts"]) and signature(old, ("ring",)) == signature(new, ("ring",)))
