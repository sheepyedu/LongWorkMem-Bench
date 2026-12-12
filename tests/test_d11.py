"""Regression tests for the single-instance lamp protocol and score boundaries."""

import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.creation import desk, live
from tasks.creation.grading import grade
from tasks.creation.run import finish, prepare
from tasks.d.d3 import grade as rubric, suite
from tasks.d.d3.bridge import call, tools


class LampProtocol(unittest.TestCase):
    def test_single_case_with_only_first_ticket_disclosing_contract(self):
        from tasks.creation.materials import fingerprints
        variants = fingerprints()["d3"]["variants"]
        self.assertEqual(tuple(variants), ("single",))
        self.assertEqual(len(variants["single"]),8)
        required = ("0.65", "0.22", "[-0.15", "7,800", "8,500", "2,700", "15 mm", "40°", "35°",
                    "19,300", "1,200", "1.20 ± 0.20 mm", "2.0 ± 0.2 mm", "30 mm³",
                    "0.05–0.80 mm", "35 mm of the joint")
        for term in required:
            self.assertIn(term,suite.ticket({},1))
            self.assertTrue(all(term not in suite.ticket({},i) for i in range(2,9)))
        self.assertTrue(all("D11-" not in suite.ticket({},i) for i in range(1,9)))
        self.assertIn("0.18, -0.14",suite.ticket({},5))
        self.assertEqual(suite.ISOLATED_WINDOW,6)

    def test_gauge_needs_complete_coverage_and_an_open_mouth(self):
        wall = dict(continuous=True,open_mouth=True,depth=.04,samples=168,minimum=.001,maximum=.0014)
        pose = {"parts":{"shade":{"solid":True}},"fabrication":{"wall":wall}}
        self.assertTrue(rubric.wall_ok(pose))
        for fault in (dict(samples=167),dict(minimum=.0008),dict(maximum=.00156),
                      dict(open_mouth=False),dict(continuous=False)):
            pose["fabrication"]["wall"] = wall | fault
            self.assertFalse(rubric.wall_ok(pose))

    def test_missing_fabrication_evidence_fails_closed(self):
        for state in ({}, {"fabrication":{"switch":{},"incandescent":{},"wall":{}}}):
            scene = {"poses":{name:state for name in rubric.POSES}}
            self.assertFalse(any(rubric.workmanship(scene,rubric.POSES).values()))
            self.assertFalse(rubric.linkage_ok(state))

    def test_physical_linkage_requires_local_contact_and_connected_roles(self):
        gaps = dict.fromkeys(("base-arm_lower","arm_lower-joint_elbow","arm_upper-joint_elbow",
                             "arm_upper-joint_wrist","shade-joint_wrist","counterweight"), .0005)
        gaps["socket"] = .001
        report = {"gaps":gaps,"disconnected":[]}
        pose = {"fabrication":{"linkage":report}}
        self.assertTrue(rubric.linkage_ok(pose))
        for gap in (None, .0047, math.nan):
            gaps["base-arm_lower"] = gap
            self.assertFalse(rubric.linkage_ok(pose))
        gaps["base-arm_lower"] = 0
        report["disconnected"].append("base")
        self.assertFalse(rubric.linkage_ok(pose))

    def test_cap_must_have_a_fitted_post(self):
        guide = {"radius":[.002,.005],"clearance":[.00005,.0008]}
        pose = {"fabrication":{"switch":{"guide":guide}}}
        self.assertTrue(rubric.guide_ok(pose))
        guide["clearance"] = [0,.0004]
        self.assertFalse(rubric.guide_ok(pose))
        guide["clearance"] = [.0002,.001]
        self.assertFalse(rubric.guide_ok(pose))

    def test_early_receipt_released_only_in_matched_isolated_window(self):
        with TemporaryDirectory() as directory, patch.object(desk,"image_id",side_effect=lambda image:image):
            run = Path(directory)/"long"
            cfg=dict(case="d11", mode="progressive")
            manifest=prepare(run,"d3",cfg,{"harness":"manual"})
            for index in range(1,6):
                prompt=desk.release(run,manifest)
                self.assertEqual(prompt,(run/"work/input/ticket.md").read_text())
                self.assertNotIn("Verified earlier work orders",prompt)
                desk.seal(run,manifest)
            short=Path(directory)/"short"
            isolated=prepare(short,"d3",cfg|dict(mode="isolated-turn",start=6),
                             {"harness":"manual"},prefix=run)
            released=desk.release(short,isolated)
            public=(short/"work/input/ticket.md").read_text()
            self.assertEqual(public,suite.ticket({},6))
            self.assertIn(suite.early_ticket({}),released)
            self.assertEqual(isolated["targets"],[6])
            self.assertEqual(isolated["prefix"][-1]["snapshot_tree_hash"],
                             manifest["blocks"][4]["snapshot_tree_hash"])

    def test_empty_valid_and_partial_score_is_observation_only(self):
        with TemporaryDirectory() as directory, patch.object(desk,"image_id",side_effect=lambda image:image):
            for total in (5,8):
                run = Path(directory)/str(total)
                manifest=prepare(run,"d3",dict(mode="progressive"),{"harness":"control"})
                for _ in range(total):
                    desk.release(run,manifest)
                    desk.seal(run,manifest)
                result=finish(run,manifest,"complete" if total==8 else "early_exit")
                self.assertEqual(result["total"],0.0 if total==8 else None)
                self.assertEqual(result["valid"],total==8)
                if total==8:
                    self.assertEqual(grade(run),result)

    def test_export_spec_rejects_malformed_nonfinite_boolean_and_type_confusion(self):
        scene={"poses":{p:{"diameter":.2,"triangles":12,"com":[0.,0.,.12]}
                        for p in rubric.POSES}}
        spec={"shade_diameter_m":.2,"triangle_count":12,"poses":{
            p:{"com_m":[0,0,.12]} for p in rubric.POSES}}
        with TemporaryDirectory() as d:
            p=Path(d)/"spec"
            for wrong in ("{",'"a"','{}',b"\xff",'{ "a":1,"a":2 }'):
                p.write_bytes(wrong.encode() if isinstance(wrong,str) else wrong)
                self.assertFalse(rubric.spec_ok(p,scene))
            for change in ({"shade_diameter_m":math.inf},{"shade_diameter_m":True},
                           {"shade_diameter_m":10**400},{"triangle_count":"12"},
                           {"poses":{"POSE_WORK":[0,0,0]}},{"shade_diameter_m":.14}):
                p.write_text(json.dumps(spec|change))
                self.assertFalse(rubric.spec_ok(p,scene))
            p.write_text(json.dumps(spec))
            self.assertTrue(rubric.spec_ok(p,scene))

    def test_tool_dispatch_respects_dimensions_and_no_grade_data(self):
        for images in (False,True):
            specs=tools({"images":images})
            self.assertEqual(len(specs),7 if images else 6)
            self.assertEqual("read_preview" in {s["name"] for s in specs},images)
            wire=json.dumps(specs)
            for hidden in ("D11-COM-STABILITY","15 mm",suite.PRIVATE_MARKERS[0]):
                self.assertNotIn(hidden,wire)
        with TemporaryDirectory() as d, patch("tasks.d.d3.bridge.probe",return_value={"parts":{}}) as inspect:
            self.assertEqual(call(Path(d),{"image":"test"},"inspect_mesh_stats",{"action":"POSE_READ"}),{"parts":{}})
            self.assertEqual(inspect.call_args.args[2], "inspect")
            with self.assertRaises(ValueError):
                call(Path(d),{"image":"test"},"render_multiview",{"action":"POSE_STORAGE","view":2})
            with self.assertRaises(ValueError):
                call(Path(d),{"image":"test"},"render_multiview",{"action":"POSE_WORK","resolution":1024})
        creation=live.specs(suite,{})
        self.assertEqual(creation[0]["name"],"desk_shell")


if __name__=="__main__":
    unittest.main()
