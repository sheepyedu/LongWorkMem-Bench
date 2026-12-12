"""Collect signed files and compact validation records from an independent rebuild."""

import argparse
import csv
from pathlib import Path
from shutil import copyfile

from tasks.creation import desk

CONTROLS = ("reference", "blank", "floating-or-clipping", "flat-card-shortcut")


def windows(path):
    with path.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    return {
        w: dict(
            awarded=round(sum(float(r["awarded"]) for r in rows if r["window"] == w), 3),
            possible=round(sum(float(r["weight"]) for r in rows if r["window"] == w), 3),
        )
        for w in sorted({r["window"] for r in rows})
    }


def collect(root, dest):
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("Select an empty output directory")
    full = root / "d09-final"
    m = desk.load(full, "d1")
    desk.verify(full, m)
    last = full / "snapshots/8"
    assert m["sealed"] == 8 and m["case"] == "d09"
    checks = dest / "validation"
    for path in [
        checks,
        dest / "scene",
        dest / "exports",
        dest / "previews",
        dest / "prints",
        dest / "motion",
    ]:
        path.mkdir(parents=True, exist_ok=True)
    for name in (
        "scene/scene.blend",
        "exports/cat.glb",
        *(f"previews/view-{i:02}.png" for i in range(8)),
    ):
        copyfile(last / name, dest / name)
        if not name.startswith("exports"):
            assert desk.file_digest(last / name) == desk.file_digest(full / "snapshots/7" / name)
    for plate in (root / "prints").glob("*.png"):
        copyfile(plate, dest / "prints" / plate.name)
    assert len(list((dest / "prints").glob("*.png"))) == 9
    copyfile(full / "grade.json", checks / "original.json")
    copyfile(full / "checks.csv", checks / "original.csv")
    copyfile(root / "motion/perimeter.webp", dest / "motion/perimeter.webp")
    copyfile(root / "continuity.json", checks / "continuity.json")
    copyfile(full / "tools.csv", checks / "tools.csv")
    negative = desk.read(root / "negatives.json")
    assert negative["glb"] == desk.file_digest(dest / "exports/cat.glb")
    desk.write(checks / "negatives.json", negative)
    copyfile(last / "notes/roundtrip.json", checks / "fit.json")
    for k in ("final", *CONTROLS):
        data = desk.read(root / f"r-{k}/replay.json")
        run = full if k == "final" else root / f"d09-control-{k}"
        desk.verify(run, desk.load(run, "d1"))
        assert data["manifest"] == desk.file_digest(run / "manifest.json")
        assert data["host"] == data["offline"]
        assert data["host"]["checks"] == desk.file_digest(run / "checks.csv")
        assert data["host"]["total"] == desk.read(run / "grade.json")["total"]
        desk.write(checks / f"{k}.json", data)
    isolated = {}
    for index in (6, 8):
        run = root / f"d09-isolated-{index}"
        partial = desk.load(run, "d1")
        desk.verify(run, partial)
        assert (
            partial["prefix"][-1]["snapshot_tree_hash"] == m["blocks"][index - 2]["snapshot_tree_hash"]
        )
        grade = desk.read(run / "grade.json")
        assert grade["scope_complete"]
        receipt = "notes/motion.json" if index == 6 else "exports/cat.glb"
        signature = desk.file_digest(run / f"snapshots/{index}" / receipt)
        assert signature == desk.file_digest(full / f"snapshots/{index}" / receipt)
        isolated["W%02d" % index] = dict(
            awarded=grade["observed_points"],
            possible=grade["observed_possible_points"],
            verified_file=receipt,
            sha256=signature,
            prefix=partial["prefix"][-1]["snapshot_tree_hash"],
        )
    summary = dict(
        question="D09",
        title="Nocturne 09",
        source=m["runtime"]["git_revision"],
        image=m["image"],
        protocol=m["material_version"],
        scoring=m["scoring_version"],
        windows=windows(checks / "original.csv"),
        isolated=isolated,
        seals=[
            {k: r[k] for k in ["window", "snapshot_tree_hash", "prompt_hash", "first_tool", "last_tool"]}
            for r in m["blocks"]
        ],
    )
    desk.write(checks / "windows.json", summary)
    files = [f for f in dest.rglob("*") if f.is_file()]
    desk.write_text(
        dest / "SHA256SUMS",
        "".join(f"{desk.file_digest(f)[7:]}  {f.relative_to(dest).as_posix()}\n" for f in sorted(files)),
    )
    print(f"Collected {len(files)} signed artifacts from {m['sealed']} windows.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("destination", type=Path)
    args = ap.parse_args()
    collect(args.root, args.destination)
