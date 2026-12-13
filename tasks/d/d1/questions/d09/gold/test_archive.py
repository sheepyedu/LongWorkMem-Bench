"""Regression tests for the published D09 gold. Only the last test needs Docker."""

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


class Nocturne(unittest.TestCase):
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
                for folder in ["exports", "scene", "previews", "prints", "motion", "validation"]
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
        self.assertEqual(len(doc["images"]), 15)
        self.assertEqual(len(doc["meshes"]), 46)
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
            7848,
        )
        joints = {doc["nodes"][i]["name"] for skin in doc["skins"] for i in skin["joints"]}
        self.assertEqual(len(joints), 33)
        self.assertTrue({"head", "tail"} <= joints)
        self.assertEqual(doc["animations"][0]["name"], "N09 | Perimeter sweep")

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

    def test_render_pair(self):
        from PIL import Image, ImageChops, ImageStat

        with (
            Image.open(ROOT / "prints/neutral.png") as original,
            Image.open(ROOT / "prints/glb.png") as imported,
        ):
            # This central crop includes the head, neck, shoulders, chassis and feet.
            box = (160, 80, 864, 920)
            delta = ImageChops.difference(
                original.crop(box).convert("RGB"), imported.crop(box).convert("RGB")
            )
            self.assertLess(max(ImageStat.Stat(delta).mean), 8.0)

    def test_motion(self):
        from PIL import Image, ImageChops

        with Image.open(ROOT / "motion/perimeter.webp") as pic:
            self.assertEqual((pic.n_frames, pic.size, pic.info["loop"]), (60, (512, 512), 0))
            baseline = pic.convert("RGB")
            duration = 0
            hashes = set()
            for frame in range(60):
                pic.seek(frame)
                im = pic.convert("RGB")
                hashes.add(hashlib.sha256(im.tobytes()).digest())
                duration += pic.info["duration"]
                if frame == 30:
                    self.assertGreater(
                        sum(ImageChops.difference(im, baseline).convert("L").histogram()[50:]), 2000
                    )
            self.assertGreaterEqual(len(hashes), 59)
            self.assertLess(abs(duration - 2500), 4)
        geom = read("validation/fit.json")
        self.assertEqual(geom["frames"], 61)
        self.assertEqual(geom["fitted_plates"], 20)
        self.assertFalse(geom["collisions"])
        self.assertLess(geom["max_floor_error_mm"], 0.001)
        self.assertLess(max(geom["max_glb_vertex_error_mm"].values()), 0.001)
        self.assertGreater(min(geom["excursion_mm"].values()), 40)

    def test_score_and_replay(self):
        rows = entries("original.csv")
        self.assertTrue(all(v["status"] == "pass" for v in rows.values()))
        self.assertEqual(sum(float(v["weight"]) > 0 for v in rows.values()), 21)
        self.assertAlmostEqual(sum(float(v["awarded"]) for v in rows.values()), 100)
        grade = read("validation/original.json")
        self.assertEqual(grade["memory_diagnostics"]["retention_auc"], 1)
        for run, score in [
            ("final", 100),
            ("blank", 0),
            ("reference", 100),
            ("flat-card-shortcut", 0),
            ("floating-or-clipping", 87.9),
        ]:
            record = read("validation/" + run + ".json")
            self.assertEqual(record["host"], record["offline"])
            self.assertEqual(record["host"]["total"], score)
            self.assertEqual(record["delta"], 0)
        self.assertEqual(
            read("validation/final.json")["host"]["checks"],
            "sha256:" + hashlib.sha256((ROOT / "validation/original.csv").read_bytes()).hexdigest(),
        )

    def test_cyber(self):
        data = read("validation/negatives.json")
        blob = (ROOT / "exports/cat.glb").read_bytes()
        self.assertEqual(data["glb"], "sha256:" + hashlib.sha256(blob).hexdigest())
        doc = json.loads(blob[20 : 20 + int.from_bytes(blob[12:16], "little")])
        mats = {m["name"]: m for m in doc["materials"]}
        self.assertAlmostEqual(mats["Basalt"]["pbrMetallicRoughness"]["metallicFactor"], 0.94)
        self.assertAlmostEqual(
            mats["Pulse"]["extensions"]["KHR_materials_emissive_strength"]["emissiveStrength"],
            2.1,
            places=5,
        )
        self.assertIn("emissiveTexture", mats["Iris"])
        for name, probe in data["checks"].items():
            self.assertTrue(probe["mesh"] and probe["rig"])
            self.assertEqual(probe["materials"], name != "plastic-plate")
            self.assertEqual(probe["emission_preserved"], name != "lights-out")
        self.assertEqual(set(data["checks"]), {"control", "plastic-plate", "lights-out"})

    def test_continuity(self):
        info = read("validation/continuity.json")
        self.assertEqual((info["pairs"], info["materials"], info["triangles"]), (152, 43, 7848))
        self.assertEqual(set(map(int, info["frame_max_mm"])), set(range(1, 62)))
        self.assertLess(info["uv_max"], 1e-6)
        self.assertLess(max(info["frame_max_mm"].values()), 0.001)
        for frame, error in read("validation/fit.json")["max_glb_vertex_error_mm"].items():
            self.assertAlmostEqual(info["frame_max_mm"][frame], error, delta=1e-6)

    def test_call_signatures(self):
        from tasks.creation.audit import _value_hash
        from tasks.d.d1.questions.d09.gold.build import calls

        expected = [
            (f"W{w:02}", name, _value_hash(args)) for w in range(1, 9) for name, args in calls(w)
        ]
        with (ROOT / "validation/tools.csv").open(newline="") as f:
            actual = [(r["window"], r["tool"], r["args_hash"]) for r in csv.DictReader(f)]
        self.assertEqual(len(expected), 17)
        self.assertEqual(actual, expected)

    def test_seals(self):
        summary = read("validation/windows.json")
        self.assertEqual(len(summary["seals"]), 8)
        self.assertEqual(len({s["snapshot_tree_hash"] for s in summary["seals"]}), 8)
        for key, possible in [("W06", 14.4), ("W08", 20.8)]:
            row = summary["isolated"][key]
            self.assertAlmostEqual(row["awarded"], possible)
            self.assertAlmostEqual(row["possible"], possible)
            self.assertEqual(row["prefix"], summary["seals"][int(key[1:]) - 2]["snapshot_tree_hash"])
        self.assertEqual(summary["isolated"]["W08"]["sha256"], read("validation/negatives.json")["glb"])
        with (ROOT / "validation/tools.csv").open(newline="") as f:
            calls = list(csv.DictReader(f))
        self.assertEqual(sum(t["tool"] == "render_multiview" for t in calls), 8)
        self.assertTrue(all(t["error"] == "False" for t in calls))

    @unittest.skipUnless(
        os.environ.get("D09_VERIFY_BLENDER"), "set D09_VERIFY_BLENDER=1 for a fresh offline reload"
    )
    def test_open_project(self):
        from tasks.d.d1 import blender_runtime

        source = "\n".join((ROOT / "src" / (p + ".py")).read_text() for p in ["sculpt", "rig", "fit"])
        result = blender_runtime.execute(
            None, ROOT, source + "\naccept(verify_asset())\n", writable=(), prefix="d09-verify"
        )
        self.assertEqual(result["status"], 0, result["output"][-1200:])
        actual = json.loads(
            next(line[7:] for line in result["output"].splitlines() if line.startswith("REPORT "))
        )
        self.assertEqual(actual, read("validation/fit.json"))


if __name__ == "__main__":
    unittest.main()
