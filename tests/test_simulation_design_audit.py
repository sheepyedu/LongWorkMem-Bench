import json
import unittest

from scripts import simulation_design_audit as audit


class SimulationDesignAudit(unittest.TestCase):
    def test_covers_each_task_once(self):
        self.assertEqual([p.__name__ for p in audit.PROBES], [f"s{i}" for i in range(1, 18)])

    def test_live_catalogues(self):
        for task, flags, names in (
            ("s5", ["--semantic", "http://localhost", "fixture"],
             {"practice", "look", "act", "notes", "files"}),
            ("s6", ["http://localhost", "fixture", "--festival"],
             {"look", "inspect", "history", "notes", "act", "list_files", "read_file"}),
        ):
            with self.subTest(task=task):
                self.assertCountEqual(audit.tools(task, flags), names)

    def test_measurements_report_values_without_prescribing_a_score(self):
        four = audit.s4()
        self.assertEqual(four["delta"], four["after"] - four["before"])
        eleven = audit.s11()
        self.assertGreater(eleven["decisions"], 0)
        self.assertLessEqual(eleven["majority_by_shape"], eleven["decisions"])
        self.assertLessEqual(eleven["pure_shapes"], eleven["shapes"])
        twelve = audit.s12()
        self.assertEqual(len(twelve["parity_matches"]), 4)
        for count in twelve["parity_matches"].values():
            self.assertTrue(0 <= count <= twelve["ordinary_per_seed"])
        json.dumps([four, eleven, twelve], allow_nan=False)
