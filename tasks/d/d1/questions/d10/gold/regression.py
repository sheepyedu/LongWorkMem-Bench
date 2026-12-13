"""Exercise the production importer against real and synthetic extra meshes."""

import json
import struct
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.d.d1 import blender_runtime as br


def append_cube(source):
    magic, version, length, jlen, tag = struct.unpack_from("<4s4I", source)
    assert magic == b"glTF" and version == 2 and length == len(source) and tag == 0x4E4F534A
    doc = json.loads(source[20 : 20 + jlen])
    n, btag = struct.unpack_from("<II", source, 20 + jlen)
    binary = bytearray(source[28 + jlen :])
    assert len(binary) == n and btag == 0x004E4942

    def add_vertex_data(data, description):
        off = len(binary)
        binary.extend(data)
        i = len(doc["bufferViews"])
        doc["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(data)})
        doc["accessors"].append(dict(bufferView=i, **description))
        return len(doc["accessors"]) - 1

    xyz = [0.05 if i & (1 << j) else -0.05 for i in range(8) for j in range(3)]
    faces = [(0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6)]
    triangles = [k for a, b, c, d in faces for k in (a, b, c, a, c, d)]
    position = add_vertex_data(
        struct.pack("<24f", *xyz),
        dict(componentType=5126, count=8, type="VEC3", min=[-0.05] * 3, max=[0.05] * 3),
    )
    indices = add_vertex_data(
        struct.pack("<36H", *triangles), dict(componentType=5123, count=36, type="SCALAR")
    )
    doc["buffers"][0]["byteLength"] = len(binary)
    doc["meshes"].append(
        {"name": "Icosphere", "primitives": [{"attributes": {"POSITION": position}, "indices": indices}]}
    )
    doc["scenes"][doc["scene"]]["nodes"].append(len(doc["nodes"]))
    doc["nodes"].append({"name": "Icosphere", "mesh": len(doc["meshes"]) - 1, "translation": [1, 0, 0]})
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    return (
        struct.pack("<4s4I", magic, version, 28 + len(js) + len(binary), len(js), tag)
        + js
        + struct.pack("<II", len(binary), btag)
        + binary
    )


def regress(snapshot, image):
    with TemporaryDirectory(prefix="d10-regression-") as temp:
        desk = Path(temp)
        (desk / "scene").mkdir()
        (desk / "exports").mkdir()
        shutil.copyfile(snapshot / br.SCENE, desk / br.SCENE)
        cat = "CAT-02"
        file = Path("exports") / (cat + ".glb")
        original = (snapshot / file).read_bytes()
        reports = {}
        for tag, disable, content in [
            ("legacy", False, original),
            ("clean", True, original),
            ("authored_cube_named_Icosphere", True, append_cube(original)),
        ]:
            (desk / file).write_bytes(content)
            data = br.inspect(
                image,
                desk,
                "roundtrip",
                dict(id=cat, file="/workspace/" + str(file), disable_bone_shape=disable),
            )
            r = data["result"]
            assert r["rig"] and r["mesh"] and r["materials"]
            if r["extra_meshes"] != ([] if tag == "clean" else ["Icosphere"]):
                raise ValueError(data)
            reports[tag] = r
        return reports


if __name__ == "__main__":
    import sys

    print(json.dumps(regress(Path(sys.argv[1]).resolve(), br.IMAGE), indent=2))
