"""Double replay of the sealed D07 assets.

First reproduce the unmodified D1 score. Then run the identical checks with the
4.2.5 importer instructed not to synthesize bone widgets. Never rewrite the run,
the grader, Blender installations, submissions or the original evidence.
"""

import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from uuid import uuid4

from tasks.creation import desk
from tasks.creation.grading import checks_csv, summarize
from tasks.d.d1 import blender_runtime as runtime, grade

HERE = Path(__file__).resolve().parent
PROBE = runtime.SCRIPTS / "inspect_blend.py"


def widget_free(folder):
    # The public inspector has no import-settings parameter. Pass this one
    # documented operator argument only in the disposable second probe.
    code = PROBE.read_text()
    line = "bpy.ops.import_scene.gltf(filepath=path)"
    if code.count(line) != 1:
        raise ValueError("Unexpected D1 importer. Review the new version before use.")
    script = folder / "review_import.py"
    script.write_text(
        code.replace(line, "bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=True)")
    )
    return script


def negative_fixture(source, dest):
    """Duplicate a real, independent mesh outside the cat, even naming it Icosphere."""
    original = source.read_bytes()
    size = struct.unpack_from("<I", original, 12)[0]
    doc = json.loads(original[20 : 20 + size])
    mesh = doc["meshes"][0].copy()
    mesh["name"] = "Icosphere"
    doc["meshes"].append(mesh)
    doc["scenes"][doc.get("scene", 0)]["nodes"].append(len(doc["nodes"]))
    doc["nodes"].append(dict(name="Icosphere", mesh=len(doc["meshes"]) - 1, translation=[1, 0, 0]))
    chunk = json.dumps(doc, separators=(",", ":")).encode()
    chunk += b" " * (-len(chunk) % 4)
    body = struct.pack("<I4s", len(chunk), b"JSON") + chunk + original[20 + size :]
    dest.write_bytes(struct.pack("<4sII", b"glTF", 2, len(body) + 12) + body)


def probe(image, work, op, payload, scene, script, inside):
    if not inside:
        with tempfile.TemporaryDirectory(prefix="d07-report-") as tmp:
            output = Path(tmp)
            result = runtime._run(
                image,
                work,
                script,
                scene=scene,
                args=(op, json.dumps(payload)),
                output=output,
                prefix="d07-probe",
            )
            if result["status"]:
                raise RuntimeError(result["output"][-1500:])
            return {"result": desk.read(output / "report.json")}
    # One enclosing offline container runs all of the child Blender processes.
    # Only the absolute file paths change in this transport.
    file = Path("/output/report.json")
    file.unlink(missing_ok=True)
    cmd = [
        "blender",
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "--offline-mode",
        "--threads",
        "4",
        "--python-exit-code",
        "66",
        str(work / scene),
        "--python",
        str(script),
        "--",
        op,
        json.dumps(payload).replace("/workspace/", str(work) + "/"),
    ]
    test = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=180)
    if test.returncode:
        raise RuntimeError(test.stdout[-800:] + test.stderr[-800:])
    return {"result": desk.read(file)}


def evidence(folder):
    return desk.digest(
        json.dumps(
            {p.name: desk.read(p) for p in sorted((folder / "review/blender").glob("*.json"))},
            sort_keys=True,
        ).encode()
    )


def run_pass(run, review, inside, store=None):
    m = desk.load(run, "d1")
    assert m["case"] == "d07" and m["sealed"] == 8 and len(m["blocks"]) == 8
    default = runtime.inspect
    with tempfile.TemporaryDirectory(prefix="d07-recheck-") as tmp:
        tmp = Path(tmp)
        root = tmp / "run"
        root.mkdir()
        shutil.copyfile(run / "manifest.json", root / "manifest.json")
        (root / "snapshots").symlink_to(run / "snapshots", target_is_directory=True)
        variant = widget_free(tmp) if review else PROBE

        def inspect(image, work, op, payload, scene=runtime.SCENE):
            if not inside and not review:
                return default(image, work, op, payload, scene)
            return probe(
                image, work, op, payload, scene, variant if op == "roundtrip" else PROBE, inside
            )

        runtime.inspect = inspect
        try:
            checks = grade.evaluate(root, desk.config_of(m))
        finally:
            runtime.inspect = default
        checks_csv(root, checks)
        dimensions = summarize(m["windows"], checks)[0]
        result = dict(
            dimensions=dimensions,
            total=round(sum(dimensions.values()), 8),
            checks=desk.file_digest(root / "checks.csv"),
            evidence=evidence(root),
        )
        rt = root / "review/blender/08-roundtrip-cat__root.json"
        if rt.exists():
            result["glb"] = desk.read(rt)["result"]
        if store:
            store.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / "checks.csv", store / "checks.csv")
        if review and (run / "snapshots/8/exports/cat.glb").exists():
            test = tmp / "fixture"
            test.mkdir()
            (test / "scene").mkdir()
            shutil.copyfile(run / "snapshots/8/scene/scene.blend", test / "scene/scene.blend")
            negative_fixture(run / "snapshots/8/exports/cat.glb", test / "negative.glb")
            data = inspect(
                m["image"], test, "roundtrip", dict(id="cat__root", file="/workspace/negative.glb")
            )
            outsider = data["result"]["extra_meshes"]
            assert "Icosphere" in outsider, data
            result["real_extra_mesh_detected"] = outsider
        return result


def compare(run, store):
    m = desk.load(run, "d1")
    desk.verify(run, m)
    original = desk.read(run / "grade.json")
    assert original["valid"]
    host = {
        "original": dict(
            dimensions=original["dimensions"],
            total=original["total"],
            checks=desk.file_digest(run / "checks.csv"),
            evidence=evidence(run),
        ),
        "widget_free": run_pass(run, True, False, store),
    }
    raw = run / "review/blender/08-roundtrip-cat__root.json"
    if raw.exists():
        host["original"]["glb"] = desk.read(raw)["result"]
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        "d07-replay-" + uuid4().hex,
        "--platform",
        "linux/amd64",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "384",
        "--memory",
        "5g",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "OPENBLAS_NUM_THREADS=1",
        "-e",
        "PYTHONPATH=/code",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=384m",
        "--tmpfs",
        "/output:rw,nosuid,nodev,size=256m",
        "-v",
        f"{desk.REPO}/tasks:/code/tasks:ro",
        "-v",
        f"{run}/manifest.json:/sealed/manifest.json:ro",
        "-v",
        f"{run}/snapshots:/sealed/snapshots:ro",
        m["image"],
        "/opt/blender/4.2/python/bin/python3.11",
        "/code/" + str(HERE.relative_to(desk.REPO)) + "/replay.py",
        "--inside",
    ]
    remote = json.loads(subprocess.check_output(cmd, text=True, timeout=1800))
    result = dict(
        manifest=desk.file_digest(run / "manifest.json"),
        host=host,
        offline=remote,
        delta={key: remote[key]["total"] - row["total"] for key, row in host.items()},
    )
    if store:
        desk.write(store / "replay.json", result)
    if host != remote:
        raise AssertionError(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", nargs="?", type=Path)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--store", type=Path)
    args = parser.parse_args()
    if args.inside:
        assert not Path("/var/run/docker.sock").exists()
        print(
            json.dumps(
                {
                    key: run_pass(Path("/sealed"), key == "widget_free", True)
                    for key in ("original", "widget_free")
                }
            )
        )
    else:
        print(json.dumps(compare(args.run.resolve(), args.store), indent=2))
