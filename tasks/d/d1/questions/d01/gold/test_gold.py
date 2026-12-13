"""Fast package checks for the published D01 reference. No Blender dependency."""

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


class FolioTest(unittest.TestCase):
    def test_receipts(self):
        gold = evidence("grade")
        self.assertTrue(gold["valid"])
        self.assertEqual(gold["total"], 100)
        self.assertEqual(gold["memory_diagnostics"]["retention_auc"], 1)
        with (ROOT / "evidence/checks.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 33)
        self.assertEqual(sum(float(row["weight"]) > 0 for row in rows), 21)
        self.assertTrue(all(row["status"] == "pass" for row in rows))
        self.assertAlmostEqual(sum(float(row["awarded"]) for row in rows), 100)
        replay = evidence("replay")
        self.assertEqual(replay["prefix"], replay["stages"][-1]["snapshot_tree_hash"])
        self.assertFalse(replay["prefix_integrity_faults"])
        self.assertEqual(evidence("prefix")["observed_points"], 20.8)
        for name, score in {
            "gold": 100,
            "blank": 0,
            "reference": 100,
            "flat-card-shortcut": 0,
            "floating-or-clipping": 87.9,
        }.items():
            pair = replay["comparison"][name]
            self.assertEqual((pair["host_score"], pair["docker_score"]), (score, score))
            self.assertTrue(pair["checks_byte_identical"])

    def test_glb(self):
        raw = (ROOT / "exports/cat.glb").read_bytes()
        receipt = evidence("glb")
        self.assertEqual(sha256(raw).hexdigest(), receipt["glb_sha256"])
        magic, v, total, n, kind = struct.unpack_from("<4sIII4s", raw)
        self.assertEqual((magic, v, total, kind), (b"glTF", 2, len(raw), b"JSON"))
        g = json.loads(raw[20 : 20 + n])
        binary = raw[28 + n :]
        self.assertNotIn("cameras", g)
        self.assertEqual(len(g["meshes"]), 17)
        self.assertTrue(all(node.get("skin") == 0 for node in g["nodes"] if "mesh" in node))
        joints = {g["nodes"][i]["name"] for i in g["skins"][0]["joints"]}
        self.assertTrue({"head", "tail"} <= joints)
        self.assertEqual(len(joints), 27)

        def vectors(idx):
            header = g["accessors"][idx]
            view = g["bufferViews"][header["bufferView"]]
            start = view.get("byteOffset", 0) + header.get("byteOffset", 0)
            fmt = (
                "<"
                + {
                    "VEC3": "3f",
                    "VEC4": "4f",
                    "SCALAR": {5121: "B", 5123: "H", 5125: "I"}.get(header["componentType"]),
                }[header["type"]]
            )
            stride = view.get("byteStride", struct.calcsize(fmt))
            return [struct.unpack_from(fmt, binary, start + i * stride) for i in range(header["count"])]

        count = 0
        for mesh in g["meshes"]:
            for p in mesh["primitives"]:
                self.assertEqual(p.get("mode", 4), 4)
                self.assertTrue({"TEXCOORD_0", "NORMAL", "JOINTS_0", "WEIGHTS_0"} <= p["attributes"].keys())
                indices = [v[0] for v in vectors(p["indices"])]
                count += len(indices)
                normals = vectors(p["attributes"]["NORMAL"])
                for i in range(0, len(indices), 3):
                    a, b, c = indices[i : i + 3]
                    self.assertEqual(normals[a], normals[b])
                    self.assertEqual(normals[a], normals[c])
                for group in vectors(p["attributes"]["WEIGHTS_0"]):
                    self.assertGreaterEqual(min(group), 0)
                    self.assertAlmostEqual(sum(group), 1, places=5)
        self.assertEqual(count, 2944 * 3)
        self.assertLessEqual(count, 3000 * 3)
        self.assertEqual(len(g["images"]), 10)
        for image in g["images"]:
            view = g["bufferViews"][image["bufferView"]]
            start = view.get("byteOffset", 0)
            data = binary[start : start + view["byteLength"]]
            self.assertEqual(sha256(data).hexdigest(), receipt["packed_png_sha256"][image["name"]])
            self.assertTrue(all(png_size(data)))

    def test_blender_and_delivery(self):
        receipt = evidence("delivery")
        scenes = receipt["scenes"]
        self.assertEqual(set(scenes), {"scene", "folio"})
        self.assertEqual(
            scenes["scene"]["positions_indices_uv_sha256"], scenes["folio"]["positions_indices_uv_sha256"]
        )
        for stem, info in scenes.items():
            self.assertEqual(info["png_count"], 10)
            self.assertEqual(info["flat_mesh_count"], 17)
            self.assertEqual(
                sha256((ROOT / "scene" / (stem + ".blend")).read_bytes()).hexdigest(), info["file_sha256"]
            )
        self.assertEqual(receipt["glb_sha256"], evidence("glb")["glb_sha256"])
        self.assertEqual(set(receipt["mesh_nodes"]), set(evidence("replay")["topology"]))
        self.assertEqual(receipt["no_bone_shapes"]["mesh_count"], 17)
        self.assertEqual(receipt["no_bone_shapes"]["bone_displays"], [])
        for mode in ("default", "no_bone_shapes"):
            rec = receipt[mode]
            self.assertEqual(rec["bones"], 27)
            self.assertGreater(min(rec["movement_mm_at_0_15_rad"].values()), 10)
            self.assertEqual(rec["mesh_count"], 17 + len(rec["bone_displays"]))

    def test_stills(self):
        images = set()
        for i in range(8):
            data = (ROOT / "previews" / f"view-{i:02}.png").read_bytes()
            self.assertEqual(png_size(data), (1024, 1024))
            images.add(sha256(data).digest())
        for name in ("folio", "storytime", "cameo", "bookplate", "stacks", "sunbeam", "process"):
            data = (ROOT / "plates" / f"{name}.png").read_bytes()
            self.assertEqual(png_size(data), (2560, 1001) if name == "process" else (1536, 1536))
            images.add(sha256(data).digest())
        self.assertEqual(len(images), 15)

    def test_form_and_motion(self):
        replay = evidence("replay")
        for mesh in replay["topology"].values():
            self.assertEqual(mesh["nonmanifold"] + mesh["inconsistent"], 0)
            self.assertGreater(mesh["volume"], 0)
            self.assertTrue(mesh["uv"])
            self.assertEqual(mesh["components"], 1)
            self.assertEqual(mesh["flat_ratio"], 1)
        self.assertEqual(sum(m["triangles"] for m in replay["topology"].values()), 2944)
        for key in ("ear_l", "ear_r"):
            mesh = replay["topology"]["cat__root__" + key]
            self.assertLess(mesh["forward_z"], sum(p[2] for p in mesh["bounds"]) / 2)
        stages = replay["stages"]
        self.assertEqual([s["window"] for s in stages], [f"W{i:02}" for i in range(1, 6)])
        for s in stages:
            self.assertEqual(s["awarded"], s["possible"])
            self.assertFalse(s["integrity_faults"])
        for filename, digest in replay["sealed_docker_replay"].items():
            self.assertEqual(sha256((ROOT / "evidence" / filename).read_bytes()).hexdigest(), digest)
        for pose in evidence("fit").values():
            self.assertEqual(len(pose["parts"]), 17)
            self.assertFalse(any(x["self_intersections"] for x in pose["parts"].values()))
            for k, v in pose["parts"].items():
                self.assertGreater(v["min_triangle_uv_area"], 0)
                if k.startswith("paw_"):
                    self.assertLessEqual(abs(v["z_mm"][0]), 0.001)
        motion = evidence("motion")
        self.assertEqual(motion["frames"], 65)
        self.assertTrue(motion["returned_to_neutral"])
        self.assertEqual(motion["nonadjacent_self_intersections"] + motion["unexpected_contact_changes"], 0)
        for k in ("tail", "head"):
            self.assertGreater(motion["peak_vertex_motion_mm"][k], 10)


if __name__ == "__main__":
    unittest.main()
