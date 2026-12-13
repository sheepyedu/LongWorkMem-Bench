"""Apply one released café order to the persistent Blender desk."""

import sys, json, shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cats import *

base = Path("/workspace")
scene = base / "scene/scene.blend"


def save():
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = None
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(scene), compress=True, check_existing=False)


def export(items):
    catalog = []
    for item in items:
        id = item["id"]
        root = bpy.data.objects[id]
        bpy.ops.object.select_all(action="DESELECT")
        for ob in [root, *root.children_recursive]:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = root
        name = id + ".glb"
        bpy.ops.export_scene.gltf(
            filepath=str(base / "exports" / name),
            export_format="GLB",
            use_selection=True,
            export_animations=False,
            export_rest_position_armature=False,
            export_current_frame=True,
            export_materials="EXPORT",
            export_skins=True,
            export_normals=True,
            export_texcoords=True,
            export_morph=False,
            export_cameras=False,
            export_lights=False,
        )
        catalog.append(dict(id=id, breed=item["label"], glb=name))
    (base / "exports/catalog.json").write_text(json.dumps(dict(cats=catalog), indent=2) + "\n")


def do(i, job):
    items = job["items"]
    if i == 1:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.unit_settings.system = "METRIC"
        import cafe

        cafe.setup()
    if i <= 6 or i == 9:
        k = 7 if i == 9 else i
        x, y = items[k - 1]["seat"]
        Cat(k, x, y).sculpt()
        import cafe

        cafe.seat(k, x, y)
        if k == 7:
            bind("CAT-07")
    if i == 7:
        for item in items[:6]:
            bind(item["id"])
    if i == 8:
        revise(job["lead"])
    if i == 10:
        export(items)
        return
    for item in items:
        root = bpy.data.objects.get(item["id"])
        if root:
            parts = {
                o.name.split("__")[-1]: sum(len(p.vertices) - 2 for p in o.data.polygons)
                for o in root.children_recursive
                if o.type == "MESH"
            }
            print("INVENTORY", root.name, sum(parts.values()), parts if i in (8, 9) else "")
    save()
    if i == 4:
        shutil.copyfile(scene, base / "history/showroom_v1.blend")


if __name__ == "__main__":
    job = json.loads(sys.argv[-1])
    for i in job["steps"]:
        do(i, job)
