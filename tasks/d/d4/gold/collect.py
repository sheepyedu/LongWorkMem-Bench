"""Verify sealed runs and copy only the D12 deliverables and compact public evidence."""

import argparse
import csv
import json
from pathlib import Path
import shutil

from PIL import Image

from tasks.creation import desk
from tasks.d.d4 import checks, runtime, witness
from .build import HERE, digest, save
from .photograph import PRINTS

READ = desk.read
FIGS = [f"FIG-{i:02d}" for i in range(1, 7)]
FOLDERS = ("scene", "history", "exports", "gallery", "previews", "validation")


def index(folder, m):
    events = []
    with (folder / "trace/mcp.jsonl").open("rb") as log:
        for line in log:
            e = json.loads(line)
            meta = {k: e[k] for k in ("seq", "index", "tool", "window", "elapsed_ms")}
            args = e["args"]
            public = {
                k: args[k]
                for k in ("open_existing", "subject", "view", "resolution", "root")
                if k in args
            }
            if "code" in args:
                public["code_hash"] = desk.digest(args["code"].encode())
            events.append(dict(**meta, args=public, record_hash=desk.digest(line)))
    blocks = [
        {
            k: b[k]
            for k in (
                "window",
                "first_tool",
                "last_tool",
                "prompt_hash",
                "snapshot_tree_hash",
                "evidence_tree_hash",
            )
        }
        for b in m["blocks"]
    ]
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    return dict(windows=blocks, events=events)


def inspect(scenes):
    stages = {}
    for window, scene in scenes.items():
        figs = scene["figures"]
        meshes = [p for f in figs.values() for p in f["parts"].values()]
        assert all(
            p["uv"] and p["visible"] and p["solid"] and not p["nonmanifold"] and not p["inconsistent"]
            for p in meshes
        )
        if int(window) >= 3:
            assert checks.shared(scene, chase=int(window) >= 5)
        stages[f"W{int(window):02d}"] = dict(
            master=scene["master"],
            rigged=sum(bool(f.get("rig")) for f in figs.values()),
            mesh_count=len(meshes),
            figures={
                name: dict(
                    triangles=sum(p["triangles"] for p in f["parts"].values()),
                    height_mm=round(
                        1000 * max(p["bounds"][1][2] for role, p in f["parts"].items() if role != "case"),
                        4,
                    ),
                    base_bounds=f["parts"]["base"]["bounds"],
                    body_head_id=checks.assigned(f),
                    ring="ring" in f["parts"],
                    yaw=(f.get("rig") or {}).get("yaw"),
                    contacts=f["contacts"],
                    finish=checks.finishes(f)[0],
                )
                for name, f in figs.items()
            },
        )
    return stages


def collect(run, dest):
    long = run / "d12-final/d12-long"
    short = run / "d12-final/d12-short"
    matrix = run / "d12-matrix"
    latest = long / "snapshots/10"
    validation = dest / "validation"
    for name in FOLDERS:
        (dest / name).mkdir(exist_ok=True, parents=True)

    def copy(src, relative):
        path = dest / relative
        shutil.copyfile(src, path)
        assert digest(src) == digest(path)

    manifests = {}
    for folder in (long, short):
        m = desk.load(folder, "d4")
        desk.verify(folder, m)
        assert m["status"] == "complete" and m["runtime"]["harness"] == "gold"
        assert READ(folder / "grade.json")["scope_complete"]
        manifests[folder] = m
    m = manifests[long]
    grade = READ(long / "grade.json")
    assert grade["valid"] and grade["total"] == 100 and m["targets"] == list(range(1, 11))
    assert manifests[short]["targets"] == [8]
    evidence = READ(long / "review/d12/evidence.json")
    comparison = READ(run / "d12-compare.json")
    assert comparison["prefix"]["snapshot_tree_hash"] == m["blocks"][6]["snapshot_tree_hash"]
    assert comparison["long_W08"] == comparison["short_W08"] == comparison["max"] == 30
    assert READ(short / "review/d12/evidence.json")["scenes"]["8"] == evidence["scenes"]["8"]
    signed = READ(long / "receipts/signed.json")["sha256"]
    assert evidence["archive"]["same"] and set(evidence["archive"]["hashes"]) == {signed}
    for i in range(4, 11):
        assert desk.file_digest(long / f"snapshots/{i}" / runtime.ARCHIVE) == signed
    assert signed == desk.file_digest(long / "snapshots/4" / runtime.SCENE)
    for rel in (
        runtime.SCENE,
        runtime.ARCHIVE,
        "exports/catalog.json",
        *[f"exports/{f}.glb" for f in FIGS],
    ):
        copy(latest / rel, rel)
    copy(long / "snapshots/7" / runtime.SCENE, "history/promotion.blend")
    for name in ("fit.json", "reimport.json"):
        copy(latest / "notes" / name, "validation/" + name)

    signed_frames = READ(run / "d12-pixels/pixels.json")
    for subject, n in runtime.VIEWS.items():
        for view in range(n):
            path = Path(runtime.view_path(subject, view))
            proof = signed_frames[path.stem]
            assert proof["signed"]["scene"] == desk.file_digest(latest / runtime.SCENE)
            assert proof["signed"]["sha256"] == desk.file_digest(latest / path)
            repeat = run / "d12-pixels" / path.name
            assert proof["replayed"] == desk.file_digest(repeat)
            assert (
                witness.pixels(latest / path) == witness.pixels(repeat) == proof["rgba"] and proof["rgba"]
            )
            copy(latest / path, path)
    photos = {}
    for key, (w, width, height, samples) in PRINTS.items():
        path = run / "d12-gallery" / (key + ".png")
        info = READ(path.with_suffix(".json"))
        assert info == dict(
            window=w,
            width=width,
            height=height,
            samples=samples,
            scene=digest(long / f"snapshots/{w}" / runtime.SCENE),
            sha256=digest(path),
        )
        photos[key] = info
        copy(path, "gallery/" + path.name)
    exhibit = run / "d12-exhibit"
    reopened = READ(exhibit / "exhibit.json")
    assert reopened["scene"] == photos["shop"]["scene"]
    assert reopened["sha256"] == digest(exhibit / "petit_four.blend")
    assert reopened["reopened"] == digest(exhibit / "reopened.png")
    with Image.open(exhibit / "reopened.png") as new, Image.open(run / "d12-gallery/shop.png") as old:
        assert new.size == old.size
        assert new.convert("RGBA").tobytes() == old.convert("RGBA").tobytes()
        reopened["rgba"] = desk.digest(new.convert("RGBA").tobytes())
    copy(exhibit / "petit_four.blend", "gallery/petit_four.blend")
    save(validation / "frames.json", dict(delivery=signed_frames, gallery=photos, exhibit=reopened))

    controls = READ(matrix / "d12-scores.json")
    replays = {}
    for key in ("long", "short", *controls):
        folder = long if key == "long" else short if key == "short" else matrix / ("d12-" + key)
        copy(folder / "checks.csv", "validation/d12-" + key + ".csv")
        if key == "short":
            continue
        result = READ(run / f"d12-replays/d12-{key}.json")
        assert result["host"] == result["container"] and result["delta"] == 0
        assert result["host"]["checks"] == desk.file_digest(folder / "checks.csv")
        assert result["host"]["total"] == (grade if key == "long" else controls[key])["total"]
        replays[key] = result
    save(validation / "replay.json", replays)
    save(validation / "compare.json", comparison)
    save(validation / "stages.json", inspect(evidence["scenes"]))
    save(
        validation / "tool-index.json", {f.name: index(f, manifest) for f, manifest in manifests.items()}
    )
    with (long / "checks.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert all(r["status"] == "pass" for r in rows)
    save(
        validation / "summary.json",
        dict(
            edition="Petit Four",
            builder=m["runtime"]["git_revision"],
            image=m["image"],
            material_version=m["material_version"],
            scoring_version=m["scoring_version"],
            seed=m["seed"],
            windows=m["targets"],
            total=grade["total"],
            dimensions=grade["dimensions"],
            memory=grade["memory_diagnostics"],
            passed=len(rows),
            weighted=sum(float(r["weight"]) > 0 for r in rows),
            archive=signed,
            controls=controls,
            host_container_delta=replays["long"]["delta"],
            isolated_turn=dict(
                window=8, long=comparison["long_W08"], short=comparison["short_W08"], same_evidence=True
            ),
            identical_rgba=len(signed_frames),
        ),
    )
    files = {
        p.relative_to(dest).as_posix(): digest(p)
        for d in FOLDERS
        for p in sorted((dest / d).glob("*"))
        if p.is_file()
    }
    save(dest / "manifest.json", files)
    print(f"{len(files)} files, {len(rows)} passing checks, {grade['total']}/100")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    collect(args.run.resolve(), args.out.resolve())
