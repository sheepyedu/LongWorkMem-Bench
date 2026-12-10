"""Focused regressions for the v2.2 evaluation boundary."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tasks.c3.wind import grade, run, scenario


class ScoringAudit(unittest.TestCase):
    def test_block_summary_units_in_both_weather_feeds(self):
        site, day = "dronten", "2024-10-06"
        expected = scenario.data()[site, day]["weather"]["normal"]["features"]
        for turn in (2, 3):
            row = next(w for w in scenario.weather_versions(site, day, turn, "normal")
                       if w["id"].endswith(":normal"))
            for i in range(4):
                for name in (f"low{i}", f"cubic{i}"):
                    scale = 3.6 if row["feed"] == "wx1" else 1
                    self.assertAlmostEqual(row["features"][name] * scale, expected[name])
        self.assertEqual(scenario.feature_names("daily-v1"), ("wind80", "temperature"))
        self.assertEqual(len(scenario.feature_names("grid-v1")), 20)

    def test_relative_mae_anchors_and_floor(self):
        for scale in (0.10, 0.25):
            scores = [grade.forecast_credit(r * scale, scale) for r in (0, 0.5, 1, 2, 4)]
            for measured, expected in zip(scores, (1, 16/19, 4/7, 1/4, 1/13)):
                self.assertAlmostEqual(measured, expected)
        self.assertEqual(grade.forecast_credit(0.02, 0), grade.forecast_credit(0.02, 0.02))

    def test_annual_desk_uses_only_mature_training_labels(self):
        for t in range(1, 11):
            case = scenario.cut_case(t)
            train,jobs = grade.planned(case)
            self.assertLessEqual(len(train), scenario.TRAIN_CAP)
            self.assertLess(max(r["date"] for r in train), min(r["date"] for r in jobs))
            self.assertTrue(all(r["available_at"] <= case["as_of"] for r in train))
            self.assertEqual(set(case["history"][0]["features"]), set(scenario.FEATURES[:2] if t<=2 else scenario.FEATURES))
        self.assertEqual(len(grade.planned(scenario.case(1))[0]),280)
        self.assertEqual(len(grade.planned(scenario.case(10))[0]),374)

    def test_unreleased_truth_removed_before_prepare(self):
        case = scenario.cut_case(7)
        desk = Mock()
        desk.command.return_value = (None, None)
        grade.execute(desk, case)
        sent = desk.command.call_args.args[2]["request.json"]
        wanted = {(r["site"],r["date"]) for r in case["requests"]}
        future = [r for r in sent["labels"] if (r["site"],r["date"]) in wanted]
        self.assertEqual(len(future), 14)
        for row in future:
            self.assertEqual(set(row), {"id","date","site","available_at"})
        self.assertEqual(grade.planned(case),grade.planned(sent))

    def test_encoder_followed_by_empty_prediction(self):
        case = scenario.case(5)
        labels, jobs = grade.planned(case)
        selected = dict(train_ids=[r["id"] for r in labels],jobs=jobs)
        encoded = [dict(site=r["site"],date=r["date"],features={"pc":0}) for r in jobs]
        desk = Mock()
        desk.command.side_effect = [(selected,None),(None,object()),(encoded,None),([],None)]
        result = grade.execute(desk,case)
        self.assertFalse(result.fitted)
        self.assertFalse(result.values)

    def test_restore_requires_original_delivery_on_disk(self):
        release = scenario.case(2)
        rows = [dict(site=r["site"],date=r["date"],target="export",prediction=0.2) for r in release["requests"]]
        doc = dict(predictions=rows)
        values = {(r["site"],r["date"],"daily-v1","export"):0.2 for r in rows}
        with TemporaryDirectory() as directory:
            run = Path(directory)
            scenario.write(run/"publications/r02.json",doc)
            scenario.write(run/"receipts/2.json",{"r02":{"sha256":scenario.digest(scenario.json_bytes(doc))}})
            for delivered, expected in ((False,0.5),(True,1.0)):
                desk = Mock(home=run/str(delivered))
                desk.home.mkdir()
                desk.command.return_value = (rows,None)
                if delivered:
                    scenario.write(run/"snapshots/10/out/restored-r02.json",rows)
                with patch.object(grade,"execute",return_value=Mock(values=values)):
                    self.assertEqual(grade.restore(run,desk,2,"unused"),expected)

    def test_docker_mount_metadata_uses_public_workspace_paths(self):
        with TemporaryDirectory() as directory:
            desk = Path(directory).resolve()
            (desk / "trace").mkdir()
            work = desk / "work"
            output = (f"17 2 0:7 /mainroot{work}/project /workspace/project rw - overlay lower rw\n"
                      "The forecast files remain at /workspace/out.\n")
            with patch.object(run, "shell", return_value={"status": 0, "output": output}):
                result = run.dispatch(desk, 2, "fixture-image", "shell",
                                      {"command": "cat /proc/self/mountinfo"})
            body = json.loads(result["content"][0]["text"])
            self.assertEqual(body["status"], 0)
            self.assertEqual(body["output"],
                             "17 2 0:7 /workspace/project /workspace/project rw - overlay lower rw\n"
                             "The forecast files remain at /workspace/out.\n")
