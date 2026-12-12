"""Independently inspect GLB and W04, then exercise the official W08 checks on temporary faults."""

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from tasks.creation import desk, grading
from tasks.d.d1 import blender_runtime as runtime, grade
from .build import ROOT, digest, save, source

# Each operation affects a scratch copy of W08 only. No official receipt is replaced.
FAULTS = {
    "unmetallized": """
for m in bpy.data.objects[N+"body"].data.materials:
    m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value=.12
    m.metallic=.12
save()
export_cat()
""",
    "unpowered": """
for m in bpy.data.materials:
    if m.use_nodes and not m.name.startswith("Exhibit /"):
        m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value=0
save()
export_cat()
""",
    "dark-export": """
for m in bpy.data.materials:
    if m.use_nodes and not m.name.startswith("Exhibit /"):
        m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value=0
export_cat()
""",
}


def probe(work, output, image=runtime.IMAGE):
    output.mkdir(exist_ok=True, parents=True)
    scene = work / "scene/scene.blend"
    archive = work / "history/nox_v1.blend"
    result = runtime.inspect(image, work, "scene", dict(ids=[ROOT]), scene="history/nox_v1.blend")
    cat = result["result"]["cats"][ROOT]
    assert grade.physical(cat) and grade.ground(cat)[0] and grade.bell(cat) and not cat["pose"]
    assert cat["triangles"] <= 8000 and grade.anatomy(cat, grade.case_for(dict(case="d09")))
    with TemporaryDirectory(prefix="d09-verify-") as tmp:
        base = Path(tmp)
        script = base / "probe.py"
        script.write_text(source("verify", "independently_verify()"))
        folder = base / "report"
        folder.mkdir()
        outcome = runtime._run(image, work, script, output=folder, timeout=180, prefix="d09-inspect")
        if outcome["status"]:
            raise RuntimeError(outcome["output"][-1000:])
        info = desk.read(folder / "import-check.json")
    result = dict(
        scene=digest(scene),
        glb=digest(work / "exports/cat.glb"),
        history=digest(archive),
        history_triangles=cat["triangles"],
        history_reopened=True,
        clean=info,
    )
    save(output / "asset-checks.json", result)
    print(
        "Verified",
        info["checked_mesh_count"],
        "meshes. Max error",
        info["max_bidirectional_vertex_error_m"],
        flush=True,
    )


def fault_test(run, output, manifest, name):
    """Replay a deliberately faulty final handoff. Report only its W08 check rows."""
    with TemporaryDirectory(prefix="d09-fault-") as tmp:
        job = Path(tmp)
        shutil.copyfile(run / "manifest.json", job / "manifest.json")
        shutil.copytree(run / "snapshots", job / "snapshots")
        work = job / "snapshots/8"
        for path in [
            work,
            work / "scene",
            work / "exports",
            work / runtime.SCENE,
            work / "exports/cat.glb",
        ]:
            path.chmod(0o700 if path.is_dir() else 0o600)
        sha = digest(work / runtime.SCENE)
        reply = runtime.execute(
            manifest["image"],
            work,
            source("handoff", FAULTS[name]),
            writable=("scene", "exports"),
            prefix="d09-fault",
        )
        if reply["status"]:
            raise RuntimeError(reply["output"][-800:])
        assert (digest(work / runtime.SCENE) == sha) == (name == "dark-export")
        checks = [i for i in grade.evaluate(job, desk.config_of(manifest)) if i.window == "W08"]
        grading.checks_csv(job, checks)
        label = f"d09-{name}.csv"
        shutil.copyfile(job / "checks.csv", output / label)
        glb = desk.read(job / "review/blender/08-roundtrip-cat__root.json")["result"]
        assert glb["mesh"] and glb["rig"] and glb["materials"]
        failures = [c.check_id for c in checks if c.weight and not c.passed]
        expected = []
        if name != "dark-export":
            expected.append("D1-RETAIN-COMMISSION")
        if name != "unmetallized":
            expected.append("D1-GLB-PBR")
        assert failures == expected, (name, failures, expected)
        return dict(
            checks_sha256=digest(output / label),
            failures=failures,
            window="W08",
            points=round(sum(c.awarded for c in checks), 4),
            possible=round(sum(c.weight for c in checks), 4),
            emission_preserved=glb["emission_preserved"],
            source_scene_unchanged=sha == digest(work / runtime.SCENE),
        )


def validate(run, output):
    manifest = desk.load(run, "d1")
    desk.verify(run, manifest)
    assert manifest["case"] == "d09" and manifest["targets"] == list(range(1, 9))
    probe(run / "snapshots/8", output, manifest["image"])
    results = {}
    for name in FAULTS:
        results[name] = fault_test(run, output, manifest, name)
        print(name, results[name]["points"], results[name]["failures"], flush=True)
    desk.verify(run, manifest)
    save(output / "negative-checks.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    validate(args.run.resolve(), args.output.resolve())
