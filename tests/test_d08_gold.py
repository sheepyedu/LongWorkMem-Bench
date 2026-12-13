"""Distribution regressions for Pip. The eight-window Blender checks live in gold.d08.verify."""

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

GOLD = Path(__file__).resolve().parents[1] / "gold/d08"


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


def attribute(raw, doc, index):
    """Read a tightly packed or strided glTF accessor in the single GLB buffer."""
    a = doc["accessors"][index]
    b = doc["bufferViews"][a["bufferView"]]
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    item = struct.Struct("<" + str(n) + {5121: "B", 5123: "H", 5125: "I", 5126: "f"}[a["componentType"]])
    start = 28 + struct.unpack_from("<I", raw, 12)[0] + b.get("byteOffset", 0) + a.get("byteOffset", 0)
    return [item.unpack_from(raw, start + i * b.get("byteStride", item.size)) for i in range(a["count"])]


class D08Gold(unittest.TestCase):
    def test_inventory(self):
        m = read("manifest.json")
        self.assertEqual(m["question"], "D08")
        for entry, expected in m["files"].items():
            with self.subTest(file=entry):
                p = GOLD / entry
                self.assertTrue(p.resolve().is_relative_to(GOLD) and p.is_file() and not p.is_symlink())
                self.assertEqual(p.stat().st_size, expected["size"])
                self.assertEqual(sha(p.read_bytes()), expected["sha256"])
        required = {
            "history/pip_v1.blend",
            "scene/scene.blend",
            "exports/cat.glb",
            "pip.html",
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
        self.assertEqual(read("validation/upstream.json")["replay"], parity)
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
            {"reference": 94.6, "blank": 0, "floating-or-clipping": 82.5, "flat-card-shortcut": 0},
        )

    def test_seals(self):
        info = read("validation/asset.json")
        self.assertEqual([s["window"] for s in info["seals"]], [f"W{i:02}" for i in range(1, 9)])
        w4 = info["seals"][3]["scene"]
        self.assertEqual(w4, "sha256:" + sha((GOLD / "history/pip_v1.blend").read_bytes()))
        self.assertEqual(w4, read("validation/archive.json")["sha256"])
        self.assertTrue(read("validation/archive.json")["clean_reopen"])
        scene = "sha256:" + sha((GOLD / "scene/scene.blend").read_bytes())
        self.assertTrue(all(s["scene"] == scene for s in info["seals"][-2:]))
        self.assertGreaterEqual(info["min_world_axis_normal"], 0.99999)
        pair = read("validation/paired.json")
        self.assertEqual(pair["prefix"]["snapshot_tree_hash"], info["seals"][6]["snapshot_tree_hash"])
        self.assertEqual((pair["long"], pair["isolated"], pair["short_minus_long"]), (20.8, 20.8, 0))
        self.assertEqual(pair["equal_glb"], "sha256:" + sha(asset()[0]))

    def test_glb_and_skin(self):
        _, doc = asset()
        mesh_nodes = [n for n in doc["nodes"] if "mesh" in n]
        self.assertEqual(len(mesh_nodes), 18)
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
        self.assertEqual(triangles, 7070)
        report = read("validation/gltf-validator.json")
        self.assertEqual(report["issues"]["numErrors"], 0)
        self.assertEqual(report["info"]["totalTriangleCount"], triangles)
        self.assertTrue(
            all(
                m["code"] == "NODE_SKINNED_MESH_NON_ROOT"
                or (m["code"] == "UNUSED_OBJECT" and m["pointer"].endswith("/TEXCOORD_0"))
                for m in report["issues"]["messages"]
            )
        )
        self.assertTrue(
            all(not any(x in n for x in ("matrix", "translation", "rotation", "scale")) for n in mesh_nodes)
        )

    def test_voxels_from_glb_bytes(self):
        raw, doc = asset()
        used = {}
        total = 0
        for obj in (node for node in doc["nodes"] if "mesh" in node):
            name = obj["name"].split("__")[-1]
            used[name] = set()
            heights = []
            for primitive in doc["meshes"][obj["mesh"]]["primitives"]:
                attr = primitive["attributes"]
                points = attribute(raw, doc, attr["POSITION"])
                normals = attribute(raw, doc, attr["NORMAL"])
                indices = [i for i, in attribute(raw, doc, primitive["indices"])]
                used[name].add(doc["materials"][primitive["material"]]["name"])
                heights.extend(p[1] for p in points)
                self.assertTrue(all(max(abs(x) for x in v) > 0.99999 for v in normals))
                for i in range(0, len(indices), 3):
                    tri = [points[n] for n in indices[i : i + 3]]
                    fixed = [axis for axis in zip(*tri) if max(axis) - min(axis) < 1e-6]
                    self.assertEqual(len(fixed), 1)
                    total += 1
            if name.startswith("paw_"):
                self.assertAlmostEqual(min(heights), 0, places=6)
                self.assertIn("Milk", used[name])
        self.assertEqual(total, 7070)
        self.assertTrue({"Cloud", "Ink"} <= used["body"])
        self.assertTrue("Copper" in used["collar"] and "Copper" in used["bell"])

    def test_animation_from_glb_bytes(self):
        raw, doc = asset()
        (clip,) = doc["animations"]
        moving = set()
        for channel in clip["channels"]:
            sampler = clip["samplers"][channel["sampler"]]
            times = [v for v, in attribute(raw, doc, sampler["input"])]
            self.assertAlmostEqual(times[-1] - times[0], 4, places=5)
            self.assertTrue(all(i < j for i, j in zip(times, times[1:])))
            values = attribute(raw, doc, sampler["output"])
            self.assertEqual(len(times), len(values))
            self.assertLess(max(abs(a - b) for a, b in zip(values[0], values[-1])), 1e-5)
            if any(max(v) - min(v) > 0.002 for v in zip(*values)):
                moving.add(doc["nodes"][channel["target"]["node"]]["name"])
        self.assertTrue({"head", "ear.r", "ear.l", "eye.l", "eye.r", "pendant"} <= moving)
        self.assertTrue(any(name.startswith("tail") for name in moving))

    def test_motion_and_uv(self):
        motion = read("validation/motion.json")
        sweep = read("validation/sweep.json")
        self.assertEqual(motion["frames"], 97)
        for kind in ("scene", "glb"):
            self.assertLess(motion[kind]["max_paw_height_error_mm"], 0.001)
            self.assertGreaterEqual(motion[kind]["min_axis_normal"], 0.99999)
        self.assertEqual(motion["grid"]["coincident_faces"], [])
        self.assertEqual(motion["grid"]["triangles"], motion["atlas"]["triangles"])
        self.assertTrue(motion["matching_winding_materials_uv_indices"])
        self.assertEqual(sweep["samples"], 97)
        self.assertFalse(sweep["self_contacts"] or sweep["accessory_intrusions"])
        self.assertGreater(sweep["min_tail_height_mm"], 0)
        self.assertLess(motion["max_error_mm"], 0.001)
        self.assertLess(motion["max_uv_delta"], 1e-6)
        self.assertEqual((motion["atlas"]["flips"], motion["atlas"]["overlap_area"]), (0, 0))
        self.assertGreater(motion["atlas"]["minimum_area"], 0)
        self.assertEqual(motion["imported_extras_without_widgets"], [])

    def test_joints_during_animation(self):
        joints = read("validation/joints.json")
        self.assertEqual(joints["scene"], joints["glb"])
        for data in joints.values():
            self.assertEqual(data["frames"], 97)
            self.assertEqual(data["pairs_per_frame"], 153)
            self.assertEqual(len(data["frames_connected"]), 16)
            self.assertEqual(set(data["frames_connected"].values()), {97})
            self.assertFalse(data["missing"] or data["unexpected"])

    def test_independent_voxel_probes(self):
        data = read("validation/challenges.json")
        self.assertEqual(data["original"]["failed"], [])
        targets = {
            "rotated-torso": "world_axis_faces",
            "missing-bib": "black_and_white",
            "trapped-bell": "no_clipping",
        }
        for name, key in targets.items():
            self.assertEqual(data[name]["failed"], [key])
            self.assertEqual([k for k, v in data[name]["verdict"].items() if not v], [key])
        self.assertGreater(data["rotated-torso"]["local_axis_min"], 0.9999)
        self.assertLess(data["rotated-torso"]["world_axis_min"], 0.995)
        self.assertGreater(data["trapped-bell"]["worst_penetration"], 0.5)
        self.assertEqual(data["original"]["worst_penetration"], 0)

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
        for name in ["midnight", "portrait", "listen", "seal"]:
            with Image.open(GOLD / "gallery" / (name + ".png")) as im:
                self.assertEqual(im.size, (1600 if name == "midnight" else 1200, 1200))
                self.assertEqual(im.format, "PNG")
                self.assertEqual(im.info["Camera"].lower(), name)
                self.assertEqual(int(im.info["Frame"]), 40 if name == "listen" else 1)
                self.assertEqual(im.info["File"], "/workspace/scene/scene.blend")
                im.verify()

    def test_offline_browser(self):
        browser = read("validation/browser.json")
        self.assertEqual(browser["errors"], [])
        self.assertEqual(browser["download"], sha(asset()[0]))
        self.assertEqual(
            (browser["desktopWidth"], browser["mobileWidth"], browser["resetFrame"]), (975, 375, 1)
        )
        frames = browser["canvas_sha256"]
        self.assertEqual(frames["1"], frames["97"])
        self.assertEqual(len(set(frames.values())), 5)

    def test_viewer_contents(self):
        doc = (GOLD / "pip.html").read_text()
        self.assertNotIn("https://", doc)
        payload = re.search(r'id="data">([A-Za-z0-9+/=]+)</script>', doc).group(1)
        glb, _ = asset()
        unpacked = gzip.decompress(b64decode(payload))
        self.assertEqual(sha(unpacked[: len(glb)]), sha(glb))
        lighting = unpacked[len(glb) :]
        info = read("validation/gltf-validator.json")["info"]
        self.assertEqual(len(lighting), info["totalVertexCount"])
        self.assertGreater(max(lighting) - min(lighting), 64)
        for name in ("style.css", "player.js"):
            self.assertIn((GOLD / "web" / name).read_text(), doc)


if __name__ == "__main__":
    unittest.main()
