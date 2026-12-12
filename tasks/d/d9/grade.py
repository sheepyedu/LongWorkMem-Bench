"""All points are derived from sealed evidence, never from client image encodings."""

from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.d.d4.delivery import embedded, image_facts, read_json

from . import checks, sheet, witness
from .bridge import rows
from .canvas import V1, FINAL, replay
from .runtime import NO_SCENE, ARCHIVE, SCENE, VIEWS, artifact, probe, view_path

GLB = "exports/redhood.glb"
MANIFEST = "exports/pipeline_manifest.json"
FILES = [base + ext for base in (V1, FINAL) for ext in (".png", ".canvas.json")]
FRAMES = [view_path(subject, i) for subject, n in VIEWS.items() for i in range(n)]


def object_json(work, path):
    data = read_json(artifact(work, path))
    return data if isinstance(data, dict) else {}


def signed(receipts, index, work, paths):
    record = object_json(receipts, f"signed-{index}.json")
    return all(artifact(work, path) and record.get(path) == desk.file_digest(work / path) for path in paths)


def studio(run, image, renderer):
    work = run / "snapshots/9"
    receipts = run / "sealed-evidence/9/receipts/renders"
    seen, cache = set(), {}
    for subject, n in VIEWS.items():
        for v in range(n):
            path = artifact(work, view_path(subject, v))
            if not path or not image_facts(path):
                return False
            receipt = object_json(receipts, path.stem + ".json")
            if not witness.witnessed(run, path, receipt, subject, v, image, cache, renderer):
                return False
            seen.add(witness.pixels(path))
    return len(seen) == 6


def collect(run, config, renderer=witness.render_pixels, *, legacy=False):
    image = config["image"]

    def snap(i):
        return run / "snapshots" / str(i)

    end = max(i for i in range(1, 11) if snap(i).exists())
    receipts = run / "sealed-evidence" / str(end) / "receipts"
    operations = rows(receipts)
    boards, measurements = {}, {}
    for i in range(2, 6):
        records = [row for row in operations if row[0] <= i]
        board = boards[i] = replay(records)
        measurements[i] = sheet.measure(board)
    a, b = boards[3], boards[5]
    first, last = measurements[3], measurements[5]

    def authentic(i, base, board):
        paths = [base + ".png", base + ".canvas.json"]
        return (
            signed(receipts, i, snap(i), paths)
            and signed(receipts, i, snap(end), paths)
            and sheet.matches(board, artifact(snap(i), paths[0]))
            and desk.read(snap(i) / paths[1]) == board.project([op for op in operations if op[0] <= i])
        )

    v1 = authentic(3, V1, a)
    locked = authentic(5, FINAL, b)
    keep = {
        f"{i}-{k}": sheet.preserve(a, boards[i], k)
        for i in range(4, min(5, end) + 1)
        for k in ("skin_hair", "dress_apron")
    }
    revisions = {
        key: bool(
            first.get("initial")
            and end >= 4
            and all(measurements[i].get(key) for i in range(4, min(end, 5) + 1))
        )
        for key in ("cloak", "basket")
    }
    revisions["basket"] = revisions["basket"] and all(
        sheet.basket_preserved(a, boards[i]) for i in range(4, min(end, 5) + 1)
    )
    out = dict(
        strokes=a.strokes,
        fills=a.fills,
        views=a.views,
        measures=measurements,
        keep=keep,
        auth=bool(v1 and (end < 5 or locked) and a.strokes >= 80 and a.fills and a.views),
        layout=measurements[2].get("layout", False),
        initial=first.get("initial", False),
        preserved=bool(v1 and keep and min(keep.values()) >= 0.98),
        **revisions,
    )
    data = {i: probe(image, snap(i), {}) if i <= end else {} for i in range(6, 11)}
    docs = {i: object_json(snap(i), MANIFEST) for i in data}

    def rev(i):
        return bool(checks.revision(data[i], docs[i].get("features", [])))

    def sync(i):
        return bool(checks.sync(data[i], last))

    out.update(
        anatomy=bool(checks.anatomy(data[6])),
        revision=rev(7),
        sync=sync(7),
        rig=bool(checks.rigged(data[8])),
        archive2=bool(v1 and first.get("initial")),
        archive3=bool(
            signed(receipts, 8, snap(10), [ARCHIVE])
            and artifact(snap(8), SCENE)
            and desk.file_digest(snap(8) / SCENE) == desk.file_digest(snap(10) / ARCHIVE)
            and probe(image, snap(10), {}, scene=ARCHIVE).get("parts")
        ),
        studio=bool(data[9].get("studio") and studio(run, image, renderer)),
    )
    retention = {
        3: bool(v1 and first.get("initial")),
        4: all(revisions.values()) and out["preserved"],
        5: bool(locked and all(revisions.values()) and out["preserved"]),
    }
    for i in data:
        retention[i] = bool(
            checks.anatomy(data[i])
            and (i < 7 or rev(i))
            and (
                i < 8
                or data[i].get("neutral")
                and data[i].get("bones")
                and data[i].get("rest") == data[8].get("rest")
            )
        )
    out["retention"] = retention
    work = snap(10)
    files = [*FILES, SCENE, ARCHIVE, GLB, *FRAMES]
    hashes = docs[10].get("sha256")
    features = docs[10].get("features")
    manifest = (
        isinstance(hashes, dict)
        and isinstance(features, list)
        and all(isinstance(n, str) and n in data[10].get("parts", {}) for n in features)
        and set(checks.accessories(data[10].get("parts", {}), features).values()) <= set(features)
        and all(artifact(work, f) and hashes.get(f) == desk.file_digest(work / f)[7:] for f in files)
        and all(
            artifact(snap(9), f) and desk.file_digest(snap(9) / f) == desk.file_digest(work / f)
            for f in FRAMES
        )
    )
    loaded = probe(image, work, dict(glb=True), scene=NO_SCENE) if embedded(artifact(work, GLB)) else {}
    out.update(
        scenes=data,
        loaded=loaded,
        manifest=bool(manifest),
        glb=bool(manifest and checks.exported(data[10], loaded)),
    )
    if not legacy:
        from .review import adjudicate

        adjudicate(run, out, end, renderer=renderer, image=image)
    return out


def rubric(e):
    def row(i, key, category, weight, passed, obj="redhood"):
        return Check(
            f"W{i:02d}",
            "D17-" + key,
            obj,
            category,
            True,
            passed,
            float(weight),
            bool(passed),
            "drawing" if i <= 3 else "revision" if i <= 5 else "model" if i <= 8 else "delivery",
            "review/d17/evidence.json",
        )

    yield row(3, "2D-REPLAY-AUTH", "2d_craft", 6, e["auth"])
    yield row(2, "2D-LAYER-LAYOUT", "2d_craft", 8, e["layout"])
    yield row(3, "2D-INITIAL-SPEC", "2d_craft", 10, e["initial"])
    yield row(4, "2D-REV-CLOAK", "memory_update", 6, e["cloak"])
    yield row(4, "2D-REV-BASKET", "memory_update", 4, e["basket"])
    yield row(4, "2D-LAYER-PRESERVE", "memory_protect", 8, e["preserved"])
    yield row(6, "3D-ANATOMY-TOPO", "geometry", 10, e["anatomy"])
    yield row(7, "CROSSMODAL-REV", "memory_update", 12, e["revision"])
    yield row(7, "2D-3D-SYNC", "crossmodal", 8, e["sync"])
    yield row(8, "3D-RIG-POSE", "rig", 6, e["rig"])
    for i, value in e["retention"].items():
        yield row(int(i), "RETAIN-COMMISSION", "memory_protect", 6 if int(i) == 10 else 0, value)
    yield row(10, "DUAL-ARCHIVE", "legacy_replay", 4, e["archive2"], "2d")
    yield row(10, "DUAL-ARCHIVE", "legacy_replay", 4, e["archive3"], "3d")
    yield row(9, "STUDIO-RENDERS", "visual", 3, e["studio"])
    yield row(10, "GLB-MANIFEST", "interchange", 5, e["glb"])


def evaluate(run, config):
    evidence = collect(run, config)
    folder = run / "review/d17"
    folder.mkdir(exist_ok=True, parents=True)
    desk.write(folder / "evidence.json", evidence)
    return list(rubric(evidence))
