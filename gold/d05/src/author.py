"""Advance one sealed D05 order, or build a complete local proof in Blender."""

import sys, json, shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from calico import *
from rig import meshes, unwrap, bind, sample

base = Path("/workspace")
path = base / "scene/scene.blend"


def persist():
    sc = bpy.context.scene
    sc.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = None
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, check_existing=False)


def white():
    primer = paint("Porcelain study", "ebe8df", 0.69)
    for o in meshes():
        o.data.materials.clear()
        o.data.materials.append(primer)
        for face in o.data.polygons:
            face.material_index = 0
    bpy.data.orphans_purge(do_recursive=True)


def export():
    sc = bpy.context.scene
    sc.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT")
    root = bpy.data.objects[ROOT]
    for o in [root, *root.children_recursive]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.ops.export_scene.gltf(
        filepath=str(base / "exports/cat.glb"),
        use_selection=True,
        export_format="GLB",
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
        export_skins=True,
        export_morph=False,
        export_animations=True,
        export_animation_mode="ACTIVE_ACTIONS",
        export_nla_strips_merged_animation_name="Yuzu | Afternoon doze",
        export_frame_range=True,
        export_force_sampling=True,
        export_yup=True,
        export_apply=False,
    )
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(base / "exports/cat.glb"))
    root = bpy.data.objects[ROOT]
    items = [ob for ob in root.children_recursive if ob.type == "MESH"]
    assert len(items) == 17 and not any(ob.type in ("LIGHT", "CAMERA") for ob in bpy.context.scene.objects)
    assert all(ob.data.uv_layers and ob.find_armature() for ob in items)
    report = dict(
        names=sorted(o.name for o in items),
        triangles=sum(count().values()),
        bones=len(items[0].find_armature().data.bones),
        actions=[a.name for a in bpy.data.actions],
        all_skinned=True,
        all_uv=True,
    )
    assert report["actions"] and report["bones"] >= 15
    (base / "notes/roundtrip.json").write_text(json.dumps(report, indent=2))


def advance(i):
    if i == 1:
        sculpt(False, False)
        white()
    if i == 2:
        root = bpy.data.objects[ROOT]
        root.location = (0, 0, 0)
        for o in meshes():
            if "__paw_" in o.name:
                shift = min(v.co.z for v in o.data.vertices)
                for v in o.data.vertices:
                    v.co.z -= shift
            assert tuple(o.scale) == (1.0, 1.0, 1.0)
    if i == 3:
        sculpt(True, False)
        white()
    if i == 4:
        sculpt()
        # Lay in patches with a rough clay finish before the UV/metal pass.
        for m in bpy.data.materials:
            p = m.node_tree.nodes["Principled BSDF"].inputs
            p["Roughness"].default_value = 0.71
            p["Coat Weight"].default_value = 0.0
            p["Metallic"].default_value = 0.0
    if i == 5:
        for m in bpy.data.materials:
            spec = palette[m.name]
            values = list(spec[1:]) + [0, 0]
            p = m.node_tree.nodes["Principled BSDF"].inputs
            for socket, value in zip(["Roughness", "Metallic", "Coat Weight"], values):
                p[socket].default_value = value
        unwrap()
    if i == 6:
        bind()
        report = sample()
        print("SWEEP", str(report)[:670])
        (base / "notes/sweep.json").write_text(json.dumps(report, indent=2))
    if i == 7:
        from sill import setup

        setup()
    if i == 8:
        export()
        return
    print("SHAPE", i, sum(count().values()), count())
    persist()
    if i == 4:
        shutil.copyfile(path, base / "history/yuzu_v1.blend")


if __name__ == "__main__":
    settings = json.loads(sys.argv[-1])
    for i in settings["stages"]:
        advance(i)
