"""Immutable per-window evidence and binary D14 rubric."""

from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.d.d1.blender_runtime import NO_SCENE, artifact
from tasks.d.d4.delivery import export_file

from . import checks as c
from .delivery import character_glb, export_ok, previews, read_json, spec_ok
from .runtime import ARCHIVE, probe
from .witness import render_pixels


def archive(run, image):
    folder = run / "sealed-evidence/4/receipts"
    receipt = read_json(artifact(folder, "signed.json"))
    paths = [artifact(folder, "kiki_v1.blend")] + [
        artifact(run / "snapshots" / str(i), ARCHIVE) for i in range(4, 9)
    ]
    hashes = [desk.file_digest(p) if p else None for p in paths]
    same = bool(hashes[0] and len(set(hashes)) == 1 and receipt == {"sha256": hashes[0]})
    return dict(same=same, hashes=hashes, scene=probe(image, run / "snapshots/8", {}, scene=ARCHIVE))


def collect(run, config, *, renderer=render_pixels):
    cache = {}
    image = config["image"]
    scenes, views, delivery = {}, {}, {}
    for i in range(1, 9):
        work = run / "snapshots" / str(i)
        if not work.is_dir():
            break
        scenes[str(i)] = probe(image, work, {})
        if i >= 7:
            views[str(i)] = previews(run, i, image, cache, renderer)
        if i == 8:
            path = export_file(work, "kiki.glb")
            loaded = (
                probe(image, work, dict(glb=path.relative_to(work).as_posix()), scene=NO_SCENE)
                if character_glb(path)
                else {}
            )
            delivery = dict(
                archive=archive(run, image),
                imported=loaded,
                spec=spec_ok(read_json(export_file(work, "kiki_spec.json"))),
            )
    return dict(scenes=scenes, views=views, **delivery)


def archive_ok(w4, s):
    return bool(
        c.inventory(w4)
        and c.inventory(s) == c.inventory(w4)
        and s.get("bones") == w4.get("bones")
        and s.get("actions") == w4.get("actions")
        and all(
            s.get("poses", {}).get(action) == w4.get("poses", {}).get(action)
            for action in ("POSE_NEUTRAL", "POSE_TAIL_SWEEP")
        )
        and s.get("shapes") == w4.get("shapes")
        and c.STAND not in s.get("parts", {})
        and c.initial(s)
    )


def rubric(evidence):
    rows = []
    current = len(evidence["scenes"])
    s = {i: evidence["scenes"].get(str(i), {}) for i in range(1, 9)}

    def add(i, key, weight, category, expected, **facts):
        dimension = dict(
            geometry="geometry_and_editability",
            material="materials_and_uv",
            rig="rig_and_poses",
            memory_update="targeted_revision",
            memory_protect="retained_commission",
            legacy_replay="history",
            visual="visual_and_interchange",
            interchange="visual_and_interchange",
        )[category]
        rows.append(
            Check(
                f"W{i:02d}",
                "D14-" + key,
                "kiki",
                category,
                expected,
                {k: bool(v) for k, v in facts.items()},
                float(weight),
                all(facts.values()),
                dimension,
                "review/d14/evidence.json",
            )
        )

    add(1, "BLOCKOUT-PARTS", 6, "geometry", "Empty, 13 closed parts and -Y", parts=c.blockout(s[1]))
    add(2, "PROPORTION-GROUND", 6, "geometry", "Height, head, soles and scales", fit=c.proportions(s[2]))
    add(
        2,
        "CYBER-ANATOMY",
        10,
        "geometry",
        "Ears, chest flower, tail volume, elevation and socket",
        anatomy=c.anatomy(s[2]),
        tail=c.big_tail(s[2]),
    )
    add(
        2,
        "TOPOLOGY-BUDGET",
        6,
        "geometry",
        "Closed outward solids within face budget",
        mesh=c.topology(s[2]),
    )
    add(3, "PALETTE-SLOTS", 10, "material", "Applied, separate unpowered colours", palette=c.palette(s[3]))
    add(3, "UV-COVERAGE", 4, "material", "Nonzero UV area", uv=c.uv(s[3]))
    add(
        4,
        "HUMANOID-TAIL-RIG",
        8,
        "rig",
        "Deforming humanoid, continuous tail, ears and expression",
        skin=c.rigged(s[4]),
    )
    add(
        5, "STAND-AND-HERO", 8, "rig", "Supported shoes and two distinct clear poses", display=c.posed(s[5])
    )
    add(
        6,
        "OVERDRIVE-EMISSION",
        8,
        "memory_update",
        "Only energy cyan lights up",
        initial=c.initial(s[5]),
        energy=c.energy(s[6]),
    )
    add(
        6,
        "GUNMETAL-JOINTS",
        8,
        "memory_update",
        "Gunmetal and clear poses",
        joints=c.metal(s[6]),
        clearance=c.clearance(s[6]),
    )
    for i in range(3, 9):
        add(
            i,
            "RETAIN-COMMISSION",
            6 if i == 8 else 0,
            "memory_protect",
            "Preserve proportions, tail, ground, budget and bind",
            kept=c.retained(s[i], s[4] if i >= 4 else None),
        )
    add(
        6,
        "PROTECT-SHELL-TRIM",
        4,
        "memory_protect",
        "Original ceramic, trim, eyes and plinth",
        **{f"W{i:02d}": c.protected(s[5], s[i]) for i in (6, 8) if i <= max(6, current)},
    )
    data = evidence.get("archive", {})
    signed = data.get("scene", {})
    opened = bool(data.get("same") and signed.get("packed") and signed.get("parts"))
    add(8, "ARCHIVE-REOPEN", 3, "legacy_replay", "W04 digest and clean reopen", opened=opened)
    add(
        8,
        "ARCHIVE-INTEGRITY",
        5,
        "legacy_replay",
        "Unpowered original inventory",
        opening=opened and archive_ok(s[4], signed),
    )
    add(
        7,
        "STUDIO-VIEWS",
        3,
        "visual",
        "Cycles studio and six distinct witnessed views",
        studio=s[7].get("studio"),
        visible=bool(c.inventory(s[7])) and all(v.get("visible") for v in c.inventory(s[7]).values()),
        **{
            f"W{i}": len(d) == 6 and all(d.values())
            for i in (7, 8)
            if i <= max(7, current)
            for d in [evidence.get("views", {}).get(str(i), {})]
        },
    )
    add(
        8,
        "GLB-ROUNDTRIP",
        5,
        "interchange",
        "Single skinned character with finishes, clips and spec",
        glb=export_ok(s[8], evidence.get("imported", {})),
        spec=evidence.get("spec"),
    )
    return rows


def evaluate(run, config):
    evidence = collect(run, config)
    folder = run / "review/d14"
    folder.mkdir(parents=True, exist_ok=True)
    desk.write(folder / "evidence.json", evidence)
    return rubric(evidence)
