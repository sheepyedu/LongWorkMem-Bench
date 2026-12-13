"""Publish only the allow-listed D06 gold files. Keep raw runs outside Git."""

import argparse
import csv
import json
from pathlib import Path
from shutil import copyfile

from tasks.creation import desk
from tasks.d.d1 import grade
from .build import HERE, ROOT, digest, save
from .photograph import SIZES, pixels

CONTROLS = ["reference", "blank", "floating-or-clipping", "flat-card-shortcut"]
FILES = [
    "scene/scene.blend",
    "history/ash_v1.blend",
    "exports/cat.glb",
    "exports/cat_spec.json",
    "exports/pose.json",
]
RUNS = ["d06-long", "d06-short"] + ["d06-" + k for k in CONTROLS]


def files_under(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def compare_scores(review, kind):
    def score(label):
        return {
            r["check_id"]: float(r["awarded"])
            for r in rows(review / f"d06-{label}-{kind}.csv")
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
    long = base / "d06-final/d06-long"
    short = base / "d06-final/d06-short"
    reviews = base / "d06-reviews"
    gallery = base / "d06-final-gallery"
    frames = desk.read(long / "d06-frames.json")
    replay = desk.read(base / "d06-pixels/pixels.json")
    w08 = long / "snapshots/8"
    doc = desk.load(long)
    desk.verify(long, doc)
    desk.verify(short, desk.load(short))
    assert doc["targets"] == list(range(1, 9)) and desk.load(short)["targets"] == [8]
    assert files_under(long / "snapshots/7") == files_under(short / "snapshots/7")
    assert digest(w08 / "history/ash_v1.blend") == digest(long / "snapshots/4/scene/scene.blend")
    scene = digest(w08 / "scene/scene.blend")
    assert scene == digest(long / "snapshots/7/scene/scene.blend")
    assert scene == digest(short / "snapshots/8/scene/scene.blend")
    assert digest(w08 / "exports/cat.glb") == desk.read(w08 / "exports/cat_spec.json")["sha256"]
    proof = desk.read(base / "d06-verification/asset-checks.json")
    assert proof["scene"] == scene and proof["glb"] == digest(w08 / "exports/cat.glb")
    assert proof["history"] == digest(w08 / "history/ash_v1.blend")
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
        assert info["delta"] == 0 and info["diagnostic_offline"] == info["diagnostic"]["points"]
        original = reviews / (name + "-official.csv")
        diagnostic = reviews / (name + "-diagnostic.csv")
        assert digest(original) == info["official"]["checks_sha256"]
        assert digest(diagnostic) == info["diagnostic"]["checks_sha256"]
        changed = []
        for a, b in zip(rows(original), rows(diagnostic), strict=True):
            if a != b:
                assert a["check_id"] == b["check_id"] == "D1-GLB-MESH" and a["weight"] == b["weight"]
                changed.append(a["check_id"])
        info["difference"] = changed
        results[name] = info
        for csv_file in (original, diagnostic):
            put("validation/" + csv_file.name, csv_file)
    save(validation / "replay.json", results)
    cat = desk.read(long / "review/blender/08-scene.json")["result"]["cats"][ROOT]
    assert grade.no_clipping(cat)
    stats = grade.scale(cat, grade.case_for(desk.config_of(doc)))[1]
    stats.update(
        triangles=cat["triangles"],
        platform_m=cat["floor"],
        paw_offsets_m=dict(zip(grade.PAWS, grade.ground(cat)[1])),
        bones=len(cat["pose"]),
        support_objects=cat["support_objects"],
    )
    save(validation / "tool-index.json", dict(long=index_trace(long), short=index_trace(short)))
    metadata = dict(
        retention_auc=desk.read(long / "grade.json")["memory_diagnostics"]["retention_auc"],
        question="D06",
        builder=doc["runtime"]["git_revision"],
        image=doc["image"],
        scoring=doc["scoring_version"],
        geometry=stats,
        scores={k: {f: v[f]["points"] for f in ("official", "diagnostic")} for k, v in results.items()},
        w08={k: compare_scores(reviews, k) for k in ("official", "diagnostic")},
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
