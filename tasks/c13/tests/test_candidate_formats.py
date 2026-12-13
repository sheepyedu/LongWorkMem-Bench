import io
import json
import os
import subprocess
import sys
from types import SimpleNamespace
import unittest

from tasks.c13.host import bench_supervisor
from tasks.c13.host.database import equivalent
from tasks.c13.host.handover import checked_rows
from tasks.c13.host.leaks import workload_report
from tasks.c13.host.query_worker import evaluate


class CandidateFormatTests(unittest.TestCase):
    def test_executor_rows_require_sequences(self):
        for row in (1, None, "x", {"x": 1}):
            with self.subTest(row=row):
                self.assertFalse(equivalent([row], [(1,)], ordered=True))
                self.assertFalse(equivalent([row], [(1,)], ordered=False))
        self.assertTrue(equivalent([[1]], [(1,)], ordered=True))

    def test_worker_table_output_uses_columns_and_rows(self):
        case={"sql":"SELECT 1 AS k","tables":{}}
        for columns,rows in (("k",[(1,)]),(["k"],["1"]),(["k"],[(1,2)])):
            with self.subTest(columns=columns,rows=rows):
                api=SimpleNamespace(execute=lambda *args,**kw: SimpleNamespace(columns=columns,rows=rows))
                with self.assertRaises(ValueError):
                    evaluate(api,"execute",case)
        api=SimpleNamespace(execute=lambda *args,**kw: SimpleNamespace(columns=("k",),rows=[(1,)]))
        self.assertEqual(evaluate(api,"execute",case),{"columns":["k"],"rows":[[1]]})

    def test_handover_rejects_invalid_json_and_wrong_witnesses(self):
        jobs = [{"name": "dialect"}]
        for payload in (b"build message", b"[null]", b'[{"name":"other","passed":true}]',
                        b'[{"name":"dialect","passed":"true"}]', b"[" * 10000):
            with self.subTest(payload=payload[:80]):
                self.assertIsNone(checked_rows(payload, jobs))
        self.assertEqual(checked_rows(b'[{"name":"dialect","passed":false}]', jobs),
                         [{"name": "dialect", "passed": False}])

    def test_candidate_diagnostics_have_a_separate_file_descriptor(self):
        code = (
            'import os\n'
            'from tasks.c13.host.worker_output import protocol_stdout\n'
            'with protocol_stdout() as reply:\n'
            '    print("wrapper log", flush=True)\n'
            '    os.write(1, b"native log\\n")\n'
            '    print(\'{"ready":true}\', file=reply)\n'
        )
        child = subprocess.run([sys.executable, "-c", code], capture_output=True, check=True)
        self.assertEqual(child.stdout, b'{"ready":true}\n')
        self.assertEqual(child.stderr, b"wrapper log\nnative log\n")

    def test_reject_incomplete_benchmark_and_leak_measurements(self):
        for payload in ("x", "[]", '{"elapsed_ns":1}', "[" * 10000):
            self.assertEqual(bench_supervisor.child_result(io.StringIO(payload)), {"failed": "invalid_result"})
        valid = 'compiler diagnostic\nC13-WORKLOAD {"completed":2,"expected":3}\n'
        self.assertEqual(workload_report(valid), {"completed": 2, "expected": 3})
        self.assertIsNone(workload_report(valid * 2))
        self.assertIsNone(workload_report('C13-WORKLOAD {"completed":true,"expected":3}\n'))

    @unittest.skipUnless(hasattr(os,"sched_getaffinity"),"Linux benchmark affinity")
    def test_trusted_supervisor_sets_its_single_cpu(self):
        cpu=min(os.sched_getaffinity(0))
        child=subprocess.run([sys.executable,bench_supervisor.__file__,str(cpu)],
                             input="",capture_output=True,text=True,timeout=5,check=True)
        self.assertEqual(json.loads(child.stdout),{"ready":True,"affinity":[cpu]})
