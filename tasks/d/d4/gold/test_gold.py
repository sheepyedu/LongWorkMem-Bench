"""Offline checks on the published files. No Blender or daemon needed."""

import csv
import json
from math import atan2, degrees
import struct
import unittest

from PIL import Image

from tasks.creation import desk
from tasks.d.d4 import witness
from tasks.d.d4.gold.build import HERE, digest
from tasks.d.d4.gold.collect import FIGS, FOLDERS
from tasks.d.d4.gold.photograph import PRINTS

PROOF = HERE / "validation"


def report(key):
    return desk.read(PROOF / (key + ".json"))


def document(path):
    raw = path.read_bytes()
    magic, version, size, n, chunk = struct.unpack_from("<4sIII4s", raw)
    assert (magic, version, size, chunk) == (b"glTF", 2, len(raw), b"JSON")
    length, kind = struct.unpack_from("<I4s", raw, 20 + n)
    assert kind == b"BIN\0" and 28 + n + length == size
    return json.loads(raw[20 : 20 + n])


class TestGold(unittest.TestCase):
    def test_manifest(self):
        manifest = desk.read(HERE / "manifest.json")
        self.assertEqual(
            {
                p.relative_to(HERE).as_posix(): digest(p)
                for d in FOLDERS
                for p in (HERE / d).rglob("*")
                if p.is_file()
            },
            manifest,
        )
        for file in ("scene/scene.blend", "history/series_v1.blend", "history/promotion.blend"):
            self.assertGreater((HERE / file).stat().st_size, 100_000)
        self.assertEqual(report("summary")["archive"], desk.file_digest(HERE / "history/series_v1.blend"))

    def test_series(self):
        stages = report("stages")
        self.assertEqual(len(stages), 10)
        for i, (tag, row) in enumerate(stages.items(), 1):
            self.assertEqual(tag, f"W{i:02d}")
            count = 1 if i == 1 else 3 if i == 2 else 5 if i <= 4 else 6
            self.assertEqual(sorted(row["figures"]), FIGS[:count])
            self.assertEqual(row["rigged"], 6 if i >= 7 else 0)
            for name, f in row["figures"].items():
                self.assertEqual(f["contacts"], [0] * 4)
                self.assertLessEqual(f["triangles"], 3500)
                self.assertTrue(180 <= f["height_mm"] <= 220)
                lo, hi = f["base_bounds"]
                self.assertEqual(lo[2], 0)
                self.assertEqual(
                    [round((b - a) * 1000, 4) for a, b in zip(lo, hi, strict=True)], [130, 130, 15]
                )
                self.assertEqual(f["ring"], i == 7 or (i > 7 and name == "FIG-06"))
                self.assertEqual(f["yaw"], None if i < 7 else 18 if (i >= 8 and name == "FIG-03") else 0)
                special = name in ("FIG-03", "FIG-06")
                self.assertEqual(f["body_head_id"] == row["master"], not special)
                if special:
                    self.assertEqual(f["finish"], stages["W05"]["figures"][name]["finish"])
                else:
                    self.assertEqual(f["finish"]["Roughness"], 0.45 if i <= 5 else 0.18)
                    self.assertEqual(
                        f["finish"]["Base Color"], [0.86, 0.78, 0.68] if i <= 5 else [0.58, 0.78, 0.74]
                    )

    def test_rigid_fit(self):
        fit = report("fit")
        self.assertEqual(sorted(fit), FIGS)
        for name, f in fit.items():
            self.assertEqual(f["triangles"], report("stages")["W07"]["figures"][name]["triangles"])
            self.assertEqual(f["samples"], [-12, -6, 0, 6, 12, 18, 0])
            self.assertLess(f["max_transform_error_m"], 1e-6)
            self.assertGreater(f["travel_m"], 0.015)
            self.assertLess(max(f["gaps_mm"].values()), 0.35)
            self.assertTrue({"eye_l", "eye_r", "mouth", "head", "ear_l", "ear_r"} <= set(f["head_parts"]))
            self.assertEqual("prop" in f["head_parts"], name not in {"FIG-02", "FIG-04"})

    def test_round_trip(self):
        catalog = desk.read(HERE / "exports/catalog.json")["figures"]
        self.assertEqual([row["id"] for row in catalog], FIGS)
        for item in catalog:
            name = item["id"]
            path = HERE / item["glb"]
            self.assertEqual(path, HERE / "exports" / (name + ".glb"))
            reloaded = report("reimport")[name]
            self.assertEqual(digest(path), reloaded["sha256"])
            self.assertLess(max(reloaded["bidirectional_vertex_error_m"].values()), 1e-5)
            doc = document(path)
            nodes = {o["name"]: o for o in doc["nodes"]}
            chase = name == "FIG-06"
            self.assertEqual(item["tier"], "hidden" if chase else "standard")
            self.assertIs(item["matte_exempt"], name == "FIG-03")
            self.assertFalse(doc.get("cameras") or doc.get("images"))
            self.assertEqual(len(doc["buffers"]), 1)
            self.assertNotIn("uri", doc["buffers"][0])
            self.assertNotIn("KHR_lights_punctual", doc.get("extensionsUsed", []))
            self.assertNotIn(name + "__case", nodes)
            self.assertEqual(name + "__ring" in nodes, chase)
            self.assertEqual(name + "__halo" in nodes, chase)
            self.assertEqual(len(doc["skins"]), 1)
            self.assertEqual(
                sorted(doc["nodes"][j]["name"] for j in doc["skins"][0]["joints"]), reloaded["bones"]
            )
            x, y, z, w = nodes["head"].get("rotation", [0, 0, 0, 1])
            self.assertAlmostEqual(degrees(2 * atan2(y, w)), 18 if name == "FIG-03" else 0, places=4)
            self.assertEqual(x, z)
            self.assertEqual(x, 0)
            parts = {n: o for n, o in nodes.items() if "mesh" in o}
            self.assertEqual(set(parts), set(reloaded["bidirectional_vertex_error_m"]))
            triangles = 0
            for n, ob in parts.items():
                self.assertTrue(n.startswith(name + "__"))
                self.assertEqual(ob["skin"], 0)
                for p in doc["meshes"][ob["mesh"]]["primitives"]:
                    self.assertTrue(
                        {"POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0"}
                        <= set(p["attributes"])
                    )
                    self.assertEqual(p.get("mode", 4), 4)
                    triangles += doc["accessors"][p["indices"]]["count"] // 3
            self.assertEqual(triangles, reloaded["triangles"])
            mats = {m["name"]: m for m in doc["materials"]}
            self.assertEqual("MAT_STD_VINYL" in mats, name not in ("FIG-03", "FIG-06"))
            if chase:
                self.assertAlmostEqual(
                    mats["MAT_MITHRIL"]["pbrMetallicRoughness"]["metallicFactor"], 0.95
                )
                self.assertEqual(
                    mats["Starlight"]["extensions"]["KHR_materials_emissive_strength"][
                        "emissiveStrength"
                    ],
                    2,
                )
            if name == "FIG-03":
                self.assertAlmostEqual(
                    mats["MAT_FLEUR_DE_SEL"]["pbrMetallicRoughness"]["roughnessFactor"], 0.72
                )

    def test_frames(self):
        frames = report("frames")
        self.assertEqual(len({f["rgba"] for f in frames["delivery"].values()}), 6)
        for key, f in frames["delivery"].items():
            path = HERE / "previews" / (key + ".png")
            self.assertEqual(desk.file_digest(path), f["signed"]["sha256"])
            self.assertEqual(witness.pixels(path), f["rgba"])
            self.assertEqual(desk.file_digest(HERE / "scene/scene.blend"), f["signed"]["scene"])
        for key, (w, width, height, _) in PRINTS.items():
            path = HERE / "gallery" / (key + ".png")
            source = {
                4: "history/series_v1.blend",
                7: "history/promotion.blend",
                10: "scene/scene.blend",
            }[w]
            self.assertEqual(digest(HERE / source), frames["gallery"][key]["scene"])
            self.assertEqual(digest(path), frames["gallery"][key]["sha256"])
            with Image.open(path) as im:
                self.assertEqual((im.format, im.size), ("PNG", (width, height)))
                im.verify()

    def test_exhibition(self):
        frame = report("frames")["exhibit"]
        self.assertEqual(frame["scene"], digest(HERE / "scene/scene.blend"))
        self.assertEqual(frame["sha256"], digest(HERE / "gallery/petit_four.blend"))
        with Image.open(HERE / "gallery/shop.png") as im:
            self.assertEqual(frame["rgba"], desk.digest(im.convert("RGBA").tobytes()))

    def test_checks_and_replay(self):
        totals = {
            "long": 100,
            "reference": 100,
            "blank": 0,
            "all-independent-materials": 88,
            "shared-material-leak": 95,
            "full-ring-rollback": 92,
            "case-leaked-in-glb": 94,
        }
        replay = report("replay")
        self.assertEqual(set(replay), set(totals))
        for name, score in totals.items():
            proof = replay[name]
            self.assertEqual(proof["host"], proof["container"])
            self.assertEqual(proof["delta"], 0)
            self.assertEqual(proof["host"]["total"], score)
            file = PROOF / ("d12-" + name + ".csv")
            self.assertEqual(desk.file_digest(file), proof["host"]["checks"])
            with file.open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(sum(float(row["awarded"]) for row in rows), score)
            if name == "long":
                self.assertEqual(len(rows), report("summary")["passed"])
                self.assertTrue(all(r["status"] == "pass" for r in rows))
                self.assertEqual(sum(float(row["weight"]) > 0 for row in rows), 35)

    def test_prefix(self):
        result = report("compare")
        self.assertEqual(result["memory_drop"], 0)
        self.assertEqual(result["checks"]["long"], result["checks"]["short"])
        self.assertEqual(sum(result["checks"]["long"].values()), 30)
        index = report("tool-index")
        self.assertEqual(
            result["prefix"]["snapshot_tree_hash"], index["d12-long"]["windows"][6]["snapshot_tree_hash"]
        )
        self.assertEqual([w["window"] for w in index["d12-short"]["windows"]], ["W08"])
        self.assertEqual(sum(x["tool"] == "read_preview" for x in index["d12-long"]["events"]), 6)
        self.assertTrue(report("summary")["isolated_turn"]["same_evidence"])
