"""Boundary fixtures for the evaluator, independent of candidate code and large generators."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CRAFT = "10000 9000 100 100 2 1 0 80 40 9000 10"


class Physics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.verifier = cls.root / "verify"
        cc = shutil.which("c++")
        if not cc:
            raise RuntimeError("C++17 compiler required")
        subprocess.run([cc, "-std=c++17", "-pedantic-errors", "-O2", ROOT / "author/verifier.cpp",
                        "-o", cls.verifier], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_plan(self, windows, plan=None, *, fleet=(CRAFT, CRAFT), jobs=("17 4 200 1",),
                 locks=(), cancelled=(), text=None):
        src = self.root / "mission"
        src.write_text("\n".join([
            f"ORBIT1 200 1 {len(fleet)} {len(jobs)} {len(windows)} {len(locks)} {len(cancelled)}",
            *fleet, *jobs, *windows, " ".join(map(str, locks)), " ".join(map(str, cancelled))]))
        ids = list(range(len(windows))) if plan is None else plan
        candidate = self.root / "plan"
        candidate.write_text(text if text is not None else f"PLAN1 {len(ids)} " + " ".join(map(str, ids)))
        p = subprocess.run([self.verifier, src, candidate], capture_output=True, text=True, check=True)
        return json.loads(p.stdout)

    def test_fifo_and_fragmented_relay(self):
        windows = ["I 0 0 2 4 0 0 2 4", "I 0 1 4 6 0 0 2 4", "X 0 1 9 10 0 0 2 6",
                   "G 1 0 10 12 0 0 2 5", "G 0 0 25 26 0 0 2 2", "G 1 0 34 35 0 0 2 2"]
        jobs = ("17 4 200 1", "23 4 200 1")
        self.assertEqual(self.run_plan(windows, jobs=jobs)["value"], 40)
        self.assertEqual(self.run_plan(windows, [0,1,2,3,4], jobs=jobs)["value"], 17)
        self.assertEqual(self.run_plan(windows, jobs=("17 4 11 1","23 4 34 1"))["value"], 0)

    def test_stereo_boundary_and_distinct_spacecraft(self):
        windows = ["I 0 0 2 3 0 0 2 4", "I 1 0 92 93 0 0 2 4", "G 0 0 95 96 0 0 2 4",
                   "G 1 0 97 98 0 0 2 4"]
        stereo = ("17 4 200 2",)
        self.assertEqual(self.run_plan(windows,jobs=stereo)["value"], 17)
        windows[1] = "I 1 0 93 94 0 0 2 4"
        self.assertEqual(self.run_plan(windows,jobs=stereo)["value"], 0)
        windows[1] = "I 0 0 92 93 0 0 2 4"
        windows[2] = "G 0 0 95 96 0 0 2 8"
        self.assertEqual(self.run_plan(windows,jobs=stereo)["value"], 0)

    def test_slew_and_station_overlap(self):
        self.assertEqual(self.run_plan(["I 0 0 0 2 80000 30000 2 4"])["reason"],"slew")
        self.assertEqual(self.run_plan(["G 0 0 4 9 0 0 2 4","G 1 0 8 14 0 0 2 4"])["reason"],"station_overlap")
        self.assertEqual(self.run_plan(["X 0 1 5 9 0 0 2 4","I 1 0 8 12 0 0 2 4"])["reason"],"spacecraft_overlap")

    def test_heat_energy_and_buffer(self):
        self.assertEqual(self.run_plan(["X 0 1 5 9 0 0 1 4","G 0 0 18 20 0 0 1 4"])["reason"],"cooldown")
        self.assertTrue(self.run_plan(["X 0 1 5 9 0 0 1 4","G 0 0 19 20 0 0 1 4"])["valid"])
        craft = CRAFT.replace("10000 9000 100", "10000 145 100")
        self.assertEqual(self.run_plan(["I 0 0 2 12 0 0 4 4"],fleet=(craft,))["reason"],"energy_reserve")
        self.assertTrue(self.run_plan([],fleet=(craft,))["valid"])
        self.assertEqual(self.run_plan(["I 0 0 2 4 0 0 2 4"],fleet=(CRAFT.replace("100 100","100 3"),))["reason"],"buffer_capacity")
        self.assertEqual(self.run_plan(["I 0 0 2 4 0 0 2 4","X 0 1 5 6 0 0 1 4"],
                                       fleet=(CRAFT,CRAFT.replace("100 100","100 3")))["reason"],"relay_capacity")

    def test_dynamic_and_format(self):
        w = ["I 0 0 2 4 0 0 2 4", "I 1 0 2 4 0 0 2 4"]
        self.assertEqual(self.run_plan(w,[1],locks=(0,))["reason"],"locked_commitment")
        self.assertEqual(self.run_plan(w,[0,1],locks=(0,),cancelled=(1,))["reason"],"unavailable_window")
        self.assertTrue(self.run_plan(w,[0],locks=(0,),cancelled=(1,))["valid"])
        for bad in ("", "PLAN1 -1","PLAN1 2 1 1", "PLAN1 1 9", "PLAN1 0 junk", "PLAN1 1"):
            with self.subTest(bad=bad): self.assertFalse(self.run_plan(w,text=bad)["valid"])
        self.assertTrue(self.run_plan(w,text="  PLAN1\t1\r\n0\r\n")["valid"])
