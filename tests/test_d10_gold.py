"""D10 release contract. The accompanying offline rebuild exercises the real Blender importer."""

import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from tasks.d.d1 import grade as common
from tasks.d.d1.scenario import BREEDS, CAT_SLOTS, target
from tasks.d.d2 import grade
from tasks.protocol import D2_SCORING

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tasks/d/d1/questions/d10/gold"
VAL = GOLD / "validation"
VARIANTS = {"A": VAL, "B": VAL / "B"}


def read(p):
    return json.loads(p.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def doc(p):
    data = p.read_bytes()
    magic, version, n, size, tag = struct.unpack_from("<4s4I", data)
    assert (magic, version, n, tag) == (b"glTF", 2, len(data), 0x4E4F534A)
    return json.loads(data[20 : 20 + size])


class D10Regression(unittest.TestCase):
    def test_incorrect_lead_means_the_opposite_authorization(self):
        path = ROOT / "tasks/d/d1/blender/build_control.py"
        spec = importlib.util.spec_from_file_location("test_cafe_control", path)
        ctl = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, bpy=MagicMock(), mathutils=MagicMock()):
            spec.loader.exec_module(ctl)
        for v, other in [("A", "B"), ("B", "A")]:
            for fault, expected in [
                ("reference", v),
                ("wrong-cat-flipped", other),
                ("shared-material-leak", v),
            ]:
                job = dict(
                    index=8,
                    fault=fault,
                    multi=True,
                    target=target(v),
                    cats=[{"id": cat} for cat in list(CAT_SLOTS)[:6]],
                )
                with patch.object(sys, "argv", ["blender", "--", json.dumps(job)]), patch.object(
                    ctl.os, "chdir"
                ), patch.object(ctl, "edit_target") as edit, patch.object(ctl, "save"):
                    ctl.main()
                    edit.assert_called_once_with(
                        {"id": target(expected)}, leak=fault == "shared-material-leak"
                    )

    def test_keep_d1_payload_and_allow_d2_to_disable_helpers(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            path = root / "snapshots/10/exports/CAT-01.glb"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"fixture")
            (root / "manifest.json").write_text('{"sealed":10}')
            e = common.Evidence(root, {})
            with patch.object(e, "inspect") as inspect:
                e.glb(10, "CAT-01", "CAT-01.glb")
                self.assertNotIn("disable_bone_shape", inspect.call_args.args[2])
                e.glb(10, "CAT-01", "CAT-01.glb", disable_bone_shape=True)
                self.assertTrue(inspect.call_args.args[2]["disable_bone_shape"])

    def test_real_mesh_with_the_importer_name_is_detected(self):
        r = read(VAL / "importer.json")
        self.assertEqual(r["legacy"]["extra_meshes"], ["Icosphere"])
        self.assertEqual(r["clean"]["extra_meshes"], [])
        self.assertEqual(r["authored_cube_named_Icosphere"]["extra_meshes"], ["Icosphere"])
        for data in r.values():
            self.assertTrue(all(data[k] for k in ("mesh", "rig", "materials")))

    def test_no_duplicate_or_substituted_catalogue(self):
        expected = read(GOLD / "exports/catalog.json")
        with TemporaryDirectory() as name:
            e = MagicMock()
            e.snapshot.return_value = Path(name)
            p = Path(name) / "exports/catalog.json"
            p.parent.mkdir()
            for entries in (expected["cats"][:-1], expected["cats"][:-1] + [expected["cats"][0]], [], None):
                p.write_text(json.dumps({"cats": entries}))
                self.assertFalse(grade.catalog(e, "CAT-01", "Ragdoll"))
            p.write_text(json.dumps({"cats": list(reversed(expected["cats"]))}))
            self.assertTrue(grade.catalog(e, "CAT-01", "Ragdoll"))
            self.assertFalse(grade.catalog(e, "CAT-01", "Maine Coon"))

    def test_controls_and_frozen_score_migration(self):
        records = read(VAL / "controls.json")
        expected = {
            "reference": 100,
            "blank": 0,
            "wrong-cat-flipped": 72,
            "floating-or-clipping": 86,
            "flat-card-shortcut": 0,
            "shared-material-leak": 85,
        }
        for v, p in VARIANTS.items():
            self.assertEqual({k: c["score"] for k, c in records["revised"][v].items()}, expected)
            old = read(p / "original.json")
            self.assertEqual((old["scoring"], old["total"]), ("d2-score/1", 90))
            self.assertEqual(old["checks"], "sha256:" + sha(p / "original-checks.csv"))
            with (p / "original-checks.csv").open() as f:
                before = list(csv.DictReader(f))
            with (p / "checks.csv").open() as f:
                after = list(csv.DictReader(f))
            self.assertEqual(len(before), len(after))
            changed = [(a["check_id"], a["object_id"]) for a, b in zip(before, after) if a != b]
            self.assertEqual(changed, [("D2-GLB-CATALOG", cat) for cat in CAT_SLOTS])
            self.assertTrue(all(a["weight"] == b["weight"] for a, b in zip(before, after)))


class D10Gold(unittest.TestCase):
    def test_two_independent_replays(self):
        for p in VARIANTS.values():
            r = read(p / "replay.json")
            g = read(p / "grade.json")
            self.assertEqual(g["scoring_version"], D2_SCORING)
            self.assertTrue(g["valid"] and g["scope_complete"])
            self.assertEqual(
                (r["network"], r["container"]["interfaces"], r["difference"]), ("none", ["lo"], 0)
            )
            for k, val in r["host"].items():
                self.assertEqual(r["container"][k], val)
            self.assertEqual(r["host"]["checks"], "sha256:" + sha(p / "checks.csv"))
            self.assertEqual(r["host"]["dimensions"], g["dimensions"])
            self.assertEqual(
                (r["host"]["total"], g["total"], g["memory_diagnostics"]["retention_auc"]), (100, 100, 1)
            )
            with (p / "checks.csv").open() as f:
                checks = list(csv.DictReader(f))
            self.assertEqual(sum(float(row["weight"]) > 0 for row in checks), 45)
            self.assertEqual(len(checks), 145)
            self.assertTrue(all(row["status"] == "pass" for row in checks))
            self.assertEqual(len({row["window"] for row in checks}), 10)

    def test_receipt_and_protection(self):
        for v, p in VARIANTS.items():
            e = read(p / "evidence.json")
            self.assertEqual(e["lead"], target(v))
            self.assertEqual(set(e["protected"]), set(list(CAT_SLOTS)[:6]) - {target(v)})
            for values in e["protected"].values():
                self.assertEqual(len(set(values.values())), 1)
            edits = e["edits"]
            self.assertEqual(len({s["stationary_signature"] for s in edits.values()}), 1)
            self.assertFalse(edits["W07"]["bell"])
            self.assertTrue(edits["W08"]["bell"])
            self.assertAlmostEqual(edits["W08"]["yaw"] - edits["W07"]["yaw"], 20, places=3)
            self.assertEqual(edits["W08"], edits["W10"])
            self.assertEqual(len(set(e["history"].values())), 1)
            if v == "A":
                self.assertEqual(sha(GOLD / "history/showroom_v1.blend"), e["scene_sha256"]["W04"])
                self.assertEqual(sha(GOLD / "scene/scene.blend"), e["scene_sha256"]["W10"])

    def test_seven_clean_single_skins(self):
        exports = GOLD / "exports"
        self.assertEqual(
            {p.name for p in exports.iterdir()}, {k + ".glb" for k in CAT_SLOTS} | {"catalog.json"}
        )
        e = read(VAL / "evidence.json")
        records = read(exports / "catalog.json")["cats"]
        self.assertEqual(len(records), 7)
        for cat, (case, _) in CAT_SLOTS.items():
            self.assertIn({"id": cat, "glb": cat + ".glb", "breed": BREEDS[case.breed].label}, records)
            file = exports / (cat + ".glb")
            self.assertEqual(sha(file), e["cats"][cat]["glb_sha256"])
            glb = doc(file)
            self.assertNotIn("cameras", glb)
            roots = glb["scenes"][glb["scene"]]["nodes"]
            self.assertEqual([glb["nodes"][i]["name"] for i in roots], [cat])
            self.assertEqual([len(s["joints"]) for s in glb["skins"]], [19])
            self.assertTrue(all(m["name"].startswith(cat + "__") for m in glb["meshes"]))
            self.assertEqual(any(n.get("name") == cat + "__bell" for n in glb["nodes"]), cat == target("A"))
            if cat == "CAT-07":
                self.assertTrue(any(max(m.get("emissiveFactor", [0])) > 0 for m in glb["materials"]))
                self.assertTrue(e["cats"][cat]["roundtrip"]["emission_preserved"])

    def test_physical_measurements(self):
        for p in VARIANTS.values():
            r = read(p / "geometry.json")
            self.assertEqual(r["between_cats"], 0)
            self.assertEqual(r["fixtures"]["gaps_mm"], [])
            for cat in CAT_SLOTS:
                d = r[cat]
                self.assertEqual(d["gaps_mm"], [])
                self.assertFalse(d["issues"] or d["unexpected_meshes"] or d["prop_intersections"])
                self.assertTrue(all(abs(z) < 0.001 for z in d["paws_mm"].values()))
                self.assertLess(d["max_vertex_error_mm"], 0.001)
                self.assertAlmostEqual(d["yaw_from_eyes_deg"], d["glb_yaw_deg"], places=3)

    def test_photographs(self):
        files = read(VAL / "photos.json")
        self.assertEqual(len(files), 29)
        self.assertEqual(set(files), {str(p.relative_to(GOLD)) for p in GOLD.glob("*/*.png")})
        for key, d in files.items():
            data = (GOLD / key).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack_from(">2I", data, 16), (1024, 1024))
            self.assertEqual(hashlib.sha256(data).hexdigest(), d["sha256"])
        self.assertEqual(files["gallery/opening.png"]["source"], "history")
        self.assertEqual(files["gallery/before.png"]["window"], 7)
        self.assertEqual(files["gallery/after.png"]["window"], 8)
        self.assertEqual(files["gallery/maine.png"]["variant"], "B")

    def test_release_hashes(self):
        manifest = read(VAL / "manifest.json")
        for path, val in manifest.items():
            self.assertEqual({"bytes": (GOLD / path).stat().st_size, "sha256": sha(GOLD / path)}, val)
        lines = (VAL / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(lines), len(manifest) + 1)
        for line in lines:
            expected, path = line.split("  ", 1)
            self.assertEqual(expected, sha(GOLD / path))


if __name__ == "__main__":
    unittest.main()
