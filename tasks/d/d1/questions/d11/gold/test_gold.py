"""Fast package checks for the published D11 reference. No Blender dependency."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
import zlib

ROOT = Path(__file__).resolve().parent


def evidence(name):
    return json.loads((ROOT / "evidence" / f"{name}.json").read_text())


def png_size(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    size = struct.unpack_from(">II", data, 16)
    offset = 8
    while offset < len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        assert zlib.crc32(data[offset + 4 : end]) == struct.unpack_from(">I", data, end)[0]
        offset = end + 4
    assert kind == b"IEND" and offset == len(data)
    return size


POSES = {"POSE_NEUTRAL", "POSE_WORK", "POSE_STORAGE", "POSE_READ"}
ROLES = set(
    "base arm_lower arm_upper joint_elbow joint_wrist shade socket bulb filament counterweight button".split()
)
PART = "lamp__root__"


def digest(p):
    return sha256((ROOT / p).read_bytes()).hexdigest()


class MeridianTest(unittest.TestCase):
    def test_signed_windows(self):
        grade = evidence("grade")
        self.assertTrue(grade["valid"])
        self.assertEqual(grade["total"], 100)
        self.assertEqual(grade["memory_diagnostics"]["retention_auc"], 1)
        checkpoints = grade["task_diagnostics"]["commission_checkpoints"]
        self.assertEqual([c["window"] for c in checkpoints], [f"W0{i}" for i in range(3, 9)])
        self.assertTrue(all(c["met"] for c in checkpoints))
        with (ROOT / "evidence/checks.csv").open(newline="") as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), 35)
        self.assertTrue(all(row["status"] == "pass" for row in rows))
        self.assertEqual(sum(float(row["weight"]) > 0 for row in rows), 30)
        self.assertEqual(sum(float(row["awarded"]) for row in rows), 100)
        for r in rows:
            self.assertTrue((ROOT / "evidence" / r["evidence_ref"]).is_file(), r["evidence_ref"])

    def test_replays_and_prefix(self):
        data = evidence("replay")
        for field in ("grade.json", "checks.csv"):
            h = digest("evidence/" + field)
            self.assertEqual(h, data["docker_replay"][field])
        self.assertEqual(data["stages"][4]["snapshot_tree_hash"], data["prefix_w05"])
        self.assertEqual(len(data["stages"]), 8)
        self.assertEqual(data["integrity"]["faults"], [])
        self.assertEqual(data["prefix_integrity"]["faults"], [])
        self.assertEqual(evidence("prefix")["observed_points"], 24)
        comparison = evidence("compare")
        self.assertEqual([comparison[x] for x in ("long_W06", "short_W06", "memory_drop")], [24, 24, 0])
        calibration = evidence("calibration")
        self.assertFalse(calibration["failures"])
        scores = {r["name"]: r["score"] for r in calibration["results"]}
        self.assertEqual(len(scores), 30)
        self.assertEqual((scores["reference"], scores["blank"]), (100, 0))
        self.assertEqual(
            {k for k, v in scores.items() if v == 100}, {"reference", "external-venue", "studio-floor"}
        )
        for key, score in dict(scores, gold=100).items():
            pair = data["comparison"][key]
            self.assertEqual((pair["host_score"], pair["docker_score"], pair["delta"]), (score, score, 0))
            self.assertFalse(pair["mismatches"])
            self.assertTrue(pair["checks_byte_identical"])
            self.assertEqual(pair["image"], data["image"])

    def test_solid_mechanism(self):
        spec = json.loads((ROOT / "exports/lamp_spec.json").read_text())
        self.assertEqual(set(spec["poses"]), POSES)
        self.assertEqual(spec["triangle_count"], 7978)
        self.assertAlmostEqual(spec["shade_diameter_m"], 0.1625, places=6)
        for index in (4, 8):
            doc = evidence(f"review/d11/W0{index}-scene")
            self.assertTrue(doc["self_contained"])
            self.assertEqual(doc["active"], "POSE_NEUTRAL")
            self.assertEqual(set(doc["poses"]), POSES - ({"POSE_READ"} if index == 4 else set()))
            for label, p in doc["poses"].items():
                self.assertFalse(p["collisions"] or p["self_intersections"])
                self.assertGreater(p["margin"], 0.059)
                self.assertAlmostEqual(p["diameter"], 0.125 if index == 4 else 0.1625, places=6)
                self.assertEqual(p["triangles"], 7978)
                for k in ROLES:
                    part = p["parts"][k]
                    self.assertTrue(part["solid"])
                    self.assertEqual(part["uv"][0], part["uv"][1])
                fab = p["fabrication"]
                wall = fab["wall"]
                self.assertTrue(wall["open_mouth"] and wall["continuous"])
                self.assertTrue(0.00119 < wall["minimum"] <= wall["maximum"] < 0.00121)
                self.assertAlmostEqual(fab["switch"]["travel"], 0.002, places=6)
                self.assertEqual(fab["switch"]["off"], [0])
                self.assertTrue(fab["incandescent"]["inside"] and fab["incandescent"]["continuous"])
                if index == 8:
                    for a, b in zip(spec["poses"][label]["com_m"], p["com"], strict=True):
                        self.assertAlmostEqual(a, b, places=5)
        self.assertEqual(digest("history/lamp_v1.blend"), evidence("replay")["w04_archive_sha256"])
        old = evidence("review/d11/W04-scene")["poses"]["POSE_NEUTRAL"]["parts"]
        new = evidence("review/d11/W08-scene")["poses"]["POSE_NEUTRAL"]["parts"]
        for key in ROLES - {"shade", "counterweight"}:
            self.assertEqual(old[key]["signature"], new[key]["signature"])
        for key in ("shade", "counterweight"):
            self.assertGreater(new[key]["volume"], old[key]["volume"])

    def test_interchange(self):
        raw = (ROOT / "exports/lamp.glb").read_bytes()
        receipt = evidence("delivery")
        self.assertEqual(sha256(raw).hexdigest(), receipt["glb_sha256"])
        magic, v, total, n, kind = struct.unpack_from("<4sIII4s", raw)
        self.assertEqual((magic, v, total, kind), (b"glTF", 2, len(raw), b"JSON"))
        doc = json.loads(raw[20 : 20 + n])
        self.assertFalse(doc.get("cameras") or doc.get("images"))
        self.assertFalse(any("uri" in b for b in doc["buffers"]))
        self.assertEqual(len(doc["materials"]), 20)
        self.assertEqual(len(doc["meshes"]), 11)
        self.assertEqual(len(doc["skins"]), 1)
        self.assertEqual(len(doc["skins"][0]["joints"]), 6)
        self.assertEqual({act["name"] for act in doc["animations"]}, POSES)
        nodes = {n["name"]: n for n in doc["nodes"] if "mesh" in n}
        self.assertEqual(set(nodes), {PART + r for r in ROLES})
        count = 0
        for name, node in nodes.items():
            weighted = name != PART + "button"
            self.assertEqual(node.get("skin"), 0 if weighted else None)
            for p in doc["meshes"][node["mesh"]]["primitives"]:
                self.assertTrue({"NORMAL", "POSITION", "TEXCOORD_0"} <= p["attributes"].keys())
                if weighted:
                    self.assertTrue({"JOINTS_0", "WEIGHTS_0"} <= p["attributes"].keys())
                count += doc["accessors"][p["indices"]]["count"]
        self.assertEqual(count, 7978 * 3)
        self.assertEqual(
            [
                m["extensions"]["KHR_materials_emissive_strength"]["emissiveStrength"]
                for m in doc["materials"]
                if any(m.get("emissiveFactor", []))
            ],
            [82],
        )
        self.assertEqual(set(receipt["skin_error_mm"]), POSES | {"no_player"})
        self.assertLess(max(max(p.values()) for p in receipt["skin_error_mm"].values()), 0.001)
        reopen = evidence("review/d11/W08-export")
        self.assertEqual(set(reopen["clips"]), POSES)
        self.assertTrue(reopen["clean"])
        for p in reopen["poses"].values():
            self.assertTrue(p["ok"] and all(p["materials"].values()))
            self.assertLess(max(p["surface_error_m"].values()), 0.00005)

    def test_exhibition(self):
        editions = evidence("delivery")["editions"]
        self.assertEqual(set(editions), {"meridian", "mechanism", "reading", "scene"})
        self.assertEqual(len({e["lamp_mesh_uv_finish"] for e in editions.values()}), 1)
        self.assertEqual(len({e["plaque_png_sha256"] for e in editions.values()}), 1)
        for key, entry in editions.items():
            self.assertEqual(digest("scene/" + key + ".blend"), entry["sha256"])
        for folder, n, width in [("plates", 10, 1536), ("previews", 6, 1024)]:
            paths = sorted((ROOT / folder).glob("*.png"))
            self.assertEqual(len({digest(p) for p in paths}), n)
            for path in paths:
                self.assertEqual(png_size(path.read_bytes()), (width, width))
                if folder == "previews":
                    self.assertEqual("sha256:" + digest(path), evidence("renders/" + path.stem)["sha256"])

    def test_movie(self):
        movie = (ROOT / "plates/mechanism.mp4").read_bytes()
        self.assertEqual(movie[4:8], b"ftyp")
        start = movie.index(b"mvhd")
        scale, length = struct.unpack_from(">II", movie, start + 16)
        self.assertEqual(length, 11 * scale)
        self.assertIn(b"avc1", movie)
        stsz = movie.index(b"stsz")
        self.assertEqual(struct.unpack_from(">I", movie, stsz + 12)[0], 264)

    def test_travel(self):
        for edition, count in [("archive", 6), ("final", 12)]:
            study = evidence("travel/" + edition)
            self.assertEqual(len(study["paths"]), count)
            self.assertEqual({p["power"] for p in study["paths"]}, {0, 1})
            for p in study["paths"]:
                self.assertEqual(p["samples"], 241 if p["via"] else 121)
                self.assertEqual(p["intersections"], [])
                self.assertGreater(p["lowest_margin_mm"], 50)
                self.assertLess(p["largest_relative_volume_drift"], 0.0001)
                lo, hi = p["envelope_mm"]
                self.assertTrue(min(lo[:2]) >= -350 and max(hi[:2]) <= 350 and lo[2] >= 0 and hi[2] <= 650)
        self.assertLess(study["direct_example"]["envelope_mm"][0][1], -350)
        tour = study["tour"]
        self.assertEqual((tour["frames"], tour["fps"]), (264, 24))
        self.assertFalse(tour["clearance"]["intersections"])
        self.assertGreater(tour["clearance"]["lowest_margin_mm"], 60)
        self.assertTrue(0 < min(tour["camera_extent"]) < max(tour["camera_extent"]) < 1)


if __name__ == "__main__":
    unittest.main()
