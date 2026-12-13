"""Portable regression tests on the checked-in deliverables. No network or Blender required."""

import json
from pathlib import Path
import struct
import unittest
from tempfile import TemporaryDirectory

from PIL import Image
from tasks.d.d1.questions.d06.gold.build import HERE, ROOT, digest, source
from tasks.d.d1.questions.d06.gold.collect import RUNS, rows
from tasks.d.d1.questions.d06.gold.photograph import SIZES, pixels
from tasks.d.d1.questions.d06.gold.review import PROBE, import_probe


def read(path):
    return json.loads((HERE / path).read_text())


class MaineCoonGold(unittest.TestCase):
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
            "tuft_l",
            "tuft_r",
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

    def test_history_and_reversible_pose(self):
        summary = read("validation/summary.json")
        pose = read("exports/pose.json")
        self.assertEqual(summary["seals"]["W04"], digest(HERE / "history/ash_v1.blend"))
        self.assertEqual(summary["seals"]["W07"], summary["seals"]["W08"])
        self.assertEqual(summary["seals"]["W08"], digest(HERE / "scene/scene.blend"))
        self.assertEqual(sorted(pose["bones"]), read("exports/cat_spec.json")["bones"])
        self.assertGreaterEqual(len(pose["bones"]), 15)
        self.assertEqual(pose["action"], "Listening")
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

    def test_only_import_display_option_changes(self):
        with TemporaryDirectory() as t:
            script = import_probe(Path(t) / "inspect_blend.py")
            original = PROBE.read_text()
            option = "disable_bone_shape=disable_bone_shape"
            self.assertEqual(original.count(option), 1)
            self.assertEqual(script.read_text(), original.replace(option, "disable_bone_shape=True"))
        info = read("validation/asset-checks.json")
        self.assertTrue(info["history_reopened"])
        self.assertEqual(info["clean"]["default_extra"], "Icosphere")
        self.assertEqual(info["clean"]["custom_shape_users"], len(read("exports/pose.json")["bones"]))
        self.assertLess(info["clean"]["max_bidirectional_vertex_error_m"], 0.00001)
        self.assertIn("Icosphere", info["negative"]["real_extras"])
        self.assertIn(ROOT + "__support", info["negative"]["platform"])

    def test_controls_and_independent_replays(self):
        summary = read("validation/summary.json")
        replay = read("validation/replay.json")
        self.assertEqual(set(replay), set(RUNS))
        for name, entry in replay.items():
            self.assertEqual(entry["host"], entry["offline"])
            self.assertEqual(entry["diagnostic"]["points"], entry["diagnostic_offline"])
            self.assertEqual(entry["network"], "none")
            self.assertTrue(set(entry["difference"]) <= {"D1-GLB-MESH"})
            for mode in ("official", "diagnostic"):
                table = HERE / f"validation/{name}-{mode}.csv"
                self.assertEqual(digest(table), entry[mode]["checks_sha256"])
                self.assertAlmostEqual(sum(float(r["awarded"]) for r in rows(table)), entry[mode]["points"])
                self.assertAlmostEqual(
                    sum(float(r["weight"]) for r in rows(table)), entry[mode]["possible"]
                )
        self.assertEqual(summary["scores"]["d06-long"], {"official": 95.5, "diagnostic": 100.0})
        self.assertEqual(summary["scores"]["d06-reference"], summary["scores"]["d06-long"])
        for label in ("blank", "flat-card-shortcut"):
            self.assertEqual(summary["scores"]["d06-" + label], {"official": 0, "diagnostic": 0})
        self.assertEqual(
            summary["scores"]["d06-floating-or-clipping"], {"official": 88.8, "diagnostic": 93.3}
        )
        self.assertTrue(summary["identical_w07_prefix"])
        self.assertEqual(replay["d06-short"]["windows"], [8])
        for mode in ("official", "diagnostic"):
            self.assertEqual(summary["w08"][mode]["short"], summary["w08"][mode]["long"])

    def test_blender_sources_compile(self):
        for modules in ("coat face furniture", "face finish", "coat rig", "studio", "handoff", "verify"):
            code = source(modules, "")
            self.assertLessEqual(len(code), 150000)
            compile(code, modules, "exec")


if __name__ == "__main__":
    unittest.main()
