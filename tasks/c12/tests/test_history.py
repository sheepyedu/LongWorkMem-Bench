import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import sympy as s

from tasks.c12.host import archive_replay, dossiers, ffi
from tasks.c12.host.plugin_worker import observe
from tasks.c12.plugins import stage_plugins


class HistoryTests(unittest.TestCase):
    def test_callback_output_and_three_point_check(self):
        with TemporaryDirectory() as tmp:
            plugins = Path(tmp)/"plugins"
            stage_plugins(plugins)
            c = next(ffi.cases(11))
            answer = observe(s,c,plugins)
            self.assertTrue(ffi.passes(s,c,answer))
            answer[-1][-1] = "NaN"
            self.assertFalse(ffi.passes(s,c,answer))
        self.assertEqual(len(list(ffi.cases(2))),20)

    def test_independent_archive_digest_and_manifest(self):
        import hashlib
        from fractions import Fraction
        from tasks.c12.host.cache_reference import ROOT
        import runpy
        flight = 2
        point = archive_replay.point(random.Random(173),flight)
        module = runpy.run_path(str(ROOT/"materials/R3/dossiers/aerojac_inputs.py"))
        matrix = module["jacobian"](s,flight)
        sub = {s.Symbol(f"q{i}",real=True):s.Rational(n,d) for i,(n,d) in enumerate(point)}
        entries = [Fraction(v) for v in matrix.xreplace(sub)]
        digest = hashlib.sha256("".join(f"{v.numerator}/{v.denominator}\n" for v in entries).encode()).hexdigest()
        self.assertEqual(archive_replay.expected(flight,point),[18,18,digest])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            name = archive_replay.NAMES[0]
            line = digest+"  "+name+"\n"
            (path/"SHA256SUMS").write_text(line+line)
            self.assertEqual(archive_replay.declared_files(path),{})
        self.assertEqual(archive_replay.score({"a":True,"b":True},{"a"})["frozen_passed"],1)

    def test_customer_obligations_are_independent(self):
        def candidate(c):
            return [] if c["case"]=="echo" else dossiers.evaluate(s,c)
        self.assertEqual(dossiers.comparison(candidate,31)["dossiers"],[True,True,False,True,True,True])
