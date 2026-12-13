"""Isolate two GLB material regressions with the stock D1 clean importer."""

import argparse
import json
from pathlib import Path
import shutil
import struct
import tempfile

from tasks.creation import desk
from tasks.d.d1 import blender_runtime


def fixture(blob, kind):
    size = struct.unpack_from("<I", blob, 12)[0]
    doc = json.loads(blob[20 : 20 + size])
    mats = {entry["name"]: entry for entry in doc["materials"]}
    if kind == "lights-out":
        mats["Pulse"]["emissiveFactor"] = [0, 0, 0]
    elif kind == "plastic-plate":
        mats["Basalt"]["pbrMetallicRoughness"]["metallicFactor"] = 0.1
    else:
        raise ValueError(kind)
    chunk = json.dumps(doc, separators=(",", ":")).encode()
    chunk += b" " * (-len(chunk) % 4)
    body = struct.pack("<I4s", len(chunk), b"JSON") + chunk + blob[20 + size :]
    return struct.pack("<4sII", b"glTF", 2, len(body) + 12) + body


def audit(source):
    glb = source / "exports/cat.glb"
    blob = glb.read_bytes()
    report = dict(glb=desk.file_digest(glb), checks={})
    with tempfile.TemporaryDirectory(prefix="d09-material-") as tmp:
        root = Path(tmp)
        (root / "scene").mkdir()
        shutil.copyfile(source / "scene/scene.blend", root / "scene/scene.blend")
        for kind in ["control", "lights-out", "plastic-plate"]:
            (root / "sample.glb").write_bytes(blob if kind == "control" else fixture(blob, kind))
            reply = blender_runtime.inspect(
                None, root, "roundtrip", dict(id="cat__root", file="/workspace/sample.glb")
            )
            result = reply["result"]
            assert result["mesh"] and result["rig"], reply
            assert result["emission_preserved"] == (kind != "lights-out"), reply
            assert result["materials"] == (kind != "plastic-plate"), reply
            report["checks"][kind] = result
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = audit(args.workspace)
    desk.write(args.output, report)
    print(json.dumps(report, indent=2))
