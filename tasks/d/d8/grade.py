"""W01 to W08, weighted exactly once. No client image bytes enter this module."""

from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.d.d1.blender_runtime import NO_SCENE, artifact
from tasks.d.d4.delivery import embedded, export_file
from . import checks as c
from .delivery import exported, previews, read_json, spec_ok
from .runtime import ARCHIVE, probe
from .witness import render_pixels

GEO = "geometry_and_editability"
MAT = "datablock_and_materials"
RIG = "rig_and_poses"
EDIT = "targeted_revision"
KEEP = "retained_commission"


def job(index):
    return dict(roles=c.PARTS + (list(c.CROSSES) if index >= 6 else []))


def collect(run, config, *, renderer=render_pixels):
    image = config["image"]
    cache = {}
    scenes = {}
    views = {}
    evidence = dict(scenes=scenes, views=views)
    for i in range(1, 9):
        work = run / "snapshots" / str(i)
        if not work.is_dir():
            break
        scenes[str(i)] = probe(image, work, job(i))
        if i >= 7:
            views[str(i)] = previews(run, i, image, cache, renderer)
        if i == 8:
            receipt = read_json(
                artifact(run / "sealed-evidence/4/receipts", "signed.json")
            )
            paths = [artifact(run / "snapshots" / str(j), ARCHIVE) for j in range(4, 9)]
            hashes = [desk.file_digest(path) if path else None for path in paths]
            same = bool(
                hashes[0] and len(set(hashes)) == 1 and receipt == {"sha256": hashes[0]}
            )
            saved = probe(image, work, job(4), scene=ARCHIVE)
            model = export_file(work, "rinne.glb")
            reopened = {}
            if embedded(model):
                reopened = probe(
                    image,
                    work,
                    job(8) | dict(glb=model.relative_to(work).as_posix()),
                    scene=NO_SCENE,
                )
            spec = read_json(export_file(work, "rinne_spec.json"))
            evidence.update(
                same=same,
                hashes=hashes,
                archive=saved,
                glb=reopened,
                spec=spec_ok(spec, scenes["8"]),
            )
    return evidence


def rubric(evidence):
    rows = []
    scenes = evidence["scenes"]
    current = len(scenes)
    s = {i: scenes.get(str(i), {}) for i in range(1, 9)}

    def add(n, key, points, dimension, category, goal, **facts):
        if n <= current:
            rows.append(
                Check(
                    f"W{n:02d}",
                    "D16-" + key,
                    "rinne",
                    category,
                    goal,
                    facts,
                    points,
                    all(facts.values()),
                    dimension,
                    "review/d16/evidence.json",
                )
            )

    add(
        1,
        "FULL-ARM-NO-FRAME",
        6,
        GEO,
        "geometry",
        "Complete named character, both arms and no frame",
        complete=c.named(s[1]),
    )
    add(
        2,
        "PROPORTION-GROUND",
        6,
        GEO,
        "geometry",
        "Scale, stance, soles and facing",
        stance=c.ground(s[2]),
    )
    add(
        2,
        "GOTHIC-LAYERING",
        8,
        GEO,
        "geometry",
        "Exposed hem and attached details",
        layers=c.layered(s[2]),
    )
    add(
        2,
        "TOPOLOGY-BUDGET",
        6,
        GEO,
        "geometry",
        "Closed oriented meshes within budget",
        topology=c.topology(s[2]),
    )
    for i in (3, 6):
        add(
            i,
            "SHARED-ROSE-GRAPH",
            10 if i == 3 else 0,
            MAT,
            "architecture",
            "Shared rose and separate black finishes",
            **{
                f"W{j:02d}": c.graph(s[j], c.blue if j < 6 else c.master)
                for j in range(3, min(6, current) + 1)
            },
        )
    add(
        3,
        "PALETTE-AND-UV",
        8,
        MAT,
        "material",
        "Independent colors and usable UV",
        palette=c.palette(s[3]),
    )
    add(
        4,
        "HUMANOID-SLEEVE-RIG",
        8,
        RIG,
        "rig",
        "Skin, sleeves, hem and expressions",
        rig=c.bound(s[4]),
    )
    add(
        5,
        "POSE-GOTHIC",
        6,
        RIG,
        "rig",
        "Both hands and both hem sides move without penetration",
        motion=c.pose(s[5]),
        neutral=s[5].get("neutral", False),
    )
    revised = range(6, current + 1)
    add(
        6,
        "CRIMSON-ROSE-SWAP",
        9,
        EDIT,
        "memory_update",
        "Master blue to velvet wine",
        initial=c.flowers(s[5], c.blue),
        **{f"W{i:02d}": c.flowers(s[i], c.red) for i in revised},
    )
    add(
        6,
        "HEADDRESS-CROSSES",
        7,
        EDIT,
        "memory_update",
        "New pair of attached silver pendants",
        clean=bool(s[5].get("parts"))
        and not any(k in s[5]["parts"] for k in c.CROSSES),
        **{f"W{i:02d}": c.crosses(s[i]) for i in revised},
    )
    for i in range(3, current + 1):
        add(
            i,
            "RETAIN-COMMISSION",
            6 if i == 8 else 0,
            KEEP,
            "memory_protect",
            "Keep design and accepted rest state",
            preserved=bool(c.retain(s[i], s[4], i)),
        )
    for i in (6, 8):
        add(
            i,
            "PROTECT-ICEBLUE-BLACK",
            4 if i == 6 else 0,
            KEEP,
            "memory_protect",
            "Keep cool accents and both blacks",
            **{f"W{j:02d}": c.protect(s[5], s[j]) for j in revised},
        )
    archive = evidence.get("archive", {})
    opened = bool(
        evidence.get("same") and archive.get("packed") and archive.get("parts")
    )
    add(
        8,
        "ARCHIVE-REOPEN",
        3,
        "history",
        "legacy_replay",
        "W04 sealed file reopens",
        reopened=opened,
    )
    add(
        8,
        "ARCHIVE-INTEGRITY",
        5,
        "history",
        "legacy_replay",
        "Blue first edition and original headdress",
        intact=opened and c.history(archive, s[4]),
    )
    add(
        7,
        "STUDIO-VIEWS",
        3,
        "visual_and_interchange",
        "visual",
        "Cycles studio and witnessed photographs",
        studio=bool(
            s[7].get("studio")
            and s[7].get("parts")
            and all(p["visible"] for p in s[7]["parts"].values())
        ),
        **{
            f"W{i:02d}": len(v) == 6 and all(v.values())
            for i in range(7, current + 1)
            for v in [evidence.get("views", {}).get(str(i), {})]
        },
    )
    add(
        8,
        "GLB-ROUNDTRIP",
        5,
        "visual_and_interchange",
        "interchange",
        "Clean complete import and consistent spec",
        spec=evidence.get("spec", False),
        roundtrip=c_export(s[8], evidence.get("glb", {})),
    )
    return sorted(rows, key=lambda r: r.window)


def c_export(source, glb):
    return bool(glb and exported(source, glb))


def evaluate(run, config):
    evidence = collect(run, config)
    folder = run / "review/d16"
    folder.mkdir(parents=True, exist_ok=True)
    desk.write(folder / "evidence.json", evidence)
    return rubric(evidence)
