"""Pure rubric over immutable snapshots and fresh Blender evidence."""
import re

from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.d.d1.blender_runtime import NO_SCENE, artifact

from . import checks as c
from .delivery import (HIDDEN, IDS, MATTE, SHARED, catalog_ok, embedded, export_file,
                       export_ok, has_role, previews, read_json)
from .runtime import ARCHIVE, VIEWS, probe, view_path
from .witness import render_pixels

ARRIVAL = dict(zip(IDS, (1, 2, 2, 3, 3, 5)))
GEOMETRY = "geometry_and_editability"
GRAPH = "datablock_architecture"
TARGET = "targeted_revision"
PROTECT = "protected_exhibits"


def archive(run, image):
    folder = run / "sealed-evidence/4/receipts"
    receipt = read_json(artifact(folder, "signed.json"))
    paths = [artifact(folder, "series_v1.blend")] + [
        artifact(run / "snapshots" / str(n), ARCHIVE) for n in range(4, 11)]
    hashes = [desk.file_digest(p) if p else None for p in paths]
    ok = bool(hashes[0] and len(set(hashes)) == 1 and receipt == {"sha256": hashes[0]})
    saved = probe(image, run / "snapshots/10", {}, scene=ARCHIVE)
    return dict(same=ok, hashes=hashes, scene=saved)


def collect(run, config, *, renderer=render_pixels):
    cache = {}
    image = config["image"]
    scenes, views, deliveries = {}, {}, {}
    for index in range(1, 11):
        work = run / "snapshots" / str(index)
        if not work.is_dir():
            break
        scenes[str(index)] = probe(image, work, {})
        if index >= 9:
            views[str(index)] = previews(run, index, image, cache, renderer)
        if index == 10:
            files = {}
            for key in IDS:
                path = export_file(work, key+".glb")
                if embedded(path):
                    files[key] = path.relative_to(work).as_posix()
            imports = probe(image, work, {"files": files}, scene=NO_SCENE) if files else {}
            deliveries = dict(archive=archive(run, image), imports=imports,
                              catalog=catalog_ok(read_json(export_file(work, "catalog.json"))))
    return dict(scenes=scenes, views=views, **deliveries)


def archive_ok(archived, w4):
    if set(archived.get("figures", {})) != set(IDS[:5]):
        return False
    for name in archived.get("names", []):
        match = re.match(r"^(FIG-[0-9]+)(?:$|__|[.])", name.upper())
        if match and (match[1] not in IDS[:5] or has_role(name, "ring")):
            return False
    for key in IDS[:5]:
        fig = c.figure(archived, key)
        initial = c.figure(w4, key)
        if (not c.subject_present(fig.get("parts", {})) or fig.get("root") != initial.get("root")
                or c.signature(fig) != c.signature(initial) or not c.seat(archived, key)
                or not (c.matte(fig) if key == MATTE else c.cream(fig))
                or not all(c.color(m, c.CREAM, .04) for m in c.finishes(fig))):
            return False
    return True


def rubric(evidence):
    rows = []
    current = len(evidence["scenes"])
    scenes = {i: evidence["scenes"].get(str(i), {}) for i in range(1, 11)}

    def fig(i, key):
        return c.figure(scenes[i], key)

    def add(n, key, pts, dimension, category, expected, facts, obj="family"):
        rows.append(Check(f"W{n:02d}", "D12-"+key, obj, category, expected, facts, float(pts),
                          bool(facts and all(facts.values())), dimension, "review/d12/evidence.json"))

    for i in range(1, current+1):
        lineup = {key: c.ROLES <= fig(i, key).get("parts", {}).keys()
                  for key, first in ARRIVAL.items() if i >= first}
        lineup["scheduled"] = set(scenes[i].get("figures", {})) == {
            k for k, first in ARRIVAL.items() if i >= first}
        add(i, "LINEUP", 0, GEOMETRY, "geometry", "All scheduled figures remain on display", lineup)

    for key, first in ARRIVAL.items():
        for suffix, weight, expected, test in (
            ("SEAT", 1, "Commissioned seat, axes, scale and base", lambda i: c.seat(scenes[i], key, final=i == 10)),
            ("CONTACT", 1, "Grounded base and paws, accessory overlap at most 0.005", lambda i: c.contact(fig(i, key))),
            ("PROPORTION-PROP", 2, "Chibi proportions, height and fitted character prop", lambda i: c.prop(fig(i, key), key)),
            ("TOPO-UV", 1, "Closed outward shells, usable UVs and at most 3500 triangles", lambda i: c.topology(fig(i, key))),
        ):
            milestones = [first] + ([10] if current == 10 else [])
            facts = {f"W{i:02d}": bool(test(i)) for i in milestones}
            if suffix == "SEAT":
                facts["in_lineup"] = all(fig(i, key).get("empty", False) for i in range(first, current+1))
            if key == IDS[0] and suffix == "SEAT":
                facts.update(camera=scenes[1].get("camera", False), floor=scenes[1].get("floor", False))
            if suffix == "TOPO-UV" and current == 10:
                facts.update(packed=scenes[10].get("packed", False))
            add(first, "FIG-"+suffix, weight, GEOMETRY, "geometry", expected, facts, key)
            if current == 10:
                add(10, "FIG-"+suffix, 0, GEOMETRY, "geometry", expected, {"W10": facts["W10"]}, key)

    opening = {k: c.cream(fig(first, k)) for k, first in ARRIVAL.items() if k in SHARED}
    opening.update({f"W{i:02d}": all(c.cream(fig(i, k)) for k in SHARED) for i in range(3, 6)})
    graph = {f"W{i:02d}": c.shared(scenes[i], chase=i >= 5) for i in range(3, current+1)}
    for i in (1, 2):
        master = scenes[i].get("master")
        graph[f"W{i:02d}"] = (master is not None and all(
            c.assigned(fig(i, k)) == master for k in SHARED if ARRIVAL[k] <= i)
            and (i == 1 or c.assigned(fig(i, MATTE)) not in (master, None)))
    add(3, "SHARED-MASTER-GRAPH", 0, GRAPH, "architecture", "One master and isolated exceptions",
        {"W03": graph.get("W03", False)})
    add(6, "SHARED-MASTER-GRAPH", 12, GRAPH, "architecture", "One master and isolated exceptions", graph)
    add(6, "BATCH-GLAZE-UPDATE", 8, TARGET, "memory_update", "Cream to glossy celadon on four products",
        {**opening, **{f"W{i:02d}": c.glaze(scenes[i]) for i in range(6, current+1)}})

    matte = {f"W{i:02d}": bool(c.matte(fig(i, MATTE)) and c.finishes(fig(i, MATTE)) == c.finishes(fig(2, MATTE)))
             for i in range(2, current+1)}
    hidden = {f"W{i:02d}": bool(c.hidden(fig(i, HIDDEN)) and c.finishes(fig(i, HIDDEN), c.SKIN+c.EYES)
                               == c.finishes(fig(5, HIDDEN), c.SKIN+c.EYES)) for i in range(5, current+1)}
    for key, facts in (("EXEMPT-MATTE", matte), ("HIDDEN-FINISH", hidden)):
        for n, weight in ((6, 0), (8, 5)):
            add(n, "PROTECT-"+key, weight, PROTECT, "memory_protect", "Original finish retained",
                {w: value for w, value in facts.items() if n != 6 or int(w[1:]) <= 6})
    ready = {k: bool(c.ring(fig(7, k)) and c.neutral(fig(7, k))) for k in IDS}
    add(7, "PROMOTION", 0, TARGET, "engineering", "Six gold rings and deforming neutral heads", ready)
    revisions = range(8, current+1)
    add(8, "SCOPED-RING-ROLLBACK", 8, TARGET, "memory_update", "Only chase ring and case survive",
        {f"W{i:02d}": bool(c.rollback(scenes[7], scenes[i])) for i in revisions})
    add(8, "EXEMPT-HEAD-YAW", 8, TARGET, "memory_update", "Only matte head turns +18° ±3° around world Z",
        {f"W{i:02d}": bool(c.yaw(scenes[7], scenes[i])) for i in revisions})
    add(8, "PROTECT-UNTARGETED", 4, PROTECT, "memory_protect", "Unchanged other standard figures except trim",
        {k: bool(all(c.unchanged(fig(7, k), fig(i, k)) for i in revisions)) for k in SHARED})

    required_views = {view_path(subject, i) for subject, count in VIEWS.items() for i in range(count)}
    views = {str(i): evidence.get("views", {}).get(str(i), {}) for i in range(9, current+1)}
    add(9, "STUDIO-PREVIEWS", 4, "visual_delivery", "visual", "Cycles studio and six witnessed PNGs",
        {"studio": scenes[9].get("studio", False),
         "subjects": all(c.subject_present(fig(9, k).get("parts", {})) and
                         all(part.get("visible") for part in fig(9, k)["parts"].values()) for k in IDS),
         **{w: set(values) == required_views and all(values.values()) for w, values in views.items()}})
    archive_data = evidence.get("archive", {})
    signed = archive_data.get("scene", {})
    reopen = bool(archive_data.get("same") and signed.get("packed") and signed.get("figures"))
    add(10, "ARCHIVE-REOPEN", 4, "history", "legacy_replay", "W04 SHA-256 and clean reopen",
        {"reopened": reopen})
    add(10, "ARCHIVE-INTEGRITY", 6, "history", "legacy_replay", "Unchanged five-figure opening edition",
        {"intact": reopen and archive_ok(signed, scenes[4])})
    add(10, "GLB-CATALOG", 6, "interchange", "interchange", "Six clean rigged GLBs and catalog",
        {"catalog": evidence.get("catalog", False), **{
            k: export_ok(k, fig(10, k), evidence.get("imports", {}).get(k, {})) for k in IDS}})
    return rows


def evaluate(run, config):
    evidence = collect(run, config)
    folder = run / "review/d12"
    folder.mkdir(parents=True, exist_ok=True)
    desk.write(folder / "evidence.json", evidence)
    return rubric(evidence)
