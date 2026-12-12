"""Publish only the allow-listed D09 gold files. Keep raw runs outside Git."""

import argparse
import csv
import json
from pathlib import Path
from shutil import copyfile

from tasks.creation import desk
from tasks.d.d1 import grade
from .build import HERE, ROOT, digest, save
from .photograph import SIZES, pixels

CONTROLS = [
    "reference",
    "blank",
    "floating-or-clipping",
    "flat-card-shortcut",
    "shared-material-leak",
    "wrong-cat-flipped",
]
FILES = [
    "scene/scene.blend",
    "history/nox_v1.blend",
    "exports/cat.glb",
    "exports/cat_spec.json",
    "exports/pose.json",
]
RUNS = ["d09-long", "d09-short"] + ["d09-" + k for k in CONTROLS]


def files_under(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def compare_scores(review):
    def score(label):
        return {
            r["check_id"]: float(r["awarded"])
            for r in rows(review / f"d09-{label}-official.csv")
            if r["window"] == "W08" and float(r["weight"])
        }

    a, b = score("long"), score("short")
    if a.keys() != b.keys() or not a:
        raise RuntimeError("Different W08 criteria")
    return dict(long=a, short=b, short_minus_long=round(sum(b.values()) - sum(a.values()), 4))


def index_trace(run):
    m = desk.load(run)
    events = []
    for entry in (run / "trace/mcp.jsonl").read_bytes().splitlines():
        event = json.loads(entry)
        assert not event["result"].get("status") and not event["result"].get("error")
        args = event["args"]
        if "code" in args:
            args["code_sha256"] = desk.digest(args.pop("code").encode())
        events.append(
            dict(
                seq=event["seq"],
                window=event["window"],
                tool=event["tool"],
                args=args,
                elapsed_ms=event["elapsed_ms"],
                receipt=desk.digest(entry),
            )
        )
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    blocks = [
        {k: block[k] for k in ("window", "first_tool", "last_tool", "prompt_hash", "snapshot_tree_hash")}
        for block in m["blocks"]
    ]
    return dict(windows=blocks, events=events, trace_sha256=digest(run / "trace/mcp.jsonl"))


def collect(base, out):
    long = base / "d09-final/d09-long"
    short = base / "d09-final/d09-short"
    reviews = base / "d09-reviews"
    gallery = base / "d09-final-gallery"
    frames = desk.read(long / "d09-frames.json")
    replay = desk.read(base / "d09-pixels/pixels.json")
    w08 = long / "snapshots/8"
    doc = desk.load(long)
    desk.verify(long, doc)
    desk.verify(short, desk.load(short))
    assert doc["targets"] == list(range(1, 9)) and desk.load(short)["targets"] == [8]
    assert files_under(long / "snapshots/7") == files_under(short / "snapshots/7")
    assert digest(w08 / "history/nox_v1.blend") == digest(long / "snapshots/4/scene/scene.blend")
    scene = digest(w08 / "scene/scene.blend")
    assert scene == digest(long / "snapshots/7/scene/scene.blend")
    assert scene == digest(short / "snapshots/8/scene/scene.blend")
    assert digest(w08 / "exports/cat.glb") == desk.read(w08 / "exports/cat_spec.json")["sha256"]
    proof = desk.read(base / "d09-verification/asset-checks.json")
    assert proof["scene"] == scene and proof["glb"] == digest(w08 / "exports/cat.glb")
    assert proof["history"] == digest(w08 / "history/nox_v1.blend")
    validation = out / "validation"
    validation.mkdir(exist_ok=True, parents=True)

    def put(path, original):
        p = out / path
        p.parent.mkdir(exist_ok=True, parents=True)
        copyfile(original, p)
        if digest(original) != digest(p):
            raise IOError(path)

    for path in FILES:
        put(path, w08 / path)
    for i in range(8):
        name = f"view-{i:02d}.png"
        image = w08 / "previews" / name
        assert frames[name]["scene"] == scene
        assert digest(image) == frames[name]["png"] == replay[name]["png"]
        assert digest(w08 / "previews/inspect-256" / name) == frames[name]["preview"]
        assert pixels(image) == replay[name]["rgba"]
        assert digest(image) == digest(short / "snapshots/8/previews" / name)
        put("previews/" + name, image)
    for name, size in SIZES.items():
        info = desk.read(gallery / (name + ".json"))
        image = gallery / (name + ".png")
        assert info["scene"] == scene and info["png"] == digest(image) and info["size"] == size
        put(f"gallery/{name}.png", image)
    save(
        validation / "frames.json",
        dict(
            turntable=frames,
            verified_pixels=replay,
            gallery={k: desk.read(gallery / (k + ".json")) for k in SIZES},
        ),
    )
    save(validation / "asset-checks.json", proof)
    results = {}
    for name in RUNS:
        info = desk.read(reviews / (name + ".json"))
        assert info["delta"] == 0 and info["host_replay"] == info["host"]
        original = reviews / (name + "-official.csv")
        assert digest(original) == info["official"]["checks_sha256"]
        results[name] = info
        put("validation/" + original.name, original)
    faults = desk.read(base / "d09-verification/negative-checks.json")
    for name, record in faults.items():
        original = base / "d09-verification" / f"d09-{name}.csv"
        assert digest(original) == record["checks_sha256"]
        put("validation/" + original.name, original)
    save(validation / "negative-checks.json", faults)
    save(validation / "replay.json", results)
    cat = desk.read(long / "review/blender/08-scene.json")["result"]["cats"][ROOT]
    assert grade.no_clipping(cat)
    stats = grade.scale(cat, grade.case_for(desk.config_of(doc)))[1]
    stats.update(
        triangles=cat["triangles"],
        ground_m=cat["floor"],
        paw_offsets_m=dict(zip(grade.PAWS, grade.ground(cat)[1])),
        bones=len(cat["pose"]),
        support_objects=cat["support_objects"],
    )
    save(validation / "tool-index.json", dict(long=index_trace(long), short=index_trace(short)))
    signed = {}
    for i in range(5, 9):
        asset = desk.read(long / f"review/blender/{i:02d}-scene.json")["result"]["cats"][ROOT]
        evidence = grade.commission_evidence(asset, grade.case_for(desk.config_of(doc)), "cyber")
        assert all(evidence.values())
        channels = {}
        for role in ("body", "eye_l", "eye_r"):
            part = asset["roles"][role]
            channels[role] = {
                name: {
                    "metallic": mat["Metallic"],
                    "strength": mat["Emission Strength"],
                    "linear_rgb": mat["Emission Color"][:3],
                }
                for name, mat in zip(part["material_names"], part["materials"], strict=True)
            }
        assert grade.pbr_slots(asset)
        signed[f"W{i:02d}"] = dict(checks=evidence, channels=channels, independent_surfaces=True)
    save(validation / "materials.json", signed)
    metadata = dict(
        retention_auc=desk.read(long / "grade.json")["memory_diagnostics"]["retention_auc"],
        question="D09",
        builder=doc["runtime"]["git_revision"],
        image=doc["image"],
        scoring=doc["scoring_version"],
        geometry=stats,
        scores={k: v["official"]["points"] for k, v in results.items()},
        w08=compare_scores(reviews),
        identical_w07_prefix=True,
        identical_glb=digest(w08 / "exports/cat.glb") == digest(short / "snapshots/8/exports/cat.glb"),
        scene_sha256=scene,
        seals={f"W{i:02d}": digest(long / f"snapshots/{i}/scene/scene.blend") for i in range(1, 9)},
    )
    save(validation / "summary.json", metadata)
    saved = {}
    for folder in ("exports", "gallery", "history", "previews", "scene", "validation"):
        saved.update({folder + "/" + k: v for k, v in files_under(out / folder).items()})
    save(out / "manifest.json", saved)
    print(len(saved), "files", metadata["scores"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    collect(args.base.resolve(), args.out.resolve())
