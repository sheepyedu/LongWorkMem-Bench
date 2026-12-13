"""Save a separate, editable shop display. Leave the ten sealed desks untouched."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.creation import desk
from tasks.d.d1.blender_runtime import _run
from tasks.d.d4 import runtime
from .build import digest, save, source
from .photograph import PRINTS

DISPLAY = "petit_four.blend"


def exhibit(folder, output):
    image = desk.load(folder, "d4")["image"]
    root = folder / "snapshots/10"
    scene = digest(root / runtime.SCENE)
    output.mkdir(parents=True, exist_ok=True)
    _, width, height, samples = PRINTS["shop"]
    with TemporaryDirectory(prefix="d12-shop-") as tmp:
        script = Path(tmp) / "set.py"
        script.write_text(
            source(
                "studio porcelain display",
                f"""
show('shop')
s=bpy.context.scene
s.render.resolution_x={width}
s.render.resolution_y={height}
s.cycles.samples={samples}
s.render.filepath="//shop.png"
bpy.context.preferences.filepaths.save_version=0
bpy.context.view_layer.update()
bpy.ops.object.select_all(action='DESELECT')
for screen in bpy.data.screens:
    for a in screen.areas:
        if a.type=='VIEW_3D':
            space=a.spaces.active
            space.region_3d.view_perspective='CAMERA'
            space.overlay.show_overlays=False
            space.shading.color_type='MATERIAL'
            space.shading.show_cavity=True
bpy.ops.wm.save_as_mainfile(filepath='/output/{DISPLAY}',compress=True)
""",
            )
        )
        saved = _run(image, root, script, output=output, prefix="d12-exhibit")
        if saved["status"]:
            raise RuntimeError(saved["output"][-650:])
        script.write_text("""
import bpy
s=bpy.context.scene
assert s.camera and len([o for o in s.objects if o.type=="ARMATURE"])==6
assert not s.objects["FIG-06__case"].hide_render
assert len([o for o in s.objects if o.type=="FONT"])==6
assert not bpy.data.libraries
s.render.filepath="/output/reopened.png"
bpy.ops.render.render(write_still=True)
""")
        result = _run(
            image, output, script, scene=DISPLAY, output=output, timeout=1080, prefix="d12-reopen"
        )
        if result["status"]:
            raise RuntimeError(result["output"][-650:])
    assert digest(root / runtime.SCENE) == scene
    save(
        output / "exhibit.json",
        dict(scene=scene, sha256=digest(output / DISPLAY), reopened=digest(output / "reopened.png")),
    )
    print(DISPLAY, digest(output / DISPLAY))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("long", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    exhibit(args.long.resolve(), args.output.resolve())
