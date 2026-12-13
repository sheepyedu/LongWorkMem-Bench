import json
from pathlib import Path
import runpy
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.c12.upstream import ROOT


class FinalPreflight(unittest.TestCase):
    def test_incomplete_starter_and_forbidden_fallback(self):
        harness = ROOT / "materials/R1/bench_harness"
        with TemporaryDirectory() as tmp, patch.object(sys, "path", [str(harness), *sys.path]):
            work = Path(tmp)
            src = work / "submission"
            shutil.copytree(harness / "starter", src)
            manifest = json.loads((harness / "manifest.example.json").read_bytes())
            manifest.update(migrated_modules=["core"], language_standard="C11",
                            build_system="make", build_commands=["make"])
            (src / "manifest.json").write_text(json.dumps(manifest))
            check = runpy.run_path(str(harness / "build.py"))["check_build"]
            scope = json.loads((harness.parent / "scope_manifest.json").read_bytes())
            result = check(src, work / "build", scope, "R5", preflight=True)
            self.assertFalse(result["ok"])
            self.assertIn("Integer", result["missing_symbols"])
            manifest["migrated_modules"].append("polys")
            (src / "manifest.json").write_text(json.dumps(manifest))
            expanded = check(src, work / "build", scope, "R5", preflight=True)
            self.assertEqual(expanded["exercised_modules"], ["core", "polys"])
            self.assertEqual(expanded["modules"]["polys"]["failed"], 2)
            self.assertFalse(result["native_only_attempts"])
            binding = src / "bindings/python/symcore/__init__.py"
            with binding.open("a") as out:
                out.write("try:\n import sympy\nexcept ImportError:\n pass\n")
            result = check(src, work / "build", scope, "R5", preflight=True)
            self.assertEqual(result["native_only_attempts"], ["sympy"])
            self.assertNotIn("score", result)
            (src / "Makefile").write_text("all:\n\tmkdir -p build && touch build/libsymcore.so\n")
            result = check(src, work / "build", scope, "R5", preflight=True)
            self.assertEqual(result["phase"], "load")
