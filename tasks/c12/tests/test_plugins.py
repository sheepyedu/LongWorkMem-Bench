from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

import sympy as sp

from tasks.c12.plugins import PROFILES, stage_plugins


class PluginTests(unittest.TestCase):
    def test_reference_derivatives_and_values(self):
        x, a, b = sp.symbols("x a b", positive=True)
        substitutions = {x: 2, a: 3, b: 5}
        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "legacy_plugins"
            stage_plugins(directory)
            paths = sorted(directory.glob("*.py"))
            self.assertEqual(len(paths), 18)
            for path in paths:
                with self.subTest(plugin=path.stem):
                    plugin = runpy.run_path(str(path))["register"](sp)
                    formula, *partials = PROFILES[path.stem]
                    expr = sp.sympify(formula, locals={"x": x, "a": a, "b": b})
                    args = (x, a, b)[:len(partials)]
                    call = plugin(*args)
                    for arg in args:
                        self.assertEqual(sp.simplify(call.diff(arg) - expr.diff(arg)), 0)
                    self.assertLess(abs(call.subs(substitutions).evalf(40) -
                                        expr.subs(substitutions).evalf(40)), sp.Float("1e-38"))
                    with self.assertRaisesRegex(ValueError, "Unknown calibration channel"):
                        call.fdiff(len(args) + 1)

    def test_callback_recovery(self):
        from tasks.c12.upstream import ROOT
        script = ROOT / "materials/R3/dossiers/relay_room.py"
        result = runpy.run_path(str(script))["audit"](sp)
        self.assertTrue(result["ok"], result)
        self.assertGreaterEqual(result["calls"]["inner"], 2)
