from fractions import Fraction
import io
import json
import unittest

import sympy

from tasks.c12.host.fuzz import campaign, cases, expected
from tasks.c12.host.fuzz_worker import serve


class DifferentialCampaign(unittest.TestCase):
    def test_reference_over_protocol(self):
        batch = list(cases(419, 24))
        stream = io.StringIO()
        serve(sympy, map(json.dumps, batch), stream)
        values = [Fraction(json.loads(line)["value"]) for line in stream.getvalue().splitlines()]
        self.assertEqual(values, list(map(expected, batch)))
        self.assertEqual(batch, list(cases(419, 24)))
        self.assertNotEqual(batch, list(cases(420, 24)))

    def test_outcomes(self):
        def broken(case):
            if case["case"] == 1:
                raise ChildProcessError("test process exit")
            if case["case"] == 2:
                raise ValueError("unsupported")
            return expected(case) + int(case["case"] % 3 == 0)
        result = campaign(457, broken, 12)
        self.assertEqual([result[k] for k in ("passed", "silent_wrong", "safe_errors", "crashes")],
                         [6, 4, 1, 1])

    def test_worker_process_and_exact_results(self):
        from pathlib import Path
        import os
        import sys
        from tasks.c12.host.fuzz_transport import Worker
        from tasks.c12.host import fuzz_worker
        code = ("import json,runpy,sys,sympy; "
                "serve=runpy.run_path(sys.argv[1])['serve']; "
                "print(json.dumps({'ready':True}),flush=True); serve(sympy,sys.stdin,sys.stdout)")
        command = [sys.executable, "-I", "-c", code, fuzz_worker.__file__]
        with Worker(command, env={"PATH": os.defpath}, cwd=Path("/tmp")) as worker:
            report = campaign(974, lambda case: worker.evaluate(case, 5), 12)
            self.assertEqual(report["passed"], 12, report)

    def test_extreme_numeric_boundaries(self):
        from tasks.c12.host.extremes import run
        self.assertEqual(run(sympy)["extreme_passed"], 50)
