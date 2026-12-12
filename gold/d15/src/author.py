"""Generate a requested physical work order in an isolated Blender process."""

from pathlib import Path
import sys
import json
import shutil

sys.path.insert(0, str(Path(__file__).parent))
import bpy
from form import ROOT, count, new_form, obj
from figure import limbs, pumps, complexion
from coiffure import hair, crown
from couture import skirt, corsage, winter, hanging, crystals

base = Path("/workspace")
scene = base / "scene/scene.blend"
history = base / "history/yukino_v1.blend"


def make(refined):
    new_form()
    for job in (
        limbs,
        pumps,
        complexion,
        hair,
        crown,
        skirt,
        corsage,
        winter,
        hanging,
        crystals,
    ):
        job(refined)
    q = count()
    print("TAILOR", len(q), sum(q.values()), q, flush=True)


def save():
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(
        filepath=str(scene), compress=True, check_existing=False
    )


def export():
    target = base / "exports"
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects[ROOT]
    for o in (root, *root.children_recursive):
        o.select_set(True)
    for owner, name in [
        (obj("rig"), "POSE_CURTSY"),
        (obj("head").data.shape_keys, "POSE_CURTSY • face"),
    ]:
        owner.animation_data_create().action = bpy.data.actions[name]
    bpy.ops.export_scene.gltf(
        filepath=str(target / "yukino.glb"),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_animation_mode="ACTIVE_ACTIONS",
        export_nla_strips_merged_animation_name="POSE_CURTSY",
        export_frame_range=False,
        export_skins=True,
        export_morph=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    spec = dict(
        glb="yukino.glb",
        edition="ballroom",
        action="POSE_CURTSY",
        shape_keys=["blink", "smile", "serene"],
        parts=sorted(o.name for o in root.children_recursive if o.type == "MESH"),
        triangles=sum(count().values()),
    )
    (target / "yukino_spec.json").write_text(json.dumps(spec, indent=2) + "\n")
    print("EXPORT", spec["triangles"], len(spec["parts"]))


def run(job):
    from finish import paint, uv, embroidery, crystal, studio
    from rigging import bind, curtsy

    stage = job["stage"]
    if stage in (1, 2):
        make(stage == 2)
    elif stage == 3:
        paint()
        uv()
        embroidery()
    elif stage == 4:
        if history.exists():
            raise FileExistsError(history)
        bind()
    elif stage == 5:
        curtsy()
    elif stage == 6:
        crystal()
    elif stage == 7:
        studio()
    elif stage == 8:
        export()
        return
    elif stage == 0:
        # Private art proofs, always separate from the eight signed work orders.
        make(True)
        if job.get("paint"):
            paint()
        if job.get("uv"):
            uv()
            embroidery()
        if job.get("rig"):
            bind()
            curtsy()
        if job.get("gown"):
            crystal()
        if job.get("studio"):
            studio()
    else:
        raise ValueError(stage)
    save()
    if stage == 4:
        shutil.copyfile(scene, history)


if __name__ == "__main__":
    run(json.loads(sys.argv[-1]))
