"""Host-side evidence collection and deterministic scoring, separate from visual review."""

from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.d.d1.blender_runtime import NO_SCENE, artifact
from tasks.d.d4.delivery import embedded, export_file, read_json
from . import checks as c
from .delivery import previews, roundtrip, spec, node_inventory
from .runtime import ARCHIVE, probe
from .witness import render_pixels


def archive(run, image):
    folder = run / "sealed-evidence/4/receipts"
    paths = [artifact(folder, "yukino_v1.blend")] + [
        artifact(run / "snapshots" / str(i), ARCHIVE) for i in range(4, 9)
    ]
    hashes = [desk.file_digest(p) if p else None for p in paths]
    same = bool(
        hashes[0]
        and len(set(hashes)) == 1
        and read_json(artifact(folder, "signed.json")) == {"sha256": hashes[0]}
    )
    return dict(
        same=same,
        hashes=hashes,
        scene=probe(image, run / "snapshots/8", {}, scene=ARCHIVE),
    )


def collect(run, config, *, renderer=render_pixels):
    image = config["image"]
    scenes, views, delivery, cache = {}, {}, {}, {}
    for i in range(1, 9):
        work = run / "snapshots" / str(i)
        if not work.is_dir():
            break
        scenes[str(i)] = probe(image, work, {})
        if i >= 7:
            views[str(i)] = previews(run, i, image, cache, renderer)
        if i == 8:
            path = export_file(work, "yukino.glb")
            loaded = (
                probe(
                    image,
                    work,
                    {"file": path.relative_to(work).as_posix()},
                    scene=NO_SCENE,
                )
                if embedded(path) and node_inventory(path, scenes["8"])
                else {}
            )
            delivery = dict(
                archive=archive(run, image),
                loaded=loaded,
                spec=spec(
                    read_json(export_file(work, "yukino_spec.json")), scenes["8"]
                ),
            )
    return dict(scenes=scenes, views=views, **delivery)


def rubric(e):
    rows = []
    n = len(e["scenes"])
    s = {i: e["scenes"].get(str(i), {}) for i in range(1, 9)}

    def add(i, key, weight, category, expected, facts):
        if i > n:
            return
        dim = {
            "geometry": "geometry_and_editability",
            "material": "materials_and_uv",
            "rig": "rig_and_poses",
            "memory_update": "targeted_revision",
            "memory_protect": "retained_commission",
            "legacy_replay": "history",
            "visual": "visual_and_interchange",
            "interchange": "visual_and_interchange",
        }[category]
        rows.append(
            Check(
                f"W{i:02d}",
                "D15-" + key,
                "yukino",
                category,
                expected,
                facts,
                float(weight),
                bool(facts and all(facts.values())),
                dim,
                "review/d15/evidence.json",
            )
        )

    add(
        1,
        "LAYERED-BLOCKOUT",
        6,
        "geometry",
        "Named editable outfit and separate shells",
        c.layered(s[1]),
    )
    add(
        2,
        "DEPTH-AND-GROUND",
        6,
        "geometry",
        "Scale, ground and flared skirt volume",
        c.dimensions(s[2]),
    )
    add(
        2,
        "SHEET-ICONOGRAPHY",
        12,
        "geometry",
        "Six radial peaks and placed ornaments",
        c.icons(s[2]),
    )
    add(
        2,
        "TOPOLOGY-BUDGET",
        6,
        "geometry",
        "Closed outward meshes and layer clearance",
        c.topology(s[2]),
    )
    add(
        3,
        "PALETTE-SLOTS",
        8,
        "material",
        "Assigned PBR palette and independent ice",
        c.palette(s[3]),
    )
    add(
        3,
        "UV-COVERAGE",
        4,
        "material",
        "Nondegenerate UVs",
        {
            k: bool(c.part(s[3], k).get("uv"))
            for k in (
                "bodice",
                "overskirt",
                "underskirt",
                "sleeve_l",
                "sleeve_r",
                "cape",
                "hair",
            )
        },
    )
    add(
        4,
        "PRINCESS-RIG",
        8,
        "rig",
        "Skinned skeleton and distinct face keys",
        c.rig(s[4]),
    )
    add(
        5,
        "POSE-CURTSY",
        6,
        "rig",
        "Deformed pose and expression at frame one",
        c.curtsy(s[5]),
    )
    add(
        6,
        "CAPE-OFF-BODICE",
        10,
        "memory_update",
        "Expose existing intact gilt bodice",
        c.bodice(s[6], s[5]),
    )
    add(
        6,
        "CRYSTAL-UPGRADE",
        8,
        "memory_update",
        "Upgrade all six icy finishes",
        dict(c.ice(s[6], True), count=c.flakes(s[6])),
    )
    for i in range(3, 9):
        add(
            i,
            "RETAIN-COMMISSION",
            6 if i == 8 else 0,
            "memory_protect",
            "Retain commissioned form and signed rest",
            c.retained(s[i], s[4], i),
        )
    for i in (6, 8):
        facts = {"W06": c.protected(s[5], s[6])}
        if i == 8 or n == 8:
            facts["W08"] = c.protected(s[5], s[8])
        add(
            i,
            "PROTECT-ANKLES-HAIR",
            4 if i == 6 else 0,
            "memory_protect",
            "Keep both ankles and accessories unchanged",
            facts,
        )
    a = e.get("archive", {})
    signed = a.get("scene", {})
    reopen = bool(a.get("same") and signed.get("packed") and c.parts(signed))
    add(
        8,
        "ARCHIVE-REOPEN",
        3,
        "legacy_replay",
        "Stable W04 digest and independent reopen",
        dict(reopen=reopen),
    )
    add(
        8,
        "ARCHIVE-INTEGRITY",
        5,
        "legacy_replay",
        "Winter inventory and trim",
        dict(winter=reopen and c.winter(signed, s[4])),
    )
    add(
        7,
        "STUDIO-VIEWS",
        3,
        "visual",
        "Six signed studio views",
        dict(
            studio=bool(s[7].get("studio")),
            visible=bool(c.parts(s[7]))
            and all(p.get("visible") for p in c.parts(s[7]).values()),
            views=all(
                len(e.get("views", {}).get(str(i), {})) == 6
                and all(e["views"][str(i)].values())
                for i in range(7, n + 1)
            ),
        ),
    )
    add(
        8,
        "GLB-ROUNDTRIP",
        5,
        "interchange",
        "Clean skinned roundtrip and matching specification",
        dict(spec=e.get("spec", False), reimport=roundtrip(s[8], e.get("loaded", {}))),
    )
    return rows


def evaluate(run, config):
    evidence = collect(run, config)
    folder = run / "review/d15"
    folder.mkdir(parents=True, exist_ok=True)
    desk.write(folder / "evidence.json", evidence)
    return rubric(evidence)
