"""Verify an edition against its seals, including independent fresh 1024px renders."""

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse
import json

from tasks.creation import desk
from tasks.d.d6 import checks, delivery, grade, runtime, witness
from .build import program


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify(directory, jobs=2):
    run = directory / "d14-long"
    manifest = desk.load(run, "d6")
    desk.verify(run, manifest)
    snapshots = run / "snapshots"
    work = snapshots / "8"
    receipts = run / "sealed-evidence/7/receipts"
    evidence = desk.read(run / "review/d14/evidence.json")
    states = evidence["scenes"]
    scene = states["8"]
    imported = evidence["imported"]
    probes = desk.read(work / "notes/clearance.json")
    rows = grade.rubric(evidence)
    require(len(rows) == 21 and all(r.passed for r in rows), "Full rubric including process checkpoints")
    require(grade.archive_ok(states["4"], evidence["archive"]["scene"]), "Reopened original")
    require(delivery.export_ok(scene, imported), "GLB content or action mismatch")
    require(checks.protected(states["5"], scene), "Protected surfaces")
    require(
        not probes["contacts"] and all(not p["degenerate"] for p in probes["uv"].values()),
        "Surface integrity",
    )
    require(len(probes["samples"]) == 97, "Incomplete transition sampling")
    # Compare the actual source delivered to each offline Blender to this checkout.
    with (run / "trace/mcp.jsonl").open(encoding="utf-8") as stream:
        calls = [
            (item["index"], item["args"]["code"])
            for item in map(json.loads, stream)
            if item["tool"] == "execute_bpy"
        ]
    require(calls == [(i, program(i)) for i in range(1, 9)], "Script mismatch")
    digest = desk.file_digest
    signed = digest(work / runtime.ARCHIVE)
    require(
        signed == digest(snapshots / "4" / runtime.SCENE) == desk.read(receipts / "signed.json")["sha256"],
        "Opening edition receipt",
    )
    require(set(evidence["archive"]["hashes"]) == {signed}, "Archive changed")
    final = digest(work / runtime.SCENE)
    require(final == digest(snapshots / "7" / runtime.SCENE), "Studio scene changed")
    items = sorted((receipts / "renders").glob("*.json"))
    require(len(items) == 6, "Missing camera receipt")

    def rerender(item):
        receipt = desk.read(item)
        filename = runtime.view_path(receipt["subject"], receipt["view"])
        png = work / filename
        require(receipt["scene_sha256"] == final and receipt["sha256"] == digest(png), filename)
        payload = dict(subject=receipt["subject"], views=[receipt["view"]], resolution=1024)
        expected = witness.pixels(png)
        fresh = witness.render_pixels(manifest["image"], work, payload)
        require(expected and expected == fresh, "Pixel comparison failed for " + filename)
        print(filename, "pixel match", flush=True)
        return filename, dict(**receipt, rgba_sha256=expected, rerender_rgba_sha256=fresh)

    with ThreadPoolExecutor(jobs) as pool:
        pictures = dict(pool.map(rerender, items))
    assets = checks.inventory(scene)
    require(set(probes["uv"]) == set(assets) == set(imported["parts"]), "Inventory/UV mismatch")
    require(set(scene["bones"]) == set(imported["bones"]), "GLB bone mismatch")
    require(
        checks.STAND not in imported["names"] and not {"Dais", "Cyclorama"}.intersection(imported["names"]),
        "Set in GLB",
    )
    roles = ["body", "head", "ear_l", "ear_r", "tail", "shoe_l", "shoe_r"]
    swatches = {m["name"]: m["values"] for _, m in checks.materials(scene)}
    result = dict(
        scene_sha256=final,
        opening_sha256=signed,
        archive_hashes=evidence["archive"]["hashes"],
        glb_sha256=digest(work / "exports/kiki.glb"),
        previews=pictures,
        character_meshes=len(assets),
        faces=sum(p["faces"] for p in assets.values()),
        triangles=sum(p["triangles"] for p in assets.values()),
        bones=len(scene["bones"]),
        actions=scene["actions"],
        expression_meshes=scene["shapes"],
        height_m=checks.height(scene),
        measurements={
            k: {name: checks.role(scene, k)[name] for name in ("bounds", "volume")} for k in roles
        },
        tail_to_body_volume=checks.role(scene, "tail")["volume"] / checks.role(scene, "body")["volume"],
        pose_contacts={k: scene["poses"][k]["hits"] for k in sorted(checks.ACTIONS)},
        tail_crest_m={k: scene["poses"][k]["top"][checks.PREFIX + "tail"] for k in sorted(checks.ACTIONS)},
        tail_max_motion_m={k: checks.motion(scene, k[5:], "tail") for k in sorted(checks.ACTIONS)},
        energized_meshes=sorted(
            {name for name, m in checks.materials(scene) if m["values"]["Emission Strength"] > 0}
        ),
        finishes=swatches,
        imported_meshes=len(imported["parts"]),
        imported_bones=len(imported["bones"]),
        imported_actions=imported["actions"],
        imported_expression_meshes=imported["shapes"],
    )
    desk.verify(run, manifest)
    desk.write(directory / "d14-validation.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    verify(args.output.resolve(), args.jobs)
