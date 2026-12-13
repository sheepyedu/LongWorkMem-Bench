"""Inspect the actual authored surfaces in the persistent Blender desk."""


def inspect_roster(count):
    master = bpy.data.materials["MAT_STD_VINYL"]
    isolated = set()
    assert {
        o.name for o in bpy.context.scene.objects if o.name.startswith("FIG-") and o.type == "EMPTY"
    } == {get(i).name for i in range(1, count + 1)}
    for i in range(1, count + 1):
        r = get(i)
        assert triangles(group(r)) <= 3500
        pointers = set()
        for role in ("body", "head"):
            obj = piece(r, role)
            pointers.update(obj.data.materials[p.material_index].as_pointer() for p in obj.data.polygons)
        assert len(pointers) == 1
        if i in (3, 6):
            assert master.as_pointer() not in pointers and not isolated.intersection(pointers)
            isolated.update(pointers)
        else:
            assert pointers == {master.as_pointer()}
        for o in group(r):
            bm = bmesh.new()
            bm.from_mesh(o.data)
            assert bm.calc_volume(signed=True) > 0 and all(e.is_contiguous for e in bm.edges), o.name
            assert all(v.is_manifold for v in bm.verts) and o.data.uv_layers.active
            bm.free()
        for foot in ["front_l", "front_r", "back_l", "back_r"]:
            bottom = min(v.co.z for v in piece(r, "paw_" + foot).data.vertices)
            assert abs(bottom - 0.015) < 1e-6
        assert abs(min(v.co.z for v in piece(r, "base").data.vertices)) < 1e-6
        print(r.name, triangles(group(r)), flush=True)
    assert not bpy.data.libraries


def sign():
    inspect_roster(5)
    save()
    shutil.copyfile(SCENE, HISTORY)


def glaze():
    inspect_roster(6)
    finish(bpy.data.materials["MAT_STD_VINYL"], ICE, 0.18)
    save()
