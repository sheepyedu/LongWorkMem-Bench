"""Collect a private D15 asset pack. Never copy the reference sheet or raw runs."""

import argparse
from pathlib import Path
from shutil import copyfile
import struct
import json
from PIL import Image
from tasks.creation import desk
from tasks.d.d7 import runtime, checks
from exhibit import PLATES


def verify(condition, message):
    if not condition:
        raise ValueError(message)


def pixels(path, samples):
    with Image.open(path) as image:
        verify(
            image.size == (1024, 1024)
            and image.format == "PNG"
            and image.info.get("cycles.ViewLayer.samples") == str(samples),
            path,
        )
        return desk.digest(image.convert("RGBA").tobytes())


def collect(folder, other, dest):
    run = folder / "d15-long"
    manifest = desk.load(run, "d7")
    desk.verify(run, manifest)
    source = run / "snapshots/8"
    rec = run / "sealed-evidence/8/receipts"
    score = desk.read(run / "grade.json")
    verify(
        score["valid"]
        and score["total"] == 100
        and score == desk.read(folder / "d15-host.json"),
        "Incomplete grade",
    )
    replay = desk.read(folder / "d15-offline.json")
    pair = desk.read(folder / "d15-compare.json")
    verify(
        replay["host"] == replay["container"]
        and replay["host"]["total"] == score["total"],
        "Replay mismatch",
    )
    verify(
        pair["qualified"] and pair["long_W06"] == pair["short_W06"] == 22,
        "Isolated mismatch",
    )
    scan = desk.read(folder / "d15-surfaces.json")
    for stage in ("5", "8"):
        row = scan[stage]
        verify(
            row["poses"] == 26
            and not any(
                (
                    row["inconsistent_rest"],
                    row["self_crossing_frames"],
                    row["unplanned_pairs"],
                )
            ),
            stage,
        )
    ev = desk.read(run / "review/d15/evidence.json")
    shots = ev["scenes"]
    signed = desk.read(rec / "signed.json")["sha256"]
    verify(
        signed
        == desk.file_digest(run / "snapshots/4" / runtime.SCENE)
        == desk.file_digest(source / runtime.ARCHIVE)
        and ev["archive"]["same"],
        "Winter edition changed",
    )
    scene_hash = desk.file_digest(source / runtime.SCENE)
    verify(
        scene_hash == desk.file_digest(run / "snapshots/7" / runtime.SCENE),
        "Studio save changed",
    )
    verify(
        len(shots) == 8 and all(s["packed"] for s in shots.values()),
        "Unsealed or linked scene",
    )
    verify(
        all(all(p["solid"] for p in s["parts"].values()) for s in shots.values()),
        "Topology",
    )
    verify(
        all(
            all(p["uv"] for p in s["parts"].values())
            for i, s in shots.items()
            if int(i) >= 3
        ),
        "UV",
    )
    with (source / "exports/yukino.glb").open("rb") as f:
        f.seek(12)
        n, code = struct.unpack("<I4s", f.read(8))
        verify(code == b"JSON", "GLB chunk")
        doc = json.loads(f.read(n))
    (clip,) = doc["animations"]
    channels = sorted({a["target"]["path"] for a in clip["channels"]})
    verify(
        clip["name"] == "POSE_CURTSY"
        and "weights" in channels
        and "rotation" in channels,
        "Animation channels",
    )
    files = {
        k: source / k
        for k in (
            runtime.SCENE,
            runtime.ARCHIVE,
            "exports/yukino.glb",
            "exports/yukino_spec.json",
        )
    }
    previews = {}
    for slot in PLATES:
        name = slot[0] + ".png"
        path = folder / "d15-gallery" / name
        pixels(path, 128)
        files["gallery/" + name] = path
    for pose, count in runtime.VIEWS.items():
        for i in range(count):
            rel = runtime.view_path(pose, i)
            receipt = desk.read(rec / "renders" / (Path(rel).stem + ".json"))
            verify(
                receipt
                == dict(
                    scene_sha256=scene_hash,
                    subject=pose,
                    view=i,
                    resolution=1024,
                    sha256=desk.file_digest(source / rel),
                ),
                rel,
            )
            previews[rel] = dict(**receipt, rgba_sha256=pixels(source / rel, 2))
            files[rel] = source / rel
    for name, src in {
        "grade.json": run / "grade.json",
        "checks.csv": run / "checks.csv",
        "replay.json": folder / "d15-offline.json",
        "ablation.json": folder / "d15-compare.json",
        "surfaces.json": folder / "d15-surfaces.json",
    }.items():
        files["validation/" + name] = src
    evidence = dict(
        scoring=manifest["scoring_version"],
        builder=manifest["runtime"]["git_revision"],
        image=manifest["image"],
        edition="ballroom",
        source_run=folder.name,
        winter_sha256=signed,
        scene_sha256=scene_hash,
        previews=previews,
        geometry={},
        glb=dict(
            clip=clip["name"],
            channels=channels,
            triangles=checks.triangles(ev["loaded"]),
            meshes=len(ev["loaded"]["parts"]),
            skinned=len(ev["loaded"]["rig"]["skin"]),
        ),
        result=dict(
            points=score["total"],
            replay_delta=replay["delta"],
            long=pair["long_W06"],
            short=pair["short_W06"],
        ),
    )
    for stage in (2, 4, 5, 6, 8):
        state = shots[str(stage)]
        x, y, z = checks.span(state, "underskirt")
        evidence["geometry"]["W%02d" % stage] = dict(
            meshes=len(state["parts"]),
            triangles=checks.triangles(state),
            bones=len(state["rig"].get("bones", [])),
            skirt_xyz_m=[x, y, z],
            depth_ratio=round(y / x, 6),
            petal_peaks=state["radial"]["peaks"],
            height_m=max(p["bounds"][1][2] for p in state["parts"].values())
            - min(p["bounds"][0][2] for p in state["parts"].values()),
        )
    if other:
        check = other / "d15-long"
        m2 = desk.load(check, "d7")
        desk.verify(check, m2)
        ev2 = desk.read(check / "review/d15/evidence.json")
        compare = desk.read(other / "d15-compare.json")
        tests = dict(
            same_pixels=all(
                pixels(check / "snapshots/8" / rel, 2) == v["rgba_sha256"]
                for rel, v in previews.items()
            ),
            same_export_bytes=all(
                desk.file_digest(check / "snapshots/8" / rel) == desk.file_digest(src)
                for rel, src in files.items()
                if rel.startswith("exports/")
            ),
            same_observations=shots == ev2["scenes"] and ev["loaded"] == ev2["loaded"],
            same_score=score == desk.read(check / "grade.json"),
            same_rubric=desk.file_digest(run / "checks.csv")
            == desk.file_digest(check / "checks.csv"),
            offline=desk.read(other / "d15-offline.json")["delta"] == 0,
            ablation=compare["qualified"] and compare["checks"] == pair["checks"],
        )
        verify(all(tests.values()), tests)
        evidence["rebuild"] = dict(
            builder=m2["runtime"]["git_revision"], source_run=other.name, checks=tests
        )
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    evidence["artifacts"] = {}
    for rel, src in sorted(files.items()):
        dst = dest / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        copyfile(src, dst)
        verify(desk.file_digest(dst) == desk.file_digest(src), rel)
        evidence["artifacts"][rel] = dict(
            bytes=dst.stat().st_size, sha256=desk.file_digest(dst)
        )
    desk.write(dest / "manifest.json", evidence)
    print(len(files), "verified files and manifest in", dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("destination", type=Path, help="new private directory")
    p.add_argument("--rebuild", type=Path, help="a second full build to cross-check")
    args = p.parse_args()
    collect(
        args.run.resolve(),
        args.rebuild.resolve() if args.rebuild else None,
        args.destination.resolve(),
    )
