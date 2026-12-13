import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import queue_extension, variance_batch


class RankLabQueue(unittest.TestCase):
    def test_sixteen_five_order_sessions(self):
        self.assertEqual([n for task,n in variance_batch.jobs() if task=="c7"], list(range(1,17)))
        self.assertEqual(variance_batch.TURNS["c7"],5)
        self.assertEqual(queue_extension.PREDECESSORS["c7"],("s7-status.json",208))

    def test_unvalidated_cpu_retains_queued_slots(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(queue_extension,"claim") as claim:
            root=Path(tmp)
            self.assertFalse(queue_extension.execute(root, {"task":"c7","controls":tmp}, "tail"))
            claim.assert_not_called()


class ControlAdmission(unittest.TestCase):
    def test_validation_binds_results_to_profile(self):
        import hashlib
        from tasks.c7.native_cpu import ready

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profile = root/"profile.json"
            variance_batch.save(profile, {"cores": [0, 1]})
            proof = root/"validated.json"
            proof.write_text("{")
            self.assertFalse(ready(root))
            stages = [dict(stage=i, capability_pass=4, performance_correct=3) for i in range(1, 6)]
            record = dict(stages=stages, units=35, replay=31,
                          profile_sha256=hashlib.sha256(profile.read_bytes()).hexdigest())
            variance_batch.save(proof, record)
            self.assertTrue(ready(root))
            variance_batch.save(proof, dict(record, stages=stages[:-1]))
            self.assertFalse(ready(root))
            variance_batch.save(proof, record)
            variance_batch.save(profile, {"cores": [2, 3]})
            self.assertFalse(ready(root))
            with patch.object(queue_extension, "claim") as claim:
                self.assertFalse(queue_extension.execute(root, {"task": "c7", "controls": tmp}, "tail"))
                claim.assert_not_called()

    def test_native_options_remain_before_image(self):
        from scripts.variance_docker import parse
        flags = ["--cpus", "1", "--cpuset-cpus", "6", "--memory-swap=110m", "--name", "worker"]
        self.assertEqual(parse(flags + ["runtime", "python"]), (flags, None, None, "runtime", ["python"]))

    def test_no_controls_leave_direct_slots_queued(self):
        import os
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True), \
                patch.object(variance_batch, "jobs", return_value=(("c7", 1),)), \
                patch.object(variance_batch.subprocess, "check_output", return_value="revision"), \
                patch.object(variance_batch.subprocess, "run") as launch, patch.object(variance_batch.time, "sleep"):
            variance_batch.supervise(Path(tmp))
            launch.assert_not_called()
            self.assertEqual(variance_batch.read_job(Path(tmp), "c7", 1)["status"], "queued")

    def test_recompute_published_native_control(self):
        import json
        from tasks.c7.batch import grade
        root = Path(__file__).resolve().parents[1]
        lab = root / "tasks/c7"
        control = json.loads((root / "docs/results/qwen-flash-variance-20261129/c7-x86-native-control.json").read_bytes())
        card = json.loads((lab / "judge/scorecard.json").read_bytes())
        stages = {name: stage for group in ("cases", "contracts") for stage, name, *_ in card[group]}
        self.assertEqual(len(control["units"]), 35)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "grades").mkdir()
            for row in control["units"]:
                unit, = row["cases"] + row["contracts"]
                name = unit["name"]
                self.assertEqual(row["nativeCPU"]["architecture"], control["architecture"])
                self.assertEqual([int(row["nativeCPU"][k]) for k in ("workerCPU", "judgeCPU")],
                                 control["cpuAffinity"])
                self.assertTrue(unit["correct"])
                if row["cases"]:
                    self.assertEqual(len(unit["pairs_ms"]), 12)
                (work / "grades" / f"r{stages.pop(name)}-{name}.json").write_text(json.dumps(row))
            self.assertFalse(stages)
            # The validator calls grade before it can create validated.json.
            variance_batch.save(work / "profile.json", {"cpu": "test", "architecture": control["architecture"]})
            summary = grade(work, work, work / "anchor", run_judge=False)
            self.assertAlmostEqual(summary["total"], control["score"])
            self.assertEqual(summary["units"], 35)
            self.assertFalse((work / "validated.json").exists())
            audit = json.loads((work / "audit/score-recompute.json").read_bytes())
            self.assertAlmostEqual(sum(x["recomputed"] for x in audit), control["score"])
