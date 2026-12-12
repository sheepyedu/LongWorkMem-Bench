"""D12 regression suite. D12_MATRIX enables the Blender integration checks."""
from copy import deepcopy
import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.creation import desk, live
from tasks.creation.grading import summarize
from tasks.creation.run import prepare
from tasks.d.d4 import checks as c, grade, suite
from tasks.d.d4.calibrate import validate
from tasks.d.d4.compare import score_window
from tasks.d.d4.delivery import has_role, materials_match
from tasks.d.d4.delivery import IDS, catalog_ok, embedded, export_file, image_facts, read_json
from tasks.d.d4.record_codex import body
from tasks.d.d4.tickets import EXAMPLES, STEPS, ticket


class DeskTests(unittest.TestCase):
    def test_single_case(self):
        self.assertEqual(suite.VARIANTS, ("single",))
        self.assertEqual(suite.windows({}), [f"W{i:02d}" for i in range(1, 11)])
        self.assertEqual(suite.ISOLATED_WINDOW, 8)
        for opts in (dict(variant="A"), dict(variant="B"), dict(case="d11"),
                     dict(backend="b1"), dict(mode="one-click"), dict(mode="isolated-turn", start=7)):
            with self.assertRaises(ValueError):
                suite.normalize(dict(mode="progressive", variant="single", backend="b0") | opts)

    def test_sequential_release(self):
        with TemporaryDirectory(prefix="d12-test-") as temp:
            run = Path(temp) / "d12-desk"
            m = prepare(run, "d4", dict(mode="progressive"), {"harness": "manual"})
            prompt = desk.release(run, m)
            self.assertIn(EXAMPLES, prompt)
            self.assertEqual((run / "work/input/ticket.md").read_text(), prompt)
            self.assertEqual(list((run / "work").rglob("*.*")), [run / "work/input/ticket.md"])
            self.assertEqual(suite.early_ticket({}), prompt)
            with self.assertRaises(ValueError):
                desk.release(run, m)

    def test_contract_and_rollback_are_explicit(self):
        brief = ticket({}, 1)
        for phrase in ("exact suffix __prop", "FIG-01__prop", "FIG-01__ring", "FIG-06__case",
                       "Leave the bases untrimmed", "inspect_mesh_stats"):
            self.assertIn(phrase, brief)
        example = next(line for line in brief.splitlines() if line.startswith('{"figures"'))
        self.assertEqual(json.loads(example)["figures"], [
            dict(id=IDS[0], tier="standard", matte_exempt=False, glb="exports/FIG-01.glb")])
        self.assertIn("no base trim", ticket({}, 4))
        self.assertIn("Delete the separate __ring mesh", ticket({}, 8))

    def test_probe_output_validation(self):
        from tasks.d.d4.runtime import measurement

        with TemporaryDirectory(prefix="d12-output-") as d:
            path = Path(d) / "report.json"
            for invalid in ("[]", "null", "{", '{"x": NaN}', '{"x": 1e999}'):
                path.write_text(invalid)
                self.assertIn("error", measurement(path, 0))
            path.write_text('{"ok":true}')
            self.assertEqual(measurement(path, 0), {"ok": True})
            self.assertIn("error", measurement(path, 1))
            self.assertIn("error", measurement(None, 0))

    def test_blindness(self):
        for i in range(1, 11):
            prompt = ticket({}, i)
            for future in range(i+1, 11):
                self.assertNotIn(STEPS[future], prompt)
            if i in (6, 8):
                self.assertNotIn("FIG-", prompt)
            for phrase in (*suite.PRIVATE_MARKERS, "D12-", "0.005", "0.14", "grade.py", "controls.py"):
                self.assertNotIn(phrase, prompt)
                self.assertNotIn(phrase, json.dumps(suite.tools(dict(images=True))))

    def test_tools(self):
        names = {t["name"] for t in suite.tools(dict(images=True))}
        self.assertEqual(names, {"execute_bpy", "inspect_mesh_stats", "get_bounding_box", "ray_probe",
                                 "get_scene_hierarchy", "read_preview", "render_multiview"})
        self.assertNotIn("read_preview", [t["name"] for t in suite.tools({})])
        for params in (dict(subject="chase", view=2), dict(subject="family", view=False),
                       dict(subject="family", resolution=1024), dict(subject="other")):
            with self.assertRaises(ValueError):
                suite.call_tool(Path("."), {"image": "none"}, "render_multiview", params)

    def test_request_recorder(self):
        self.assertIsNone(body("log: ignored"))
        self.assertIsNone(body("codex_http_client::transport: POST to https://host/auth: {}"))
        payload = '{"model":"example","input":[1]}'
        self.assertEqual(body("codex_http_client::transport: POST to https://host/v1/responses: "+payload), payload)

    def test_blank_has_exact_rubric(self):
        checks = grade.rubric(dict(scenes={str(i): {} for i in range(1, 11)}, views={}))
        rows = [r for r in checks if r.weight]
        self.assertEqual(len(rows), 35)
        self.assertEqual(len({(r.window, r.check_id, r.object_id) for r in checks}), len(checks))
        self.assertEqual(sum(r.weight for r in rows if r.passed), 0.)
        self.assertEqual(sum(r.weight for r in rows), 100.)
        self.assertEqual(sum(r.weight for r in rows if r.window == "W08"), 30.)
        self.assertTrue(all(type(r.passed) is bool for r in checks))


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id=k, tier="hidden" if k == IDS[-1] else "standard",
                          glb=k+".glb", matte_exempt=k == IDS[2]) for k in IDS]

    def test_legal_variants(self):
        for prefix in ("", "./", "exports/", "./Exports/", "/workspace/exports/", "exports\\"):
            rows = [dict(r, id=r["id"].lower(), tier=r["tier"].upper(),
                         glb=prefix+r["glb"].upper(), color="#aaa") for r in reversed(self.rows)]
            self.assertTrue(catalog_ok(dict(figures=rows, version=1)))
        self.assertTrue(catalog_ok(dict(figures=self.rows)))

    def test_invalid_types(self):
        for item in (None, True, 3, "", {}, [], [None]*6, self.rows[1:], self.rows*2,
                     self.rows[:5]+[self.rows[0]]):
            self.assertFalse(catalog_ok({"figures": item}))
        for key in self.rows[0]:
            for value in (1, 0, None, [], {}, "false"):
                rows = deepcopy(self.rows)
                rows[0][key] = value
                self.assertFalse(catalog_ok(dict(figures=rows)))
            rows = deepcopy(self.rows)
            del rows[0][key]
            self.assertFalse(catalog_ok(dict(figures=rows)))

    def test_path_and_tier(self):
        for glb in ("../FIG-01.glb", "/FIG-01.glb", "https://host/FIG-01.glb",
                    "exports/./../FIG-01.glb", "FIG-02.glb", "notes/FIG-01.glb", "FIG-01.glb.tmp"):
            self.rows[0]["glb"] = glb
            self.assertFalse(catalog_ok(dict(figures=self.rows)))
        self.rows[0].update(glb="FIG-01.glb", tier="hidden")
        self.assertFalse(catalog_ok(dict(figures=self.rows)))

    def test_malformed_files(self):
        with TemporaryDirectory(prefix="d12-files-") as d:
            work = Path(d)
            folder = work / "exports"
            folder.mkdir()
            path = folder / "catalog.JSON"
            for content in (b"{}", b"\xff", b"[]", b'{"a":1,"a":2}', b"[NaN]", b"[1e999]", b"["*2000):
                path.write_bytes(content)
                self.assertFalse(catalog_ok(read_json(path)))
                self.assertFalse(embedded(path))
                self.assertIsNone(image_facts(path))
            path.write_text(json.dumps(dict(figures=self.rows)), encoding="utf-8-sig")
            self.assertTrue(catalog_ok(read_json(export_file(work, "catalog.json"))))
            (folder / "catalog.json").symlink_to(path)
            self.assertIsNone(export_file(work, "catalog.json"))

    def test_malformed_glb(self):
        from struct import pack
        with TemporaryDirectory(prefix="d12-glb-") as d:
            path = Path(d)/"broken.glb"
            for info in ("[]", "{}", "null", "7", '{"nodes":[{}]}', '{"meshes":[1],"nodes":false}'):
                path.write_bytes(pack("<4sIII4s", b"glTF", 2, 20+len(info), len(info), b"JSON")+info.encode())
                self.assertFalse(embedded(path))

    def test_glb_reserved_names(self):
        for name in ("case", "FIG-06__case", "fig-06__CASE.001", "FIG-06__case_shell"):
            self.assertTrue(has_role(name, "case"))
        for name in ("FIG-06__showcase", "FIG-06__staircase", "FIG-06__casement"):
            self.assertFalse(has_role(name, "case"))
        self.assertFalse(has_role("FIG-03__ringlet", "ring"))

    def test_material_slots_are_distinct_and_can_be_reordered(self):
        def mat(red):
            return {"Base Color": [red, .5, .5], "Roughness": .4, "Metallic": .5}

        slots = [dict(values=mat(.21)), dict(values=mat(.18))]
        # Both can match the first slot. Only the first can match the second.
        self.assertTrue(materials_match(slots, [mat(.20), mat(.24)]))
        self.assertTrue(materials_match(slots, [mat(.24), mat(.20)]))
        self.assertFalse(materials_match(slots, [mat(.20), mat(.90)]))
        self.assertFalse(materials_match(slots, [mat(.20)]))

    def test_material_boundaries(self):
        self.assertTrue(c.color({"Base Color": [.72, .78, .74]}, c.CELADON, .14))
        self.assertFalse(c.color({"Base Color": [.7201, .78, .74]}, c.CELADON, .14))
        self.assertFalse(c.color({}, c.CELADON, .14))


MATRIX = os.environ.get("D12_MATRIX")


@unittest.skipUnless(MATRIX, "Set D12_MATRIX to the six sealed controls")
class BlenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_dir = Path(MATRIX) / "d12-reference"
        cls.evidence = desk.read(cls.run_dir / "review/d12/evidence.json")

    def setUp(self):
        self.data = deepcopy(self.evidence)
        self.scenes = self.data["scenes"]

    def test_all_controls(self):
        for name in suite.CONTROLS:
            run = Path(MATRIX)/("d12-"+name)
            desk.verify(run, desk.load(run))
            validate(run, name)

    def test_every_check_and_dimension(self):
        rows = grade.rubric(self.data)
        self.assertTrue(all(check.passed for check in rows))
        self.assertEqual(summarize(suite.windows({}), rows)[0], dict(
            geometry_and_editability=30, datablock_architecture=12, targeted_revision=24,
            protected_exhibits=14, history=10, visual_delivery=4, interchange=6))

    def test_material_pointer_and_isolation(self):
        s = self.scenes["6"]
        self.assertTrue(c.shared(s))
        value = c.sole(c.figure(s, IDS[0]), "head")
        value["id"] = 9001
        self.assertEqual(value["name"], "MAT_STD_VINYL")
        self.assertFalse(c.shared(s))
        value["id"] = s["master"]
        for role in c.SKIN:
            c.sole(c.figure(s, c.MATTE), role)["id"] = s["master"]
        self.assertFalse(c.shared(s))

    def test_surface_thresholds(self):
        s = self.scenes["6"]
        a, b = [c.figure(s, k) for k in (c.MATTE, c.HIDDEN)]
        for target, role, key, threshold, check in (
                (a, "head", "Roughness", .62, c.matte), (b, "body", "Metallic", .85, c.hidden),
                (b, "eye_l", "Emission Strength", .40, c.hidden)):
            values = c.sole(target, role)["values"]
            values[key] = threshold
            self.assertTrue(check(target))
            values[key] -= .00001
            self.assertFalse(check(target))
            values[key] = threshold
        values = c.sole(c.figure(s, IDS[0]), "body")["values"]
        values["Roughness"] = .22
        self.assertTrue(c.glaze(s))
        values["Roughness"] += .00001
        self.assertFalse(c.glaze(s))

    def test_ring_and_yaw(self):
        old, new = self.scenes["7"], self.scenes["8"]
        self.assertTrue(c.yaw(old, new))
        self.assertTrue(c.rollback(old, new))
        c.figure(old, IDS[0])["rig"]["deforms"] = False
        self.assertFalse(c.yaw(old, new))
        c.figure(old, IDS[0])["rig"]["deforms"] = True
        c.figure(new, c.MATTE)["parts"]["body"]["signature"] = "moved"
        self.assertFalse(c.yaw(old, new))
        c.figure(new, c.HIDDEN)["parts"].pop("case")
        self.assertFalse(c.rollback(old, new))

    def test_partial_replay_is_cut_at_eight(self):
        expected = score_window(self.scenes)
        self.assertEqual(sum(expected.values()), 30)
        self.scenes["10"]["figures"][IDS[1]]["parts"]["prop"]["signature"] = "moved"
        self.assertEqual(score_window(self.scenes), expected)
        final = next(r for r in grade.rubric(self.data) if r.check_id == "D12-PROTECT-UNTARGETED")
        self.assertFalse(final.passed)
        self.scenes["8"]["figures"][IDS[1]]["parts"]["prop"]["signature"] = "moved"
        self.assertEqual(sum(score_window(self.scenes).values()), 26)
        self.scenes["7"]["figures"][IDS[1]]["parts"].pop("ring")
        with self.assertRaisesRegex(ValueError, "W07"):
            score_window(self.scenes)
        del self.scenes["8"]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            score_window(self.scenes)

    def test_reserved_suffixes_and_signed_lineup(self):
        new, old = self.scenes["8"], self.scenes["7"]
        new["names"].append("FIG-01__ringlet")
        self.assertTrue(c.rollback(old, new))
        parts = new["figures"][c.MATTE]["parts"]
        parts["trim"] = dict(old["figures"][c.MATTE]["parts"]["ring"], signature="repainted")
        self.assertFalse(c.rollback(old, new))
        del parts["trim"]
        new["names"].append("fig-01__ring.001")
        self.assertFalse(c.rollback(old, new))
        archive, opening = self.data["archive"]["scene"], self.scenes["4"]
        archive["names"].append("FIG-03__ringlet")
        self.assertTrue(grade.archive_ok(archive, opening))
        archive["names"].append("FIG-07")
        self.assertFalse(grade.archive_ok(archive, opening))
        archive["names"].pop()
        for scene in (archive, opening):
            for material in c.finishes(c.figure(scene, c.MATTE)):
                material["Base Color"] = [.3, .1, .1]
        self.assertFalse(grade.archive_ok(archive, opening))

    def test_initial_seat_must_be_neutral(self):
        for key in (c.MATTE, IDS[0]):
            scene = self.scenes["4"]
            c.figure(scene, key).update(face=18, rig={"yaw": 18})
            self.assertFalse(c.seat(scene, key))
            self.assertEqual(c.seat(scene, key, final=True), key == c.MATTE)

    def test_mutations(self):
        for key, action in (
            ("ARCHIVE-REOPEN", lambda d: d["archive"].update(same=False)),
            ("ARCHIVE-INTEGRITY", lambda d: d["archive"]["scene"]["names"].append("FIG-04__ring")),
            ("STUDIO-PREVIEWS", lambda d: d["views"]["9"].clear()),
            ("STUDIO-PREVIEWS", lambda d: d["views"].clear()),
            ("STUDIO-PREVIEWS", lambda d: d["views"].pop("10")),
            ("STUDIO-PREVIEWS", lambda d: d["views"].update({"9": {str(i): True for i in range(6)}})),
            ("PROTECT-UNTARGETED", lambda d: d["scenes"]["10"]["figures"]["FIG-02"]["parts"]["prop"].update(signature="changed")),
            ("GLB-CATALOG", lambda d: d["imports"][IDS[5]]["parts"].update(case={})),
        ):
            data = deepcopy(self.evidence)
            action(data)
            failed = [r.check_id for r in grade.rubric(data) if r.weight and not r.passed]
            self.assertIn("D12-"+key, failed)

    def test_budget_and_contacts(self):
        fig = c.figure(self.scenes["10"], IDS[0])
        part = fig["parts"]["prop"]
        part["triangles"] += 3500-sum(item["triangles"] for item in fig["parts"].values())
        self.assertTrue(c.topology(fig))
        part["triangles"] += 1
        self.assertFalse(c.topology(fig))
        fig["contacts"][0] = .005
        fig["overlaps"]["prop"]["head"] = .005
        self.assertTrue(c.contact(fig))
        fig["overlaps"]["prop"]["head"] = .005001
        self.assertFalse(c.contact(fig))

    def test_missing_product(self):
        for n in self.scenes:
            data = deepcopy(self.evidence)
            data["scenes"][n]["figures"].pop(IDS[0])
            self.assertFalse(all(x.passed for x in grade.rubric(data)))

    def test_docker_public_tools(self):
        config = dict(image=suite.IMAGE, images=True)
        with TemporaryDirectory(prefix="d12-public-") as temp:
            run = Path(temp)
            desk.freeze(self.run_dir / "snapshots/9", run / "work")
            stats = suite.call_tool(run, config, "inspect_mesh_stats", {"root": "FIG-01"})
            self.assertEqual(stats["parts"]["FIG-01__head"]["material_names"], ["MAT_STD_VINYL"])
            self.assertNotIn("signature", json.dumps(stats))
            self.assertIn("objects", suite.call_tool(run, config, "get_scene_hierarchy", {}))
            self.assertIn("bounds", suite.call_tool(run, config, "get_bounding_box", {"name":"FIG-01__head"}))
            self.assertTrue(suite.call_tool(run, config, "ray_probe", dict(
                origin=[0, 0, 1], direction=[0, 0, -1], distance=2))["hit"])
            reply = suite.call_tool(run, config, "execute_bpy", {"code": """
import os, bpy
from pathlib import Path
assert not bpy.context.preferences.filepaths.use_scripts_auto_execute
assert set(p.name for p in Path('/scripts').iterdir()) == {'agent.py'}
assert set(os.listdir('/sys/class/net')) == {'lo'}
assert not any('KEY' in k or 'TOKEN' in k for k in os.environ)
assert not any(Path('/workspace', name).exists() for name in ('review','receipts','checks.csv','trace'))
print('isolated')
"""})
            self.assertEqual(reply["status"], 0, reply)
            self.assertIn("isolated", reply["output"])
            result = live.execute(run, suite, config, "cat /proc/net/dev; grep -E 'CapEff|CapBnd|NoNewPrivs' /proc/self/status")
            self.assertEqual(result["status"], 0)
            self.assertIn("lo:", result["output"])
            self.assertNotIn("eth", result["output"])
            self.assertEqual(result["output"].count("0000000000000000"), 2)
            self.assertIn("NoNewPrivs:\t1", result["output"])
            opts = dict(subject="family", view=0)
            self.assertEqual(suite.call_tool(run, config, "render_multiview", opts)["status"], 0)
            self.assertEqual(suite.call_tool(run, config, "read_preview", opts)["mimeType"], "image/png")

    def test_preservation_tracks_actual_accessories(self):
        # A submitted multi-part detail has a noncanonical name from the start.
        # Geometry must still fail. Preservation requires every submitted mesh.
        key = IDS[3]
        for i, scene in [*self.scenes.items(), ("4", self.data["archive"]["scene"])]:
            if int(i) >= 3:
                parts = c.figure(scene, key)["parts"]
                parts["detail"] = parts.pop("prop")
        delivered = self.data["imports"][key]["parts"]
        delivered[key+"__detail"] = delivered.pop(key+"__prop")
        def failed():
            return {r.check_id for r in grade.rubric(self.data) if r.weight and not r.passed}
        self.assertEqual(failed(), {"D12-FIG-PROPORTION-PROP", "D12-FIG-TOPO-UV", "D12-FIG-CONTACT"})
        self.data["archive"]["scene"]["figures"][key]["parts"].pop("detail")
        self.scenes["8"]["figures"][key]["parts"]["detail"]["signature"] = "changed"
        self.scenes["9"]["figures"][key]["parts"]["detail"]["visible"] = False
        delivered.pop(key+"__detail")
        self.assertTrue({"D12-GLB-CATALOG", "D12-STUDIO-PREVIEWS", "D12-ARCHIVE-INTEGRITY",
                         "D12-PROTECT-UNTARGETED"} <= failed())

    def test_missing_subject_is_not_unchanged(self):
        for parts in ({}, {"prop": {}}, {k: {} for k in c.ROLES - {"prop"}},
                      {k: {} for k in c.ROLES - {"head"}}):
            self.assertFalse(c.subject_present(parts))

    def test_resave_requires_original_receipt_and_exact_pixels(self):
        from tasks.d.d4.witness import pixels, witnessed
        from unittest.mock import Mock
        path = self.run_dir / "snapshots/9/previews/family-00.png"
        receipt = desk.read(self.run_dir / "sealed-evidence/9/receipts/renders/family-00.json")
        def check(record, cache, renderer):
            return witnessed(self.run_dir, path, record, "family", 0, None, cache, renderer)
        renderer = Mock(return_value=pixels(path))
        self.assertTrue(check(receipt, {}, renderer))
        renderer.assert_not_called()
        resave = dict(receipt, scene=desk.digest(b"saved again"))
        for changed in (None, {}, dict(resave, scene=None), dict(resave, view=1),
                        dict(resave, subject="chase"), dict(resave, sha256=desk.digest(b"replaced"))):
            self.assertFalse(check(changed, {}, renderer))
        renderer.assert_not_called()
        cache = {}
        self.assertTrue(check(resave, cache, renderer))
        self.assertTrue(check(resave, cache, renderer))
        renderer.assert_called_once()
        self.assertFalse(check(resave, {}, Mock(return_value=desk.digest(b"different pixels"))))
        self.assertFalse(check(resave, {}, Mock(return_value=None)))

    def test_recheck_rejects_wrong_protocol_and_writing_inside_run(self):
        from tasks.d.d4.regrade import regrade, verified_source
        with self.assertRaises(ValueError):
            regrade(self.run_dir, self.run_dir / "another")
        with TemporaryDirectory(prefix="d12-history-") as temp:
            run = Path(temp)
            manifest = desk.read(self.run_dir / "manifest.json")
            desk.write(run / "manifest.json", dict(manifest, scoring_version="other"))
            with self.assertRaises(ValueError):
                verified_source(run)
            desk.write(run / "manifest.json", dict(manifest, scoring_version="blindbox-family-score/1", task="d3"))
            with self.assertRaises(ValueError):
                verified_source(run)
