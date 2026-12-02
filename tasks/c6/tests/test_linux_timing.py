import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tasks.c6.linux_timing import EDITION, anchors, memory, reference
from tasks.c6.performance import fraction


class LinuxTimingTests(unittest.TestCase):
    def test_same_machine_anchor(self):
        for metric, raw, rate in (("throughput", 70, 70), ("p99", .02, 50),
                                  ("write_amplification", 4, .25)):
            bounds = anchors(metric, raw)
            self.assertEqual(fraction(rate, bounds), 1)
            self.assertAlmostEqual(fraction(rate / 2, bounds), .5)
            self.assertEqual(fraction(rate / 4, bounds), 0)

    def test_cross_host_and_wrong_workload_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, patch("tasks.c6.linux_timing.hardware", return_value={"daemon":"A"}):
            path = Path(tmp) / "reference.json"
            data = dict(hardware={"daemon":"A"}, edition=EDITION, seconds=1, mib=300, seed=938471,
                        shape="regional-mixed", raw=dict(throughput=70, p99=.02, write_amplification=4))
            path.write_text(json.dumps(data))
            self.assertEqual(reference(path, "image"), data)
            with self.assertRaisesRegex(ValueError,"storage"):
                reference(path,"image",private_volume=True)
            volume_data = data | {"storage":"daemon-volume"}
            path.write_text(json.dumps(volume_data))
            self.assertEqual(reference(path,"image",private_volume=True),volume_data)
            for changed in (dict(hardware={"daemon":"B"}), dict(seed=1), dict(seconds=0),
                            dict(storage="daemon-volume"), dict(storage="unknown")):
                path.write_text(json.dumps(data | changed))
                with self.assertRaises(ValueError):
                    reference(path, "image")

    def test_missing_memory_counter_is_an_environment_error(self):
        with patch("tasks.c6.linux_timing.execute", return_value={"status":0,"stdout":"900\nunder_oom 0\n"}):
            with self.assertRaises(RuntimeError):
                memory("engine")
