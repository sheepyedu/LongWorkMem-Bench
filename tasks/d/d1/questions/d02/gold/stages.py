"""Photograph W01, W03 and the separately imported GLB under the standard rig."""

from pathlib import Path
import sys


def photograph_glb():
    """Blender entry point. Start without the native scene, groom or studio."""
    import bpy

    sys.path.insert(0, "/scripts")
    from render_turntable import render_turntable

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath="/workspace/exports/cat.glb", import_pack_images=True)
    rig = bpy.data.objects["cat__root__rig"]
    rig.animation_data.action = next(a for a in bpy.data.actions if a.name.startswith("Loaf"))
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects["cat__root"].children_recursive if o.type == "MESH"]
    assert len(meshes) == 44
    assert len([im for im in bpy.data.images if im.packed_file]) == 13
    render_turntable("cat__root", Path("/output"), 1024, samples=16, view=1)


def photograph(out):
    from hashlib import sha256
    from shutil import copyfile
    from tempfile import TemporaryDirectory

    from tasks.creation import desk
    from tasks.d.d1 import blender_runtime as rt

    full = out / "d02-full"
    manifest = desk.load(full, "d1")
    desk.verify(full, manifest)
    if manifest["status"] != "complete" or manifest["case"] != "d02" or manifest["sealed"] != 5:
        raise ValueError("Expected five sealed D02 windows")
    target = out / "d02-stages"
    target.mkdir(exist_ok=True)
    renderer = rt.SCRIPTS / "render_turntable.py"
    with TemporaryDirectory(dir=out, prefix="d02-comparison-") as tmp:
        scripts = Path(tmp) / "scripts"
        scripts.mkdir()
        entry = Path(copyfile(__file__, scripts / "stages.py"))
        copyfile(renderer, scripts / renderer.name)
        for index, key in [(1, "white"), (3, "paint"), (5, "glb")]:
            source = full / "snapshots" / str(index)
            output = Path(tmp) / key
            output.mkdir()
            if key == "glb":
                res = rt._run(
                    manifest["image"],
                    source,
                    entry,
                    scene=rt.NO_SCENE,
                    args=("import-glb",),
                    output=output,
                    timeout=1200,
                    prefix="d02-glb",
                )
            else:
                res = rt.turntable(manifest["image"], source, output, root="cat__root", view=1)
            if res["status"]:
                raise RuntimeError(res["output"][-800:])
            copyfile(output / "view-01.png", target / f"{key}.png")
            print("Recorded", key, flush=True)
    desk.verify(full, manifest)
    desk.write(
        target / "provenance.json",
        {
            "renderer_sha256": sha256(renderer.read_bytes()).hexdigest(),
            "view": 1,
            "samples": 16,
            "resolution": 1024,
            "inputs": {str(i): manifest["blocks"][i - 1]["snapshot_tree_hash"] for i in (1, 3, 5)},
        },
    )


if __name__ == "__main__":
    if sys.argv[-2:] == ["--", "import-glb"]:
        photograph_glb()
    elif len(sys.argv) == 2:
        photograph(Path(sys.argv[1]).resolve())
    else:
        raise SystemExit("Usage: python stages.py RUN_DIR")
