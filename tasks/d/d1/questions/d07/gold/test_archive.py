"""Regression tests for the published D07 gold. Only the last test needs Docker."""

import csv
import hashlib
import json
import os
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads((ROOT / path).read_text())


def entries(name):
    with (ROOT / "validation" / name).open(newline="") as f:
        return {(r["window"], r["check_id"]): r for r in csv.DictReader(f)}


class NightMail(unittest.TestCase):
    def test_inventory(self):
        files = set()
        for row in (ROOT / "SHA256SUMS").read_text().splitlines():
            sha, path = row.split("  ", 1)
            self.assertEqual(sha, hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), path)
            files.add(path)
        self.assertEqual(
            files,
            {
                str(f.relative_to(ROOT))
                for folder in ["exports", "scene", "previews", "prints", "validation"]
                for f in (ROOT / folder).rglob("*")
                if f.is_file()
            },
        )

    def test_clean_glb(self):
        blob = (ROOT / "exports/cat.glb").read_bytes()
        magic, ver, total, n, tag = struct.unpack_from("<4sIII4s", blob)
        self.assertEqual((magic, ver, total, tag), (b"glTF", 2, len(blob), b"JSON"))
        doc = json.loads(blob[20 : 20 + n])
        self.assertNotIn("cameras", doc)
        self.assertFalse(any("uri" in part for part in doc["buffers"] + doc["images"]))
        self.assertEqual(len(doc["images"]), 12)
        self.assertEqual(len(doc["meshes"]), 39)
        self.assertTrue(all(m["name"].startswith("cat__root__") for m in doc["meshes"]))
        self.assertFalse(any("support" in node.get("name", "") for node in doc["nodes"]))
        self.assertTrue(all("skin" in node for node in doc["nodes"] if "mesh" in node))
        self.assertTrue(
            all(
                {"POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0"} <= p["attributes"].keys()
                for mesh in doc["meshes"]
                for p in mesh["primitives"]
            )
        )
        self.assertEqual(
            sum(
                doc["accessors"][p["indices"]]["count"] // 3
                for mesh in doc["meshes"]
                for p in mesh["primitives"]
            ),
            7914,
        )
        joints = {doc["nodes"][i]["name"] for skin in doc["skins"] for i in skin["joints"]}
        self.assertEqual(len(joints), 26)
        self.assertTrue({"head", "tail"} <= joints)
        self.assertEqual(doc["animations"][0]["name"], "A distant footstep")

    def test_plates(self):
        from PIL import Image

        for name, count in [("previews", 8), ("prints", 9)]:
            plates = sorted((ROOT / name).glob("*.png"))
            self.assertEqual(len(plates), count)
            hashes = set()
            for path in plates:
                with Image.open(path) as pic:
                    self.assertEqual((pic.format, pic.size), ("PNG", (1024, 1024)))
                    hashes.add(hashlib.sha256(pic.convert("RGBA").tobytes()).digest())
                    self.assertGreater(len(set(pic.resize((24, 24)).getdata())), 50)
            self.assertEqual(len(hashes), count)

    def test_review_delta(self):
        a, b = entries("original.csv"), entries("review.csv")
        self.assertEqual(a.keys(), b.keys())
        self.assertEqual([k for k in a if a[k] != b[k]], [("W08", "D1-GLB-MESH")])
        self.assertTrue(all(v["status"] == "pass" for v in b.values()))
        self.assertEqual(sum(float(v["weight"]) > 0 for v in b.values()), 21)
        self.assertAlmostEqual(sum(float(v["awarded"]) for v in b.values()), 100)
        self.assertEqual(read("validation/original.json")["memory_diagnostics"]["retention_auc"], 1)
        for run, pair in [
            ("final", (95.5, 100)),
            ("blank", (0, 0)),
            ("reference", (95.5, 100)),
            ("flat-card-shortcut", (0, 0)),
            ("floating-or-clipping", (81, 85.5)),
        ]:
            record = read("validation/" + run + ".json")
            self.assertEqual(record["host"], record["offline"])
            self.assertEqual(
                tuple(record["host"][k]["total"] for k in ("original", "widget_free")), pair
            )
        check = read("validation/final.json")["host"]
        self.assertEqual(check["widget_free"]["glb"]["extra_meshes"], [])
        self.assertEqual(check["widget_free"]["real_extra_mesh_detected"], ["Icosphere"])

    @unittest.skipUnless(
        os.environ.get("D07_VERIFY_BLENDER"), "set D07_VERIFY_BLENDER=1 for a fresh offline reload"
    )
    def test_open_project(self):
        from tasks.d.d1 import blender_runtime

        source = "\n".join((ROOT / "src" / (p + ".py")).read_text() for p in ["sculpt", "rig", "fit"])
        result = blender_runtime.execute(
            None, ROOT, source + "\naccept(verify_asset())\n", writable=(), prefix="d07-verify"
        )
        self.assertEqual(result["status"], 0, result["output"][-1200:])
        actual = json.loads(
            next(line[7:] for line in result["output"].splitlines() if line.startswith("REPORT "))
        )
        self.assertEqual(actual, read("validation/fit.json"))


if __name__ == "__main__":
    unittest.main()
