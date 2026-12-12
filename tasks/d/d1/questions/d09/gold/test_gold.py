"""Portable regression tests on the checked-in deliverables. No network or Blender required."""

import json
import struct
import unittest

from PIL import Image
from tasks.d.d1.questions.d09.gold.build import HERE, ROOT, digest, source
from tasks.d.d1.questions.d09.gold.collect import RUNS, rows
from tasks.d.d1.questions.d09.gold.photograph import SIZES, pixels


def read(path):
    return json.loads((HERE / path).read_text())


class NightPatrolGold(unittest.TestCase):
    def test_all_artifacts_match_signed_bytes(self):
        manifest = read("manifest.json")
        for path, sha in manifest.items():
            p = HERE / path
            self.assertTrue(p.resolve().is_relative_to(HERE) and not p.is_symlink())
            self.assertEqual(digest(p), sha, path)
        for folder in ("gallery", "previews", "scene", "exports", "history", "validation"):
            self.assertEqual(
                {p.relative_to(HERE).as_posix() for p in (HERE / folder).rglob("*") if p.is_file()},
                {p for p in manifest if p.startswith(folder + "/")},
            )

    def test_glb_cat_only_and_closed_resources(self):
        spec = read("exports/cat_spec.json")
        file = HERE / "exports/cat.glb"
        self.assertEqual(digest(file), spec["sha256"])
        data = file.read_bytes()
        magic, version, size, length, chunk = struct.unpack_from("<4sIII4s", data)
        self.assertEqual((magic, version, size, chunk), (b"glTF", 2, len(data), b"JSON"))
        doc = json.loads(data[20 : 20 + length])
        self.assertEqual(len(doc["meshes"]), len(spec["meshes"]))
        self.assertEqual([n["name"] for n in doc["nodes"] if n.get("name") == ROOT], [ROOT])
        self.assertEqual(sorted(n["name"] for n in doc["nodes"] if "mesh" in n), spec["meshes"])
        self.assertTrue(all(n.startswith(ROOT + "__") and "support" not in n for n in spec["meshes"]))
        for part in (
            "body",
            "head",
            "ear_l",
            "reader_l",
            "chest",
            "cheek_l",
            "ear_r",
            "reader_r",
            "cheek_r",
            "paw_fl",
            "paw_fr",
            "paw_bl",
            "paw_br",
            "tail",
            "bell",
            "collar",
        ):
            self.assertIn(ROOT + "__" + part, spec["meshes"])
        self.assertTrue(all("uri" not in b for b in doc["buffers"] + doc["images"]))
        self.assertEqual(len(doc["images"]), spec["embedded_images"])
        self.assertGreater(spec["embedded_images"], 0)
        self.assertNotIn("cameras", doc)
        self.assertTrue(all("skin" in n for n in doc["nodes"] if "mesh" in n))
        self.assertEqual(sorted(doc["nodes"][n]["name"] for n in doc["skins"][0]["joints"]), spec["bones"])
        primitives = [p for m in doc["meshes"] for p in m["primitives"]]
        for p in primitives:
            self.assertTrue(
                {"TEXCOORD_0", "NORMAL", "WEIGHTS_0", "POSITION", "JOINTS_0"} <= set(p["attributes"])
            )
        self.assertEqual(
            sum(doc["accessors"][p["indices"]]["count"] // 3 for p in primitives), spec["triangles"]
        )
        self.assertLessEqual(spec["triangles"], 8000)

    def test_material_isolation_including_small_fittings(self):
        raw = (HERE / "exports/cat.glb").read_bytes()
        doc = json.loads(raw[20 : 20 + struct.unpack_from("<I", raw, 12)[0]])
        groups = {}
        for obj in doc["nodes"]:
            if "mesh" not in obj:
                continue
            part = obj["name"].removeprefix(ROOT + "__")
            group = "eyes" if part in ("eye_l", "eye_r") else part if part in ("nose", "collar") else "coat"
            groups.setdefault(group, set()).update(
                primitive["material"] for primitive in doc["meshes"][obj["mesh"]]["primitives"]
            )
        self.assertEqual(set(groups), {"coat", "eyes", "nose", "collar"})
        self.assertTrue(all(groups.values()))
        self.assertEqual(len(set.union(*groups.values())), sum(map(len, groups.values())))
        for step in read("validation/materials.json").values():
            self.assertTrue(step["independent_surfaces"])

    def test_history_and_reversible_pose(self):
        summary = read("validation/summary.json")
        pose = read("exports/pose.json")
        self.assertEqual(summary["seals"]["W04"], digest(HERE / "history/nox_v1.blend"))
        self.assertEqual(summary["seals"]["W07"], summary["seals"]["W08"])
        self.assertEqual(summary["seals"]["W08"], digest(HERE / "scene/scene.blend"))
        self.assertEqual(sorted(pose["bones"]), read("exports/cat_spec.json")["bones"])
        self.assertGreaterEqual(len(pose["bones"]), 15)
        self.assertEqual(pose["action"], "Alert")
        self.assertEqual(pose["neutral_error_m"], 0)
        for part in ("head", "tail", "ear_l", "ear_r"):
            self.assertGreater(pose["displacement_mm"][part], 10)
        for name, offset in summary["geometry"]["paw_offsets_m"].items():
            self.assertAlmostEqual(pose["displacement_mm"][name], 0)
            self.assertLessEqual(abs(offset), 0.005)
        self.assertEqual([c["t"] for c in pose["clearance"]], [i / 10 for i in range(11)])
        self.assertTrue(all(c["bail_contacts"] and not c["unwanted_hits"] for c in pose["clearance"]))

    def test_cameras_and_replayed_pixels(self):
        frames = read("validation/frames.json")
        scene = digest(HERE / "scene/scene.blend")
        hashes = set()
        for i in range(8):
            name = f"view-{i:02d}.png"
            p = HERE / "previews" / name
            self.assertEqual(digest(p), frames["turntable"][name]["png"])
            self.assertEqual(frames["turntable"][name]["scene"], scene)
            self.assertEqual(pixels(p), frames["verified_pixels"][name]["rgba"])
            hashes.add(pixels(p))
        self.assertEqual(len(hashes), 8)
        for name, size in SIZES.items():
            self.assertEqual(frames["gallery"][name]["scene"], scene)
            with Image.open(HERE / "gallery" / (name + ".png")) as photo:
                self.assertEqual(photo.size, (size, size))
                self.assertGreaterEqual(size, 1024)
                photo.verify()

    def test_clean_import_and_verification(self):
        info = read("validation/asset-checks.json")
        self.assertTrue(info["history_reopened"])
        clean = info["clean"]
        self.assertEqual(clean["raw_mesh_count"], clean["checked_mesh_count"])
        self.assertEqual(clean["default_extra"], "Icosphere")
        self.assertEqual(clean["custom_shape_users"], len(read("exports/pose.json")["bones"]))
        self.assertEqual(clean["no_shapes_extra"], [])
        self.assertLess(clean["max_bidirectional_vertex_error_m"], 0.00001)
        self.assertEqual(info["history"], digest(HERE / "history/nox_v1.blend"))

    def test_real_metal_and_light_channels(self):
        record = read("validation/materials.json")
        self.assertEqual(set(record), {"W05", "W06", "W07", "W08"})
        for step in record.values():
            self.assertTrue(all(step["checks"].values()))
            self.assertGreaterEqual(step["channels"]["body"]["Obsidian"]["metallic"], 0.85)
            self.assertGreaterEqual(step["channels"]["body"]["Ion"]["strength"], 0.3)
            for eye in ("eye_l", "eye_r"):
                self.assertGreaterEqual(step["channels"][eye]["Scanner"]["strength"], 0.30)
        raw = (HERE / "exports/cat.glb").read_bytes()
        doc = json.loads(raw[20 : 20 + struct.unpack_from("<I", raw, 12)[0]])

        def attached(role):
            (node,) = [n for n in doc["nodes"] if n["name"] == ROOT + "__" + role]
            return {
                m["name"]: m
                for p in doc["meshes"][node["mesh"]]["primitives"]
                if (m := doc["materials"][p["material"]])
            }

        plate = attached("body")
        self.assertGreaterEqual(plate["Obsidian"]["pbrMetallicRoughness"]["metallicFactor"], 0.85)
        self.assertGreaterEqual(
            plate["Ion"]["extensions"]["KHR_materials_emissive_strength"]["emissiveStrength"], 0.3
        )
        for name in ("eye_l", "eye_r"):
            iris = attached(name)["Scanner"]
            image = doc["textures"][iris["emissiveTexture"]["index"]]["source"]
            self.assertIn("bufferView", doc["images"][image])
            self.assertGreaterEqual(max(iris["emissiveFactor"]), 0.08)
            self.assertGreaterEqual(
                iris["extensions"]["KHR_materials_emissive_strength"]["emissiveStrength"], 0.3
            )

    def test_controls_and_replays(self):
        summary = read("validation/summary.json")
        replay = read("validation/replay.json")
        self.assertEqual(set(replay), set(RUNS))
        for name, entry in replay.items():
            self.assertEqual(entry["host"], entry["offline"])
            self.assertEqual(entry["host"], entry["host_replay"])
            self.assertEqual(entry["network"], "none")
            table = HERE / f"validation/{name}-official.csv"
            self.assertEqual(digest(table), entry["official"]["checks_sha256"])
            self.assertAlmostEqual(
                sum(float(r["awarded"]) for r in rows(table)), entry["official"]["points"]
            )
            self.assertAlmostEqual(
                sum(float(r["weight"]) for r in rows(table)), entry["official"]["possible"]
            )
        for case in ("long", "reference", "wrong-cat-flipped", "shared-material-leak"):
            self.assertEqual(summary["scores"]["d09-" + case], 100)
        for case in ("blank", "flat-card-shortcut"):
            self.assertEqual(summary["scores"]["d09-" + case], 0)
        self.assertEqual(summary["scores"]["d09-floating-or-clipping"], 87.9)
        self.assertTrue(replay["d09-long"]["official"]["glb"]["emission_preserved"])
        self.assertTrue(summary["identical_w07_prefix"])
        self.assertEqual(replay["d09-short"]["windows"], [8])
        self.assertEqual(summary["w08"]["short"], summary["w08"]["long"])
        self.assertAlmostEqual(summary["scores"]["d09-short"], 20.8)

    def test_specialist_negative_cases(self):
        faults = read("validation/negative-checks.json")
        retain = "D1-RETAIN-COMMISSION"
        light = "D1-GLB-PBR"
        expected = {"unmetallized": [retain], "unpowered": [retain, light], "dark-export": [light]}
        self.assertEqual(set(faults), set(expected))
        for name, info in faults.items():
            p = HERE / f"validation/d09-{name}.csv"
            self.assertEqual(digest(p), info["checks_sha256"])
            failed = [r["check_id"] for r in rows(p) if float(r["weight"]) > 0 and r["status"] == "fail"]
            self.assertEqual(failed, expected[name])
            self.assertEqual(info["source_scene_unchanged"], name == "dark-export")
            self.assertEqual(info["emission_preserved"], name == "unmetallized")

    def test_blender_sources_compile(self):
        for names in ("hull face trim", "finish", "hull rig", "studio", "handoff", "verify"):
            code = source(names, "")
            self.assertLessEqual(len(code), 150000)
            compile(code, names, "exec")


if __name__ == "__main__":
    unittest.main()
