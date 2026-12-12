"""Distribution regressions for Yuzu. The eight-window Blender checks live in gold.d05.verify."""

from base64 import b64decode
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import unittest

from PIL import Image

GOLD = Path(__file__).resolve().parents[1] / "gold/d05"


def read(path):
    return json.loads((GOLD / path).read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def asset():
    raw = (GOLD / "exports/cat.glb").read_bytes()
    magic, version, size, length, kind = struct.unpack_from("<4s4I", raw)
    if (magic, version, size, kind) != (b"glTF", 2, len(raw), 0x4E4F534A):
        raise ValueError("Invalid GLB container")
    return raw, json.loads(raw[20 : 20 + length])


class D05Gold(unittest.TestCase):
    def test_inventory(self):
        m = read("manifest.json")
        self.assertEqual(m["question"], "D05")
        for entry, expected in m["files"].items():
            with self.subTest(file=entry):
                p = GOLD / entry
                self.assertTrue(p.resolve().is_relative_to(GOLD) and p.is_file() and not p.is_symlink())
                self.assertEqual(p.stat().st_size, expected["size"])
                self.assertEqual(sha(p.read_bytes()), expected["sha256"])
        required = {
            "history/yuzu_v1.blend",
            "scene/scene.blend",
            "exports/cat.glb",
            "yuzu.html",
            "validation/grade.json",
        }
        self.assertTrue(required <= m["files"].keys())
        self.assertEqual(len([p for p in m["files"] if p.endswith(".png")]), 12)

    def test_score_and_replays(self):
        grade = read("validation/grade.json")
        self.assertTrue(grade["valid"])
        self.assertEqual(grade["total"], 100)
        self.assertEqual(grade["memory_diagnostics"]["retention_auc"], 1)
        self.assertEqual(grade["business_denominators"]["clean_windows"], 8)
        parity = read("validation/parity.json")
        self.assertEqual(parity["container"]["interfaces"], ["lo"])
        self.assertEqual(parity["difference"], 0)
        csv_file = GOLD / "validation/checks.csv"
        with csv_file.open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertTrue(all(r["status"] == "pass" for r in rows))
        self.assertEqual(sum(float(r["weight"]) > 0 for r in rows), 21)
        self.assertAlmostEqual(sum(float(r["awarded"]) for r in rows), 100)
        for row in rows:
            self.assertTrue((GOLD / row["evidence_ref"]).is_file())
        for target in ("host", "container"):
            self.assertEqual(parity[target]["checks"], "sha256:" + sha(csv_file.read_bytes()))
            self.assertEqual(parity[target]["dimensions"], grade["dimensions"])
        evidence = {p.name: json.loads(p.read_text()) for p in (GOLD / "review/blender").glob("*.json")}
        self.assertEqual(len(evidence), 10)
        self.assertEqual(
            "sha256:" + sha(json.dumps(evidence, sort_keys=True).encode()), parity["host"]["evidence"]
        )
        self.assertEqual(parity["host"]["evidence"], parity["container"]["evidence"])
        self.assertEqual(
            {n: r["total"] for n, r in read("validation/controls.json").items()},
            {"reference": 100, "blank": 0, "floating-or-clipping": 87.9, "flat-card-shortcut": 0},
        )

    def test_seals(self):
        info = read("validation/asset.json")
        self.assertEqual([s["window"] for s in info["seals"]], [f"W{i:02}" for i in range(1, 9)])
        w4 = info["seals"][3]["scene"]
        self.assertEqual(w4, "sha256:" + sha((GOLD / "history/yuzu_v1.blend").read_bytes()))
        self.assertEqual(w4, read("validation/archive.json")["sha256"])
        self.assertTrue(read("validation/archive.json")["clean_reopen"])
        scene = "sha256:" + sha((GOLD / "scene/scene.blend").read_bytes())
        self.assertTrue(all(s["scene"] == scene for s in info["seals"][-2:]))
        self.assertGreaterEqual(info["asymmetry"], 0.10)
        pair = read("validation/paired.json")
        self.assertEqual(pair["prefix"]["snapshot_tree_hash"], info["seals"][6]["snapshot_tree_hash"])
        self.assertEqual((pair["long"], pair["isolated"], pair["short_minus_long"]), (20.8, 20.8, 0))
        self.assertEqual(pair["equal_glb"], "sha256:" + sha(asset()[0]))

    def test_glb_and_skin(self):
        _, doc = asset()
        mesh_nodes = [n for n in doc["nodes"] if "mesh" in n]
        self.assertEqual(len(mesh_nodes), 17)
        self.assertTrue(all(n["skin"] == 0 for n in mesh_nodes))
        self.assertEqual({n["name"] for n in mesh_nodes}, set(read("validation/asset.json")["parts"]))
        self.assertEqual(len(doc["skins"][0]["joints"]), 25)
        self.assertFalse(doc.get("cameras") or doc.get("images") or any("uri" in b for b in doc["buffers"]))
        self.assertEqual(len(doc["animations"]), 1)
        triangles = 0
        for mesh in doc["meshes"]:
            for p in mesh["primitives"]:
                self.assertTrue(
                    {"POSITION", "NORMAL", "WEIGHTS_0", "JOINTS_0", "TEXCOORD_0"} <= p["attributes"].keys()
                )
                self.assertEqual(p.get("mode", 4), 4)
                accessor = p.get("indices", p["attributes"]["POSITION"])
                triangles += doc["accessors"][accessor]["count"] // 3
        self.assertEqual(triangles, 2944)
        self.assertEqual(read("validation/gltf-validator.json")["issues"]["numErrors"], 0)

    def test_motion_and_uv(self):
        motion = read("validation/motion.json")
        sweep = read("validation/sweep.json")
        self.assertEqual(motion["frames"], 97)
        self.assertEqual(sweep["samples"], 97)
        self.assertFalse(sweep["self_contacts"] or sweep["accessory_intrusions"])
        self.assertGreater(sweep["min_tail_height_mm"], 0)
        self.assertLess(motion["max_error_mm"], 0.001)
        self.assertLess(motion["max_uv_delta"], 1e-6)
        self.assertEqual((motion["atlas"]["flips"], motion["atlas"]["overlap_area"]), (0, 0))
        self.assertGreater(motion["atlas"]["minimum_area"], 0)
        self.assertEqual(motion["imported_extras_without_widgets"], [])

    def test_images(self):
        views = read("validation/views.json")
        self.assertEqual(len({v["rgba"] for v in views.values()}), 8)
        for i in range(8):
            name = f"view-{i:02d}.png"
            with Image.open(GOLD / "previews" / name) as im:
                self.assertEqual(im.size, (1024, 1024))
                self.assertEqual(im.mode, "RGBA")
                self.assertEqual(views[name]["rgba"], "sha256:" + sha(im.tobytes()))
                self.assertEqual(views[name]["changed_pixels"], 0)
        for name in ["window", "portrait", "heart", "sweep"]:
            with Image.open(GOLD / "gallery" / (name + ".png")) as im:
                self.assertEqual(im.size, (1600 if name == "window" else 1200, 1200))
                self.assertEqual(im.format, "PNG")
                im.verify()

    def test_viewer_contents(self):
        doc = (GOLD / "yuzu.html").read_text()
        self.assertNotIn("https://", doc)
        payload = re.search(r'id="data">([A-Za-z0-9+/=]+)</script>', doc).group(1)
        glb, _ = asset()
        unpacked = gzip.decompress(b64decode(payload))
        self.assertEqual(sha(unpacked[: len(glb)]), sha(glb))
        self.assertEqual(len(unpacked) - len(glb), 5818)
        for name in ("style.css", "player.js"):
            self.assertIn((GOLD / "web" / name).read_text(), doc)


if __name__ == "__main__":
    unittest.main()
