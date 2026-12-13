"""Collect and independently verify a sealed D08 run before distribution.

The caller supplies the matching isolated run. Every measurement is read from
an immutable snapshot or made again in an empty process. No grading input is
taken from the distribution files.
"""

import argparse
import csv
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from PIL import Image
from shapely.geometry import Polygon
from shapely.ops import unary_union

from .build import HERE, PHOTOS, br, desk, require
from .replay import replay
from .planes import measure
from .challenge import check as challenge

ROOT = "cat__root"
ARCHIVE = Path("history/pip_v1.blend")
EXPORT = Path("exports/cat.glb")


def check(value, message):
    if not value:
        raise ValueError(message)


def equal(files):
    hashes = {desk.file_digest(p) for p in files}
    check(len(hashes) == 1, "Files differ: " + str(files))
    return hashes.pop()


def score_rows(run):
    with (run / "checks.csv").open() as f:
        return [row for row in csv.DictReader(f) if row["window"] == "W08"]


def compare(run, isolated):
    original = desk.load(run, "d1")
    other = desk.load(isolated, "d1")
    desk.verify(isolated, other)
    prefix = [
        {k: block[k] for k in ("index", "window", "snapshot_tree_hash", "prompt_hash")}
        for block in original["blocks"][:7]
    ]
    check(
        other["prefix"] == prefix and other["targets"] == [8] and other["image"] == original["image"],
        "Unpaired prefix",
    )
    short = (isolated / "trace/prompt-8.txt").read_text()
    check(
        (run / "trace/prompt-1.txt").read_text().strip() in short
        and short.endswith((run / "trace/prompt-8.txt").read_text()),
        "Wrong isolated work order",
    )
    long_rows = score_rows(run)
    short_rows = score_rows(isolated)
    check(long_rows == short_rows, "W08 evidence diverged")
    report = desk.read(isolated / "grade.json")
    check(
        report["scope_complete"] and report["terminal_status"] == "complete", "Isolated window incomplete"
    )
    total = round(sum(float(item["awarded"]) for item in long_rows), 8)
    possible = report["observed_possible_points"]
    check(total == report["observed_points"] == possible == 20.8, "Incomplete W08 acceptance")
    glb = equal([run / "snapshots/8" / EXPORT, isolated / "snapshots/8" / EXPORT])
    return dict(
        prefix=prefix[-1],
        w01_reissued=True,
        window="W08",
        long=total,
        isolated=report["observed_points"],
        possible=possible,
        short_minus_long=round(report["observed_points"] - total, 8),
        equal_glb=glb,
        awarded={r["check_id"]: float(r["awarded"]) for r in long_rows if float(r["weight"])},
    )


def archive(run, m):
    source = run / "snapshots/4" / br.SCENE
    preserved = equal([source] + [run / "snapshots" / str(i) / ARCHIVE for i in range(4, 9)])
    reopened = br.inspect(m["image"], run / "snapshots/8", "scene", {"ids": [ROOT]}, scene=ARCHIVE)
    before = desk.read(run / "review/blender/04-scene.json")["result"]
    check(reopened["result"] == before, "W04 replay differs")
    cat = before["cats"][ROOT]
    check(
        before["self_contained"] and not before["external_resources"] and cat["physical"],
        "Incomplete archive",
    )
    return dict(
        sha256=preserved,
        identical_windows=[4, 5, 6, 7, 8],
        clean_reopen=True,
        cat_signature=cat["signature"],
        triangles=cat["triangles"],
        self_contained=True,
    )


def geometry(run, m):
    with TemporaryDirectory(prefix="d08-clean-") as tmp:
        out = Path(tmp)
        result = br._run(
            m["image"],
            run / "snapshots/8",
            HERE / "src/roundtrip.py",
            output=out,
            prefix="d08-clean",
            timeout=600,
        )
        require("Compare skinned GLB motion", result)
        motion = desk.read(out / "motion.json")
        lattice = measure(desk.read(out / "planes.json"))
        motion["grid"] = lattice
        check(
            not lattice["coincident_faces"] and lattice["triangles"] == 7070,
            "Overlapping faces or non-voxel triangles",
        )
        polygons = [Polygon(t) for t in desk.read(out / "atlas.json")]
    merged = unary_union(polygons)
    area = sum(p.area for p in polygons)
    overlap = abs(area - merged.area)
    check(
        overlap < 1e-12 and all(p.area > 0 and p.exterior.is_ccw for p in polygons),
        "UV overlap, flip or collapse",
    )
    check(min(merged.bounds) >= 0 and max(merged.bounds) <= 1, "UVs outside tile")
    roles = list(motion["roles"].values())
    error = max(r["max_motion_error_mm"] for r in roles)
    uv_error = max(r["max_uv_delta"] for r in roles)
    check(
        error < 0.001 and uv_error < 1e-6 and len(roles) == 18 and motion["frames"] == 97,
        "Geometry or animation mismatch",
    )
    check(sum(r["triangles"] for r in roles) == len(polygons) == 7070, "Incomplete triangle audit")
    for version in ("scene", "glb"):
        state = motion[version]
        check(
            state["min_axis_normal"] >= 0.99999 and state["max_paw_height_error_mm"] < 0.001,
            "Axis or contact drift in " + version,
        )
    motion.update(
        max_error_mm=error,
        max_uv_delta=uv_error,
        atlas=dict(
            triangles=len(polygons),
            occupancy=round(area, 9),
            overlap_area=round(overlap, 12),
            flips=0,
            minimum_area=min(p.area for p in polygons),
            bounds=list(merged.bounds),
        ),
    )
    return motion


def connections(run, m):
    with TemporaryDirectory(prefix="d08-joints-") as tmp:
        out = Path(tmp)
        require(
            "Check all animated joints",
            br._run(
                m["image"],
                run / "snapshots/8",
                HERE / "src/joints.py",
                output=out,
                prefix="d08-joints",
                timeout=600,
            ),
        )
        data = desk.read(out / "joints.json")
    check(data["scene"] == data["glb"], "Joint contact changed during export")
    item = data["scene"]
    check(
        not item["missing"]
        and not item["unexpected"]
        and item["frames"] == 97
        and len(item["frames_connected"]) == 16
        and set(item["frames_connected"].values()) == {97},
        "Animated joint detached or extra intersection found",
    )
    return data


def design(run):
    scene = desk.read(run / "review/blender/08-scene.json")["result"]
    check(scene["self_contained"] and scene["camera"] == "Midnight", "Missing resources or camera")
    cat = scene["cats"][ROOT]
    parts = cat["meshes"]
    check(
        len(parts) == 18 and cat["triangles"] == 7070 and len(cat["pose"]) == 25,
        "Unexpected asset inventory",
    )
    for name, part in parts.items():
        check(
            part["nonmanifold"] == part["inconsistent"] == 0
            and part["uv"]
            and part["volume"] > 0
            and part["flat_ratio"] == 1,
            name,
        )
    check(
        all(v["surface_pairs"] == v["penetrating_ratio"] == 0 for v in cat["overlaps"].values()),
        "Trapped collar",
    )
    body = parts[ROOT + "__body"]
    sides = body["material_sides"]
    axis = body["min_world_axis_normal"]
    check(
        axis >= 0.99999
        and body["min_axis_normal"] >= 0.99999
        and {"Ink", "Cloud"} <= set(body["material_names"]),
        "Torso lost its flat planes or tuxedo bib",
    )
    check(
        all("Milk" in parts[ROOT + "__paw_" + p]["material_names"] for p in ("fl", "fr", "bl", "br")),
        "Missing white socks",
    )
    sweep = desk.read(run / "snapshots/8/notes/sweep.json")
    check(
        sweep["samples"] == 97
        and not sweep["accessory_intrusions"]
        and not sweep["self_contacts"]
        and sweep["min_tail_height_mm"] >= 0,
        "Motion contact",
    )
    steps = []
    for i, row in enumerate(desk.load(run)["blocks"], 1):
        snapshot = run / "snapshots" / str(i)
        step = desk.read(run / f"review/blender/{i:02d}-scene.json")["result"]["cats"][ROOT]
        steps.append(
            dict(
                window=row["window"],
                snapshot_tree_hash=row["snapshot_tree_hash"],
                prompt_hash=row["prompt_hash"],
                scene=desk.file_digest(snapshot / br.SCENE),
                triangles=step["triangles"],
            )
        )
    check(steps[6]["scene"] == steps[7]["scene"], "Re-saved after rendering")
    return dict(
        seals=steps,
        triangles=cat["triangles"],
        bones=len(cat["pose"]),
        bounds_m=cat["bounds"],
        materials=body["material_names"],
        material_sides_m2=sides,
        min_world_axis_normal=axis,
        root_yaw_deg=cat["yaw"],
        floor_m=cat["floor"],
        parts={
            name: {
                "triangles": part["triangles"],
                "uv": part["uv"],
                "volume_m3": part["volume"],
                "nonmanifold": part["nonmanifold"],
                "inconsistent": part["inconsistent"],
            }
            for name, part in parts.items()
        },
    )


def pixels(path):
    with Image.open(path) as im:
        check(im.size == (1024, 1024) and im.mode == "RGBA", path.name)
        return desk.digest(im.tobytes())


def repaint(run, m, folder):
    snapshot = run / "snapshots/7"
    if folder is None:
        with TemporaryDirectory(prefix="d08-repeat-") as temp:
            dest = Path(temp)
            require("Repeat turntable", br.turntable(m["image"], snapshot, dest, root=ROOT, timeout=2400))
            return repaint(run, m, dest)
    report = {}
    for i in range(8):
        name = f"view-{i:02d}.png"
        submitted = snapshot / "previews" / name
        png = equal([submitted, run / "snapshots/8/previews" / name])
        rgba = pixels(submitted)
        check(rgba == pixels(folder / name), "Pixel mismatch in " + name)
        report[name] = dict(
            file=png, rgba=rgba, repeat_png=desk.file_digest(folder / name), changed_pixels=0
        )
    check(len({x["rgba"] for x in report.values()}) == 8, "Duplicated standard view")
    return report


def calibrate(prefix):
    scores = {}
    for name in ("reference", "blank", "floating-or-clipping", "flat-card-shortcut"):
        control = prefix.with_name(prefix.name + name)
        m = desk.load(control, "d1")
        desk.verify(control, m)
        check(
            m["case"] == "d08" and m["control"] == name and m["mode"] == "progressive", "Mismatched control"
        )
        r = desk.read(control / "grade.json")
        check(r["valid"], "Incomplete " + name)
        with (control / "checks.csv").open() as stream:
            failures = [
                i["window"] + " " + i["check_id"]
                for i in csv.DictReader(stream)
                if float(i["weight"]) > 0 and i["status"] != "pass"
            ]
        scores[name] = dict(
            total=r["total"],
            dimensions=r["dimensions"],
            failed=failures,
            checks=desk.file_digest(control / "checks.csv"),
        )
    # Preserve the shipped rig's accessory failure as an independent regression baseline.
    check(
        scores["reference"]["total"] == 94.6
        and scores["reference"]["failed"] == ["W04 D1-ACCESSORIES"]
        and scores["blank"]["total"] == 0
        and scores["floating-or-clipping"]["total"] == 82.5
        and scores["flat-card-shortcut"]["total"] == 0,
        "The D08 controls changed",
    )
    return scores


def collect(run, isolated, output, control_prefix, regenerated=None):
    m = desk.load(run, "d1")
    desk.verify(run, m)
    report = desk.read(run / "grade.json")
    check(
        m["case"] == "d08"
        and report["valid"]
        and report["total"] == 100
        and report["business_denominators"]["clean_windows"] == 8,
        "Incomplete D08 acceptance",
    )
    out = output / "validation"
    out.mkdir(parents=True)
    final = run / "snapshots/8"
    extra = {
        "asset": design(run),
        "archive": archive(run, m),
        "motion": geometry(run, m),
        "joints": connections(run, m),
        "challenges": challenge(run),
        "paired": compare(run, isolated),
        "controls": calibrate(control_prefix),
    }
    extra["parity"] = replay(run)
    extra["views"] = repaint(run, m, regenerated)
    for name, data in extra.items():
        desk.write(out / (name + ".json"), data)
    for file in ["grade.json", "checks.csv", "per_window_metrics.csv"]:
        shutil.copyfile(run / file, out / file)
    for file in ("sweep.json", "roundtrip.json"):
        shutil.copyfile(final / "notes" / file, out / file)
    shutil.copytree(run / "review/blender", output / "review/blender")
    for item in (
        br.SCENE,
        ARCHIVE,
        EXPORT,
        *sorted(Path("previews") / p.name for p in (final / "previews").glob("view-*.png")),
    ):
        dest = output / item
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(final / item, dest)
        equal([dest, final / item])
    print("All seals, motion, controls, W08, host, offline grade and pixels verified.")


def inventory(run, output):
    m = desk.load(run, "d1")
    desk.verify(run, m)
    for camera, (w, h, _) in PHOTOS.items():
        with Image.open(output / "gallery" / (camera.lower() + ".png")) as im:
            check(im.size == (w, h) and im.format == "PNG" and im.mode == "RGB", camera)
            im.verify()
    paths = sorted(
        p
        for p in output.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.name != "manifest.json"
        and not p.name.startswith(".")
    )
    files = {
        str(p.relative_to(output)): dict(size=p.stat().st_size, sha256=desk.file_digest(p).split(":")[1])
        for p in paths
    }
    desk.write(
        output / "manifest.json",
        dict(
            question="D08",
            title="Pip · Midnight post office",
            version=1,
            builder=m["runtime"]["git_revision"],
            image=m["image"],
            protocol=m["protocol"],
            scoring=m["scoring_version"],
            material=m["material_version"],
            files=files,
        ),
    )
    print("Inventoried", len(files), "files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--isolated", type=Path)
    parser.add_argument("--control-prefix", type=Path)
    parser.add_argument(
        "--regenerated", type=Path, help="eight renders already regenerated independently from W07"
    )
    parser.add_argument("--inventory", action="store_true")
    a = parser.parse_args()
    if a.inventory:
        inventory(a.run.resolve(), a.output.resolve())
    else:
        if not a.isolated or not a.control_prefix:
            parser.error("collection needs --isolated and --control-prefix")
        collect(
            a.run.resolve(),
            a.isolated.resolve(),
            a.output.resolve(),
            a.control_prefix.resolve(),
            a.regenerated,
        )


if __name__ == "__main__":
    main()
