import json
from pathlib import Path
from tempfile import TemporaryDirectory
from runpy import run_path
import unittest

from tasks.c8.edition import SCORING, WEIGHTS
try:
    from tasks.c8.claude import ALLOWED, MODEL, boundary
    from tasks.c8.judge.dispatch import TRIALS
    from tasks.c8.judge.frontier import derive, digest, settlement
except ModuleNotFoundError as exc:
    if exc.name not in ("numpy","pandas","pandapipes","pandapower","lightsim2grid"):
        raise
    derive=None


@unittest.skipUnless(derive,"needs the physical runtime")
class FieldQualification(unittest.TestCase):
    def setUp(self):
        directory=TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        (self.root/"manifest.json").write_text("[]")
        self.record={"version":SCORING,"tip":"test","cases":digest(self.root/"manifest.json"),
                     "total":100.,"points":WEIGHTS.copy(),"adaptation":{"forecast_points":3.,"utility_fraction":[1.,1.]},
                     "trials":[{"trial":t.name,"safety":"normal","completed":t.horizon,"points":t.weight} for t in TRIALS]}
        self.record_file(self.record)
        self.rows=[{"group":"I6","observed_onset":5 if i%2 else None,"reported_onset":5 if i%2 else None} for i in range(16)]
        (self.root/"prediction.json").write_text(json.dumps({"cases_detail":self.rows}))
        for name in ("engineering","history"):
            (self.root/(name+".json")).write_text("{}")
        self.limits=derive(self.root,self.root)

    def record_file(self,r):
        (self.root/"score.json").write_text(json.dumps(r))

    def test_independence_and_each_safety_gate_after_scaling(self):
        with self.assertRaises(ValueError):
            settlement(self.root,self.limits)
        self.record["cases"]="independent"
        for outcome,factor in (("local_trip",.75),("cascading_outage",0.),("heat_supply_loss",0.)):
            t=TRIALS[0]
            self.record["trials"][0].update(safety=outcome,points=t.weight*factor)
            self.record_file(self.record)
            got=settlement(self.root,self.limits)
            self.assertEqual(got["trials"][t.name],t.weight*factor)
            self.assertEqual(got["points"]["H2"],4.)

    def test_a_false_warning_or_missing_cold_gain_cannot_reach_full(self):
        self.record["cases"]="independent"
        self.record["adaptation"]["forecast_points"]=0
        self.record_file(self.record)
        self.rows[0]["reported_onset"]=4
        (self.root/"prediction.json").write_text(json.dumps({"cases_detail":self.rows}))
        result=settlement(self.root,self.limits)
        self.assertEqual(result["points"]["I6"],5*15/16)
        self.assertEqual(result["points"]["E3"],1.5)

    def test_boundary_accepts_one_station_tool_and_rejects_private_fields(self):
        body={"model":MODEL,"tools":[{"function":{"name":next(iter(ALLOWED))}}],"messages":[]}
        boundary(json.dumps(body).encode())
        for change in ({"model":"elsewhere"},{"tools":[{"function":{"name":"unlisted"}}]},
                       {"messages":[{"content":"sectortwin-score/example"}]}):
            with self.assertRaises(ValueError):
                boundary(json.dumps(body|change).encode())


class PublicReleaseCheck(unittest.TestCase):
    def test_both_public_paths_and_missing_changed_or_removed_files(self):
        checker = Path(__file__).resolve().parents[1] / "public/tools/check-release.py"
        check = run_path(str(checker))["check_files"]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "plant_agent"
            package.mkdir()
            (package / "dispatch.py").write_text("first")
            seal = root / ".twin/releases/first.json"
            seal.parent.mkdir(parents=True)
            old = check(root, []) | {"retired.py": "removed"}
            seal.write_text(json.dumps({"sealed_round": 1, "file_sha256": old}))
            with self.assertRaisesRegex(ValueError, "unchanged"):
                check(root, ["plant_agent/dispatch.py"])
            (package / "dispatch.py").write_text("second")
            (package / "replay.py").write_text("first")
            self.assertEqual(check(root, ["dispatch.py", "plant_agent/dispatch.py", "./plant_agent/replay.py", "retired.py"]), check(root, []))
            with self.assertRaisesRegex(ValueError, "absent"):
                check(root, ["plant_agent/unknown.py"])
