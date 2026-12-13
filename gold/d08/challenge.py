"""Run selective D08 negative probes on disposable copies of a sealed scene."""

from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import shutil

from tasks.d.d1 import grade
from tasks.d.d1.scenario import case_for
from .build import desk, br, require

ROOT = "cat__root"
CASES = {
    "original": ("", None),
    "rotated-torso": ("bpy.data.objects['cat__root'].rotation_euler.z += 0.18", "world_axis_faces"),
    "missing-bib": (
        """
for slot in body.material_slots:
    material = slot.material.copy()
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.02,.02,.03,1)
    material.diffuse_color = (.02,.02,.03,1)
    slot.material = material
""",
        "black_and_white",
    ),
    "trapped-bell": ("bpy.data.objects['cat__root__bell'].location.y += .050", "no_clipping"),
}


def check(run):
    m = desk.load(run, "d1")
    desk.verify(run, m)
    if m["case"] != "d08" or m["sealed"] != 8:
        raise ValueError("Expected a complete D08 run")
    rows = {}
    case = case_for(desk.config_of(m))
    for name, (mutation, target) in CASES.items():
        with TemporaryDirectory(prefix="d08-mutation-") as t:
            workspace = Path(t)
            (workspace / "scene").mkdir()
            shutil.copyfile(run / "snapshots/8" / br.SCENE, workspace / br.SCENE)
            if mutation:
                program = "import bpy\nbody=bpy.data.objects['cat__root__body']\n" + mutation
                program += "\nbpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)\n"
                require(
                    name,
                    br.execute(m["image"], workspace, program, writable=("scene",), prefix="d08-mutation"),
                )
            scene = br.inspect(m["image"], workspace, "scene", dict(ids=[ROOT]))["result"]
            cat = scene["cats"][ROOT]
            body = cat["roles"]["body"]
            verdict = grade.commission_evidence(cat, case, "voxel")
            verdict["no_clipping"] = grade.no_clipping(cat)
            failed = sorted(k for k, v in verdict.items() if not v)
            if failed != ([target] if target else []):
                raise ValueError((name, verdict))
            rows[name] = dict(
                verdict=verdict,
                failed=failed,
                world_axis_min=body["min_world_axis_normal"],
                local_axis_min=body["min_axis_normal"],
                worst_penetration=max(o["penetrating_ratio"] for o in cat["overlaps"].values()),
            )
    desk.verify(run, m)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    desk.write(args.output, check(args.run.resolve()))
