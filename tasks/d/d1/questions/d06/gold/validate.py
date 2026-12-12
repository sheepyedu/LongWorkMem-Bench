"""Verify archive readability and genuine versus importer-generated extra meshes."""

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from tasks.creation import desk
from tasks.d.d1 import blender_runtime as runtime, grade
from .build import ROOT, digest, save, source
from .review import import_probe


def probe(work, output, image=runtime.IMAGE):
    output.mkdir(exist_ok=True, parents=True)
    scene = work / "scene/scene.blend"
    archive = work / "history/ash_v1.blend"
    result = runtime.inspect(image, work, "scene", dict(ids=[ROOT]), scene="history/ash_v1.blend")
    cat = result["result"]["cats"][ROOT]
    assert grade.physical(cat) and grade.ground(cat)[0] and grade.bell(cat) and not cat["pose"]
    assert cat["triangles"] <= 8000 and grade.anatomy(cat, grade.case_for(dict(case="d06")))
    with TemporaryDirectory(prefix="d06-negative-") as tmp:
        base = Path(tmp)
        scripts = base / "scripts"
        scripts.mkdir()
        # A writable throwaway directory keeps the tests separate from the sealed desk.
        negative = base / "negative"
        (negative / "scene").mkdir(parents=True)
        (negative / "exports").mkdir()
        shutil.copyfile(scene, negative / runtime.SCENE)
        script = scripts / "test.py"
        script.write_text(source("verify", "negative_export()\nindependently_verify()"))
        outcome = runtime._run(
            image, work, script, output=negative / "exports", timeout=180, prefix="d06-check"
        )
        if outcome["status"]:
            raise RuntimeError(outcome["output"][-1100:])
        info = desk.read(negative / "exports/import-check.json")
        import_probe(scripts / "inspect_blend.py")
        original = runtime.SCRIPTS
        try:
            runtime.SCRIPTS = scripts
            bad = runtime.inspect(
                image, negative, "roundtrip", dict(id=ROOT, file="/workspace/exports/cat.glb")
            )["result"]
        finally:
            runtime.SCRIPTS = original
        assert "Icosphere" in bad["extra_meshes"] and bad["support_objects"], bad
    result = dict(
        scene=digest(scene),
        glb=digest(work / "exports/cat.glb"),
        history=digest(archive),
        history_triangles=cat["triangles"],
        history_reopened=True,
        clean=info,
        negative=dict(real_extras=bad["extra_meshes"], platform=bad["support_objects"]),
    )
    save(output / "asset-checks.json", result)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    probe(args.work.resolve(), args.output.resolve())
