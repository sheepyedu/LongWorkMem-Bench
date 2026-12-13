"""Non-destructive Cycles plates and surface inspection on sealed copies."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
from tasks.creation import desk
from tasks.d.d7 import runtime
from build import process

# Same six orthographic compositions as the desk. Additional studies use a portrait lens.
elevation = math.degrees(math.atan2(0.18, 3))
PLATES = [
    ("neutral-00", 0, elevation, 0.8, 1.88),
    ("neutral-01", 180, elevation, 0.8, 1.88),
    ("neutral-02", 90, elevation, 0.8, 1.88),
    ("neutral-03", 180, elevation, 1.035, 0.68),
    ("POSE_CURTSY-00", 0, elevation, 0.8, 1.88),
    ("POSE_CURTSY-01", 40, elevation, 0.8, 1.88),
    ("winter-front", 0, 4, 0.80, 1.80),
    ("winter-back", 180, 4, 0.80, 1.80),
    ("portrait", 19, 2.8, 1.315, 0.65),
]


def surfaces(root, manifest):
    # These are sewn junctions or attachments. Keep the unfiltered material and contact
    # lists alongside the run so a reviewer can distinguish these from cloth crossings.
    seams = {
        "back_bow + bodice",
        "body + head",
        "cape + neck_bell",
        "hair + hair_bow",
        "hair + head",
        "hair + tiara",
    }
    for side in "lr":
        seams.update(
            {
                f"ankle_bell_{side} + shoe_{side}",
                f"body + shoe_{side}",
                f"eye_{side} + head",
                f"hair + hair_bun_{side}",
                f"hair_bun_{side} + head",
            }
        )
    seams.update(f"overskirt + snowflake_{n}" for n in range(1, 6))
    results = {}
    for window in (5, 8):
        out = root / f"d15-contacts-W{window:02d}"
        out.mkdir(exist_ok=True)
        process(
            manifest["image"],
            root / "d15-long/snapshots" / str(window),
            "clearance.py",
            dict(frames=list(range(1, 26))),
            output=out,
        )
        data = desk.read(out / "d15-clearance.json")
        if [s["frame"] for s in data] != list(range(26)):
            raise ValueError("Incomplete pose sweep")
        contacts = {k for s in data for k in s["contacts"]}
        extras = contacts - seams
        for s in data:
            for pair, e in s["contacts"].items():
                if pair.startswith("overskirt + snowflake") and e[4] != ["Vermeil"]:
                    extras.add(pair)
        results[str(window)] = dict(
            poses=len(data),
            detected_pairs=sorted(contacts),
            unplanned_pairs=sorted(extras),
            self_crossing_frames=[s["frame"] for s in data if s["panel_crossings"]],
            inconsistent_rest=data[0]["inconsistent"],
            sole_range_mm=[
                fn(q for s in data for q in s["soles_mm"].values()) for fn in (min, max)
            ],
        )
    desk.write(root / "d15-surfaces.json", results)
    for r in results.values():
        if r["unplanned_pairs"] or r["self_crossing_frames"] or r["inconsistent_rest"]:
            raise RuntimeError("See the material and triangle contact lists")
    print("Checked both outfits at rest and on 25 animation frames.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--jobs", type=int, default=3, help="Four Blender threads per process"
    )
    parser.add_argument("--only", choices=("gallery", "surfaces"))
    args = parser.parse_args()
    root = args.root.resolve()
    run = root / "d15-long"
    manifest = desk.load(run, "d7")
    desk.verify(run, manifest)
    if manifest["sealed"] != 8:
        raise ValueError("Complete W08 before rendering")
    out = root / "d15-gallery"
    out.mkdir(exist_ok=True)

    def plate(view):
        name = view[0]
        work = run / "snapshots/8"
        job = dict(
            pose=name.startswith("POSE_CURTSY"), views=[view], samples=128, size=1024
        )
        winter = name.startswith("winter-")
        log = process(
            manifest["image"],
            work,
            "gallery.py",
            job,
            scene=runtime.ARCHIVE if winter else runtime.SCENE,
            output=out,
        )
        desk.write_text(root / f"d15-render-{name}.log", log)
        print(name, desk.file_digest(out / (name + ".png")), flush=True)

    if args.only != "gallery":
        surfaces(root, manifest)
    if args.only != "surfaces":
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(plate, PLATES))


if __name__ == "__main__":
    main()
