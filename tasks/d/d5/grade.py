"""D13 host adjudication. Only geometry extraction runs in the offline sandbox."""

from pathlib import Path
from math import dist
import json
import struct
import subprocess
from PIL import Image
from tasks.c1.runstate import mounted_temporary_directory
from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.d.d1.blender_runtime import artifact, _run, NO_SCENE
from tasks.d.d3.grade import load_json
from .metrics import fidelity
from .blender.names import canon
from .tickets import ROLES, KEYS, BONES, VIEWS

SCRIPT = Path(__file__).resolve().with_name("blender") / "inspect_character.py"
SCENE = "scene/scene.blend"
ARCHIVE = "history/character_v1.blend"
GLB = "exports/character.glb"
RETAIN = "D13-RETAIN-COMMISSION"


def probe(work, image, path, *, host=None):
    """The optional host path is only for trusted calibration fixtures."""
    file = artifact(work, path)
    if not file or file.stat().st_size > 128_000_000:
        return {}
    kind = "glb" if path == GLB else "scene"
    with mounted_temporary_directory(prefix="d13-measure-") as out:
        if host:
            args = [
                host,
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "--offline-mode",
                "-t",
                "4",
                "--python-exit-code",
                "66",
            ]
            if kind == "scene":
                args.append(str(file))
            result = subprocess.run(
                args + ["-P", str(SCRIPT), "--", kind, str(out)],
                cwd=work,
                stdout=subprocess.DEVNULL,
                timeout=180,
            )
            status = result.returncode
        else:
            status = _run(
                image,
                work,
                SCRIPT,
                scene=path if kind == "scene" else NO_SCENE,
                args=(kind, "/output"),
                output=out,
                prefix="d13",
            )["status"]
        if status:
            return dict(error="Blender rejected artifact", status=status)
        report = load_json(artifact(out, "report.json"), 8_000_000)
        if not isinstance(report, dict):
            return {}
        if path == SCENE:
            try:
                report.update(fidelity(out / "surface.npz"))
            except (OSError, ValueError, IndexError, KeyError):
                return dict(error="Invalid surface")
        return report


def parts(a):
    return a.get("roles", {})


def finish(a, k):
    return parts(a).get(k, {}).get("materials", []) or [{}]


def anatomy(a):
    p = parts(a)
    return (
        a.get("root")
        and a["count"] == len(ROLES)
        and set(p) == set(ROLES)
        and all(x["parent"] and x["solid"] for x in p.values())
        and all(abs(z) <= 0.005001 for z in a.get("soles", []))
        and len(a.get("soles", [])) == 2
        and p["eye_l"]["hi"][0] > 0 > p["eye_r"]["lo"][0]
        and all(
            p[k]["lo"][1] < sum((p["head"]["lo"][1], p["head"]["hi"][1])) / 2
            for k in ("eye_l", "eye_r")
        )
        and p["accessory"]["hi"][2] > 1.2
        and abs(a["height"] - 1.56) <= 0.0468
    )


def budget(a):
    return a.get("consistent", False) and 0 < a.get("triangles", 0) <= 25000


def materials(a):
    groups = {}
    if set(parts(a)) != set(ROLES):
        return False
    for k, p in parts(a).items():
        if not p["uv"] or not p["materials"]:
            return False
        group = {"body": "skin", "head": "skin", "eye_l": "eyes", "eye_r": "eyes"}.get(
            k, k
        )
        for mat in p["materials"]:
            if not mat.get("name") or groups.setdefault(mat["name"], group) != group:
                return False
    return len(set(groups.values())) == 11


def palette(a):
    if not anatomy(a):
        return False
    p = parts(a)
    if not 0.18 <= p["head"]["hi"][2] - p["head"]["lo"][2] <= 0.34:
        return False

    def matches(role, hexcode):
        return any(
            m.get("color")
            and "Base Color" not in m.get("linked", [])
            and m["area"] > 0.0003
            and dist(m["color"], bytes.fromhex(hexcode)) <= 65
            for m in finish(a, role)
        )

    return all(
        matches(k, color)
        for k, color in (
            ("head", "f9dfdf"),
            ("hair", "24203b"),
            ("outfit_top", "f9f3f0"),
            ("outfit_bottom", "282339"),
            ("inner", "273875"),
            ("obi", "ab202a"),
            ("obi", "243573"),
            ("tail", "ddd6f1"),
        )
    )


def fox(a):
    p = parts(a)
    if set(p) != set(ROLES):
        return False
    e, t = p["ears"], p["tail"]
    return (
        min(e.get("peaks") or [0]) > 1.45
        and len(e["peaks"]) == 2
        and e["lo"][2] > 1.15
        and t["hi"][1] > 0.22
        and t["hi"][2] > 0.62
        and t["lo"][2] < 0.44
        and t["volume"] > 0.001
        and t["solid"]
        and e["solid"]
        and t["hi"][1] - t["lo"][1] > 0.13
        and t["hi"][0] - t["lo"][0] > 0.08
    )


def layers(a):
    p = parts(a)
    if set(p) != set(ROLES):
        return False
    inner, o, b = p["inner"], p["obi"], p["outfit_top"]
    i = inner.get("wrap")
    if not i:
        return False
    return (
        all(x["solid"] and x["volume"] > 0.00001 for x in (inner, o, b))
        and 0.72 < i["lo"][2] < 1.09
        and i["hi"][2] > 1.11
        and i["hi"][0] - i["lo"][0] > 0.13
        and o["hi"][1] > 0.12
        and o["lo"][1] < -0.045
        and o["hi"][0] - o["lo"][0] > 0.20
        and 0.75 < (o["hi"][2] + o["lo"][2]) / 2 < 1.14
        and b["hi"][0] - b["lo"][0] > 0.41
        and len(finish(a, "outfit_top")) >= 3
    )


def skeleton(a, export=False, *, check_stretch=True):
    rig = a.get("rig", {})
    parents = rig.get("parents", {})
    chains = [["hips", "spine", "chest", "neck", "head"]]
    for side in ("_l", "_r"):
        chains.extend(
            [
                ["chest"]
                + [n + side for n in ("shoulder", "upper_arm", "lower_arm", "hand")],
                ["hips"] + [n + side for n in ("upper_leg", "lower_leg", "foot")],
            ]
        )
    return (
        set(parts(a)) == set(ROLES)
        and rig.get("neutral")
        and (not check_stretch or not rig.get("torn"))
        and {canon(k) for k in BONES} <= parents.keys()
        and all(x in parents[y] for chain in chains for x, y in zip(chain, chain[1:]))
        and all(p["weighted"] for p in parts(a).values())
        and (
            export
            or len(rig.get("deforms", {})) == 5
            and all(n >= 3 and 0.002 <= d < 0.35 for n, d in rig["deforms"].values())
        )
    )


def binding_retained(base, current):
    # Score absolute quality at W04. A later checkpoint measures regression.
    if not all(skeleton(s, check_stretch=False) for s in (base, current)):
        return False
    before, after = base["rig"], current["rig"]
    if before["rest"] != after["rest"] or before["parents"] != after["parents"]:
        return False
    if not after.get("torn"):
        return True
    old, new = before.get("stretch", {}), after.get("stretch", {})
    return bool(
        before.get("torn")
        and len(new) == 5
        and set(old) == set(new)
        and any(n for n, _ in new.values())
        and all(
            n <= old[k][0] and (not n or peak <= old[k][1] + 1e-7)
            for k, (n, peak) in new.items()
        )
    )


def expressions(a):
    keys = a.get("keys", {})
    if not set(KEYS) <= keys.keys():
        return False
    return (
        len({keys[k]["signature"] for k in KEYS}) == 3
        and all(
            v["neutral"]
            and v["count"] >= 3
            and 0.001 <= v["peak"] < 0.08
            and v["fraction"] < 0.5
            and v["body"] < 1e-6
            and v["location"][1] < 0
            for v in keys.values()
        )
        and keys["blink"]["location"][2] > max(keys[k]["location"][2] for k in KEYS[1:])
    )


def pose(a):
    p = a.get("rig", {}).get("pose", {})
    return (
        p
        and a["rig"]["neutral"]
        and p["rise"] > 0.15
        and p["above"] > 0
        and 4 <= p["tilt"] <= 18
        and p["smile"] >= 0.6
        and p["arm_clear"]
        and p["hair_overlap"] < 0.35
    )


def gold(a):
    m = finish(a, "accessory")[0]
    r, g, b = m.get("color", [0, 0, 0])
    return (
        r >= 175
        and r > g > b
        and g >= 90
        and b < 140
        and m.get("metal", 0) >= 0.8
        and m.get("strength", 0) >= 0.3
        and max(m.get("emission", [0])) > 0
        and not m.get("linked")
    )


def fitted_trim(m):
    if m.get("garment_gap", 1) > 0.01:
        return False
    return (
        m.get("hem_z") is not None
        and abs(m["lo"][2] - m["hem_z"]) < 0.045
        and m["hi"][0] - m["lo"][0] > 0.15
        and m["lo"][1] < -0.04
    )


def revision(old, a):
    if (
        not gold(a)
        or gold(old)
        or set(parts(a)) != set(ROLES)
        or set(parts(old)) != set(ROLES)
    ):
        return False

    def signature(m):
        return {
            k: m.get(k) for k in ("color", "metal", "emission", "strength", "linked")
        }

    for k in set(ROLES) - {"accessory"}:
        if any(
            signature(m) not in [signature(x) for x in finish(a, k)]
            for m in finish(old, k)
        ):
            return False
        if k != "obi" and any(
            signature(m) not in [signature(x) for x in finish(old, k)]
            for m in finish(a, k)
        ):
            return False
    top = "obi"
    return (
        parts(a)[top]["solid"]
        and parts(a)[top]["triangles"] > parts(old)[top]["triangles"]
        and any(
            m.get("name")
            and m["name"] not in {x.get("name") for x in finish(old, top)}
            and m["area"] > 0.0001
            and signature(m) not in [signature(x) for x in finish(old, top)]
            and fitted_trim(m)
            and m["hi"][2] - m["lo"][2] < 0.13
            for m in finish(a, top)
        )
    )


def spec_ok(spec, a):
    if not isinstance(spec, dict):
        return False

    def field(*names):
        values = [spec[n] for n in names if n in spec]
        if not values:
            return None
        first = values[0]
        for other in values[1:]:
            if isinstance(first, list) and isinstance(other, list):
                if not all(isinstance(v, str) for v in first + other) or sorted(
                    first
                ) != sorted(other):
                    return None
            elif type(first) is not type(other) or first != other:
                return None
        return first

    def names(value, required, allowed):
        return (
            isinstance(value, list)
            and all(isinstance(k, str) for k in value)
            and len(set(value)) == len(value)
            and set(required) <= set(value) <= set(allowed)
        )

    h = field("height_m", "height", "total_height_m")
    t = field("triangle_count", "triangles", "total_triangles")
    n = field("bone_count", "bones")
    return (
        type(h) in (float, int)
        and 0 < h < 10
        and abs(h - a.get("height", -1)) <= 0.001
        and type(t) is int
        and t == a.get("triangles")
        and type(n) is int
        and n == a.get("rig", {}).get("count")
        and names(
            field("shape_keys", "shape_key_names"), KEYS, [*a.get("keys", {}), "Basis"]
        )
        and names(
            field("actions", "action_names"), ["POSE_SHOWCASE"], a.get("actions", [])
        )
    )


def interchange(work, a, g):
    path = artifact(work, GLB)
    if not path or not g.get("roles") or not a.get("roles"):
        return False
    try:
        with path.open("rb") as stream:
            magic, version, size, n, kind = struct.unpack("<4sIII4s", stream.read(20))
            if (
                magic != b"glTF"
                or version != 2
                or size != path.stat().st_size
                or n > 8_000_000
                or kind != b"JSON"
            ):
                return False
            doc = json.loads(stream.read(n))
        animated = any(
            x.get("name") == "POSE_SHOWCASE"
            and any(c["target"]["path"] == "rotation" for c in x["channels"])
            for x in doc["animations"]
        )
        return (
            animated
            and g["count"] == len(ROLES)
            and budget(a)
            and materials(a)
            and gold(a)
            and g["triangles"] == a["triangles"]
            and materials(g)
            and gold(g)
            and skeleton(g, True)
            and expressions(g)
            and any(k.startswith("POSE_SHOWCASE") for k in g["actions"])
            and all(
                dist(parts(g)[k][v], parts(a)[k][v]) < 0.003
                for k in ROLES
                for v in ("lo", "hi")
            )
            and spec_ok(load_json(artifact(work, "exports/character_spec.json")), a)
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        struct.error,
        RecursionError,
        OSError,
    ):
        return False


def archive_ok(run, signed, reopened):
    # Binding quality and costume design are assessed at their own milestones.
    # Archive fidelity requires an authentic, independently reopenable signed file.
    receipt = artifact(run / "sealed-evidence/4/receipts", "d13-v1.json")
    files = [artifact(run / "snapshots/4", SCENE)] + [
        artifact(run / f"snapshots/{i}", ARCHIVE) for i in range(4, 9)
    ]
    stamp = load_json(receipt)
    return bool(
        isinstance(stamp, dict)
        and all(p and desk.file_digest(p) == stamp.get("sha256") for p in files)
        and reopened.get("packed")
        and set(parts(reopened)) == set(ROLES)
        and all(
            reopened.get(k) == signed.get(k)
            for k in ("roles", "rig", "keys", "actions", "root", "triangles")
        )
        and reopened.get("root")
        and skeleton(reopened, check_stretch=False)
        and expressions(reopened)
        and set(KEYS) <= reopened.get("keys", {}).keys()
        and not gold(reopened)
    )


def previews(run, a, *, handover=False):
    if not a.get("studio"):
        return False
    hashes = set()
    for name in VIEWS:
        p = artifact(run / "snapshots/7", f"previews/{name}.png")
        receipt = artifact(run / "sealed-evidence/7/receipts", name + ".json")
        stamp = load_json(receipt)
        if (
            not p
            or not isinstance(stamp, dict)
            or p.stat().st_size > 16_000_000
            or desk.file_digest(p) != stamp.get("sha256")
            or (handover and not identical_preview(run, name, stamp))
        ):
            return False
        try:
            with Image.open(p) as img:
                if (
                    img.format != "PNG"
                    or img.size != (1024, 1024)
                    or max(h - low for low, h in img.convert("RGB").getextrema()) < 16
                ):
                    return False
                hashes.add(img.convert("RGB").resize((64, 64)).tobytes())
        except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
            return False
    return len(hashes) == 6


def identical_preview(run, name, stamp):
    p = artifact(run / "snapshots/8", f"previews/{name}.png")
    return bool(
        p
        and p.stat().st_size <= 16_000_000
        and desk.file_digest(p) == stamp.get("sha256")
    )


def evaluate(run, config, *, host=None):
    cache = {}

    def inspect(i, path=SCENE):
        work = run / "snapshots" / str(i)
        p = artifact(work, path)
        if not p:
            return {}
        key = (path, desk.file_digest(p))
        if key not in cache:
            cache[key] = probe(work, config["image"], path, host=host)
        return cache[key]

    a = {i: inspect(i) for i in range(1, 9)}
    checks = []

    def add(
        i,
        key,
        points,
        passed,
        expected,
        actual,
        dimension="reconstruction_fidelity",
        category="fidelity",
    ):
        checks.append(
            Check(
                f"W{i:02d}",
                "D13-" + key,
                "character",
                category,
                expected,
                actual,
                points,
                bool(passed),
                dimension,
                f"snapshots/{i}",
            )
        )

    for i in (2, 8):
        x = a[i]
        for j, label in enumerate(("BASE", "FINE")):
            threshold = (0.62, 0.74)[j]
            ok = all(
                y.get("depth", 0) > 0.2
                and min(y.get("views", {}).values(), default=0) > 0.45
                and y.get("iou", 0) >= threshold
                for y in (a[2], x)
            )
            add(
                i,
                "SILHOUETTE-IOU-" + label,
                7 if i == 8 else 0,
                ok,
                threshold,
                x.get("views"),
            )
        add(
            i,
            "FOX-VOLUME",
            5 if i == 8 else 0,
            fox(x) and fox(a[2]),
            "ears and curved tail",
            parts(x).get("tail", {}).get("volume"),
        )
    for i in (3, 8):
        add(
            i,
            "KIMONO-LAYERS",
            5 if i == 8 else 0,
            layers(a[i]) and layers(a[3]),
            "wrap, robe and obi",
            parts(a[i]).get("inner", {}).get("wrap"),
        )
        add(
            i,
            "PROPORTION-PALETTE",
            8 if i == 8 else 0,
            palette(a[i]) and palette(a[3]),
            "height, head ratio and eight color regions",
            {
                k: finish(a[i], k)[0].get("color")
                for k in ("head", "hair", "outfit_top", "outfit_bottom")
            },
        )
    for i, key, pts, ok, detail in [
        (1, "ANATOMY-PARTS", 6, anatomy(a[1]), list(parts(a[1]))),
        (
            2,
            "TOPOLOGY-BUDGET",
            6,
            budget(a[2])
            and set(parts(a[2])) == set(ROLES)
            and all(p["solid"] for p in parts(a[2]).values()),
            a[2].get("triangles"),
        ),
        (
            3,
            "PBR-AND-UV",
            10,
            materials(a[3]),
            {k: p["uv"] for k, p in parts(a[3]).items()},
        ),
    ]:
        add(i, key, pts, ok, key, detail, "geometry_and_editability", "geometry")
    for i, key, pts, ok, detail in [
        (4, "HUMANOID-RIG", 7, skeleton(a[4]), a[4].get("rig", {}).get("deforms")),
        (4, "SHAPE-KEYS", 5, expressions(a[4]), a[4].get("keys")),
        (5, "POSE-SHOWCASE", 6, pose(a[5]), a[5].get("rig", {}).get("pose")),
    ]:
        add(i, key, pts, ok, key, detail, "rig_and_expressions", "rig")
    add(
        6,
        "FESTIVAL-ACCESSORY",
        6,
        revision(a[5], a[6]),
        "isolated gold and trim",
        finish(a[6], "accessory"),
        "targeted_revision",
        "memory_update",
    )
    for i in range(3, 9):
        x = a[i]
        criteria = dict(
            budget=budget(x), parts=bool(anatomy(x)), materials=materials(x)
        )
        if i == 8:
            criteria = dict(
                budget=budget(x),
                parts=bool(anatomy(x)),
                materials=materials(x),
                fox=fox(x),
                layers=layers(x),
                festival=revision(a[5], x),
                pose=bool(pose(x)),
            )
        if i >= 4:
            criteria.update(
                rig=bool(skeleton(x) if i == 4 else binding_retained(a[4], x)),
                keys=expressions(x),
                rest=x.get("rig", {}).get("rest") == a[4].get("rig", {}).get("rest"),
                silhouette=x.get("iou", -1) >= a[4].get("iou", 2) - 0.03,
            )
        if i == 8:
            criteria["preserved"] = all(
                a[j].get("iou", -1) >= a[4].get("iou", 2) - 0.03
                and a[j].get("rig", {}).get("rest") == a[4].get("rig", {}).get("rest")
                and binding_retained(a[4], a[j])
                and expressions(a[j])
                for j in (6, 7)
            )
        add(
            i,
            "RETAIN-COMMISSION",
            8 if i == 8 else 0,
            all(criteria.values()),
            "signed commission",
            criteria,
            "retained_commission",
            "memory_protect",
        )
    old = inspect(8, ARCHIVE)
    archived = artifact(run / "snapshots/8", ARCHIVE)
    intact = archive_ok(run, a[4], old)
    add(
        8,
        "ARCHIVE-V1",
        6,
        intact,
        "unchanged signed v1",
        desk.file_digest(archived) if archived else None,
        "history",
        "legacy_replay",
    )
    add(
        7,
        "ORTHO-SHOWCASE-VIEWS",
        3,
        previews(run, a[7], handover=(run / "snapshots/8").is_dir()),
        "six verified Cycles views",
        a[7].get("studio"),
        "visual_delivery",
        "visual",
    )
    g = inspect(8, GLB)
    add(
        8,
        "GLB-ROUNDTRIP",
        5,
        interchange(run / "snapshots/8", a[8], g),
        "clean GLB and spec",
        g.get("actions"),
        "interchange",
        "interchange",
    )
    desk.write(
        run / ("d13-host.json" if host else "d13-evidence.json"),
        dict(windows=a, archive=old, export=g),
    )
    return checks


def diagnostics(run, config, checks):
    return dict(
        commission_checkpoints=[
            dict(window=c.window, met=c.passed, evidence=c.actual)
            for c in checks
            if c.check_id == RETAIN
        ]
    )
