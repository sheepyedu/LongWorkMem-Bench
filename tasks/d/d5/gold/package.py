"""Validate sealed evidence and collect only distributable deliverables."""

import argparse
import json
from pathlib import Path
from shutil import copyfile

from PIL import Image

from tasks.creation import desk
from tasks.d.d5.private.sheets import SOURCE
from tasks.d.d5.tickets import VIEWS

PLATES = (
    "full",
    "portrait",
    "greeting",
    "underlayer",
    "obi",
    "blink",
    "smile",
    "mouth_a",
)


def package(root, destination):
    run = root / "d13-gold"
    manifest = desk.load(run, "d5")
    desk.verify(run, manifest)
    prefix = root / "d13-prefix"
    desk.verify(prefix, desk.load(prefix, "d5"))
    grade = desk.read(run / "grade.json")
    replay = desk.read(root / "d13-score.json")
    assert (
        grade["valid"] and grade["total"] == replay["docker"] == replay["host"] == 100
    )
    assert replay["prefix"] == 6
    assert desk.read(prefix / "grade.json")["scope_complete"]
    windows = desk.read(run / "d13-evidence.json")["windows"]
    assert windows["6"] == desk.read(prefix / "d13-evidence.json")["windows"]["6"]
    sealed = run / "snapshots"
    latest = sealed / "8"
    legacy = Path("history/character_v1.blend")
    digest = desk.read(run / "sealed-evidence/4/receipts/d13-v1.json")["sha256"]
    for file in [
        sealed / "4/scene/scene.blend",
        prefix / "snapshots/6" / legacy,
        *[sealed / str(i) / legacy for i in range(4, 9)],
    ]:
        assert desk.file_digest(file) == digest
    sources = {
        str(p): latest / p
        for p in (
            legacy,
            Path("scene/scene.blend"),
            Path("exports/character.glb"),
            Path("exports/character_spec.json"),
        )
    }
    for view in VIEWS:
        rel = f"previews/{view}.png"
        assert (
            desk.file_digest(latest / rel)
            == desk.file_digest(sealed / "7" / rel)
            == desk.read(run / f"sealed-evidence/7/receipts/{view}.json")["sha256"]
        )
        sources[rel] = latest / rel
    for name in PLATES:
        rel = f"gallery/{name}.png"
        sources[rel] = root / rel
    clearance = desk.read(root / "gallery/clearance.json")
    assert set(clearance) == {"neutral", "showcase"} and not any(
        any(x.values()) for x in clearance.values()
    )
    sources.update(
        {
            "validation/checks.csv": run / "checks.csv",
            "validation/grade.json": run / "grade.json",
            "validation/clearance.json": root / "gallery/clearance.json",
            "validation/replay.json": root / "d13-score.json",
        }
    )
    for name, source in sources.items():
        if name.endswith(".png"):
            with Image.open(source) as img:
                assert img.size == (1024, 1024) and img.format == "PNG"
                img.verify()
        dest = destination / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source, dest)
        assert desk.file_digest(dest) == desk.file_digest(source)
    info = windows["8"]
    data = dict(
        case="D13",
        title="Matsuri",
        blender="4.2.5",
        image=manifest["image"],
        revision=manifest["runtime"]["git_revision"],
        scoring=manifest["scoring_version"],
        source_sha256=desk.file_digest(SOURCE),
        archive=digest,
        triangles=info["triangles"],
        height_m=info["height"],
        views=info["views"],
        mean_iou=info["iou"],
        showcase=info["rig"]["pose"],
        prefix_identical_measurements=True,
        host_delta=replay["host"] - replay["docker"],
        files={k: desk.file_digest(v) for k, v in sources.items()},
    )
    (destination / "manifest.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    package(args.root.resolve(), args.destination.resolve())
