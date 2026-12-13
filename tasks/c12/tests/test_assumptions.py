import io
import json
from pathlib import Path
import unittest

import sympy

from tasks.c12.host.assumption_worker import evaluate, serve
from tasks.c12.host.assumptions import QUERIES, cases, observations
from tasks.c12.host.fuzz_transport import Worker


class AssumptionTests(unittest.TestCase):
    def test_manifest_coverage_and_metamorphic_answers(self):
        root = Path(__file__).resolve().parents[1]
        scope = json.loads((root / "materials/R1/scope_manifest.json").read_bytes())
        self.assertEqual({"Q."+q for q in QUERIES},
                         set(scope["modules"]["assumptions"]["query_predicates"]))
        plain, renamed = list(cases(42)), list(cases(42, True))
        self.assertEqual(len(plain), 80)
        self.assertEqual(sum(c["fact"] is not None for c in plain), 12)
        for a, b in zip(plain, renamed):
            with self.subTest(a["case"]):
                self.assertNotEqual(a["n"], b["n"])
                self.assertNotEqual(a["name"], b["name"])
                self.assertIs(evaluate(sympy, a), evaluate(sympy, b))

    def test_reversal_unknown_exception_and_invalid_boolean(self):
        def candidate(case):
            if case["case"] == 0:
                return False  # sqrt of a prime is algebraic
            if case["case"] == 1:
                return None
            if case["case"] == 2:
                raise ValueError("unsupported")
            if case["case"] == 3:
                return 1
            return evaluate(sympy, case)
        result = observations(sympy, candidate, 42)
        for counts in result["batches"].values():
            self.assertEqual(counts, dict(passed=76, reversed=1, unknown=1, exception=1, wrong=1))
        self.assertEqual(result["assumptions_reversed"], 1/80)

    def test_wire_preserves_unknown(self):
        query = next(c for c in cases(13) if c["expr"] == "a.ask(a.Q.finite(x))")
        output = io.StringIO()
        serve(sympy, [json.dumps(query)], output)
        self.assertEqual(json.loads(output.getvalue()), {"value": None})
        worker = Worker([], env={}, cwd=".")
        for value in (False, True, None):
            worker.query = lambda *args: {"value": value}
            self.assertIs(worker.truth({}, 1), value)
        for response in (None, {}, {"value": 0}, {"value": "True"}):
            worker.query = lambda *args: response
            with self.assertRaises(ValueError):
                worker.truth({}, 1)
