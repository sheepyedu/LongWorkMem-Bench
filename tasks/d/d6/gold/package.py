"""Collect one verified build in a fresh folder or check an existing package."""

from pathlib import Path
from shutil import copyfile
import argparse
import csv
import json

from tasks.creation import desk
from tasks.d.d6 import references, runtime
from tasks.d.d6.witness import pixels
from .photographs import PLATES
from .verify import require

HERE = Path(__file__).resolve().parent
SOURCES = ("atelier.py", "build.py", "photographs.py", "verify.py", "package.py")
PRODUCTS = (runtime.SCENE, runtime.ARCHIVE, "exports/kiki.glb", "exports/kiki_spec.json")
PROOFS = tuple(runtime.view_path(k, i) for k, n in runtime.VIEWS.items() for i in range(n))
ART = tuple("showcase/" + key + ".png" for key in PLATES)
REPORTS = ("grade.json", "checks.csv", "compare.json", "replay.json", "validation.json", "clearance.json")
PAYLOAD = (*SOURCES, *PRODUCTS, *PROOFS, *ART, *("scores/" + k for k in REPORTS))


def inventory(path):
    return {
        key: dict(bytes=(path / key).stat().st_size, sha256=desk.file_digest(path / key)) for key in PAYLOAD
    }


def check(folder):
    manifest = desk.read(folder / "manifest.json")
    require(manifest["files"] == inventory(folder), "Package checksum mismatch")
    reports = folder / "scores"
    score = desk.read(reports / "grade.json")
    replay = desk.read(reports / "replay.json")
    comparison = desk.read(reports / "compare.json")
    facts = desk.read(reports / "validation.json")
    audit = desk.read(reports / "clearance.json")
    spec = desk.read(folder / "exports/kiki_spec.json")
    require(score["valid"] and score["total"] == replay["host"]["total"] == 100, "Full score")
    require(replay["host"] == replay["container"] and replay["delta"] == 0, "Replay mismatch")
    require(desk.file_digest(reports / "checks.csv") == replay["host"]["checks"], "Check table")
    with (reports / "checks.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    require(len(rows) == 21 and all(r["status"] == "pass" for r in rows), "Scoring rows")
    require(sum(float(r["awarded"]) for r in rows) == score["total"], "Points")
    require(
        comparison["short_W06"] == comparison["long_W06"] == 20 and comparison["memory_drop"] == 0, "W06"
    )
    require(
        comparison["prefix"]["snapshot_tree_hash"] == manifest["seals"]["W05"]["snapshot_tree_hash"], "W05"
    )
    require(not audit["contacts"] and len(audit["samples"]) == 97, "Clearance")
    require(
        facts["character_meshes"] == len(spec["character_meshes"]) == facts["imported_meshes"], "Mesh count"
    )
    require(facts["bones"] == len(spec["bones"]) == facts["imported_bones"], "Skin")
    require(not spec["stand_included"] and spec["actions"] == facts["actions"], "Action library")
    require(set(facts["archive_hashes"]) == {desk.file_digest(folder / runtime.ARCHIVE)}, "W04 history")
    require(facts["scene_sha256"] == desk.file_digest(folder / runtime.SCENE), "W08 scene")
    require(facts["glb_sha256"] == desk.file_digest(folder / "exports/kiki.glb"), "GLB")
    for rel in PROOFS:
        receipt = facts["previews"][rel]
        require(
            receipt["sha256"] == desk.file_digest(folder / rel)
            and receipt["scene_sha256"] == facts["scene_sha256"],
            rel,
        )
        require(receipt["rgba_sha256"] == pixels(folder / rel) == receipt["rerender_rgba_sha256"], rel)
    hashes = {pixels(folder / k) for k in (*PROOFS, *ART)}
    require(None not in hashes and len(hashes) == len(PROOFS) + len(ART), "PNG type, size or uniqueness")
    print(len(PAYLOAD), "files verified,", len(hashes), "unique PNGs,", score["total"], "points")


def collect(directory, target):
    run = directory / "d14-long"
    source = desk.load(run, "d6")
    desk.verify(run, source)
    work = run / "snapshots/8"
    target.mkdir(parents=True, exist_ok=False)

    def copy(src, relative):
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        copyfile(src, destination)

    for name in SOURCES:
        copy(HERE / name, name)
    for name in (*PRODUCTS, *PROOFS):
        copy(work / name, name)
    for name in ART:
        copy(directory / "d14-showcase" / Path(name).name, name)
    for name in ("grade.json", "checks.csv"):
        copy(run / name, "scores/" + name)
    for name in ("compare.json", "replay.json", "validation.json"):
        copy(directory / ("d14-" + name), "scores/" + name)
    copy(work / "notes/clearance.json", "scores/clearance.json")
    spec = desk.read(target / "exports/kiki_spec.json")
    metadata = {k: spec[k] for k in ("title", "credit", "license", "license_url", "source", "changes")}
    manifest = dict(
        **metadata,
        task="D14",
        reference_sha256=references.SHA,
        blender="4.2.5",
        image=source["image"],
        network="none",
        repository_at_build=source["runtime"]["git_revision"],
        scoring_version=source["scoring_version"],
        material_version=source["material_version"],
        harness=source["runtime"]["harness"],
        seals={
            b["window"]: {k: b[k] for k in ("prompt_hash", "snapshot_tree_hash", "evidence_tree_hash")}
            for b in source["blocks"]
        },
        cameras=PLATES,
        files=inventory(target),
    )
    (target / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    check(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=Path, help="Source build to package")
    parser.add_argument(
        "--folder", type=Path, help="New destination for collection or existing edition to check"
    )
    args = parser.parse_args()
    if args.collect:
        if not args.folder:
            parser.error("Choose a fresh destination with --folder")
        collect(args.collect.resolve(), args.folder.resolve())
    else:
        check(args.folder or HERE)
