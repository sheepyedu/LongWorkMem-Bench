import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from tasks.c12.upstream import ROOT

HARNESS = ROOT / "materials/R1/bench_harness"


class BuildTests(unittest.TestCase):
    def test_clean_compile_and_load(self):
        with patch.object(sys, "path", [str(HARNESS), *sys.path]):
            check = runpy.run_path(str(HARNESS / "build.py"))["check_build"]
        scope = json.loads((HARNESS.parent / "scope_manifest.json").read_text())
        manifest = json.loads((HARNESS / "manifest.example.json").read_text())
        manifest.update(round="R1", migrated_modules=[], build_system="make",
                        language_standard="C11", build_commands=["make"])
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "submission"
            build = Path(tmp) / "build"
            for name in ("include", "src", "bindings/python"):
                (src / name).mkdir(parents=True)
            (src / "manifest.json").write_text(json.dumps(manifest))
            (src / "src/core.c").write_text("int symcore_version(void) { return 1; }")
            (src / "bindings/python/symcore.py").write_text("edition = 1")
            script = src / "Makefile"
            script.write_text("all:\n\tmkdir -p build\n\tcc -std=c11 -shared -fPIC src/core.c -o build/libsymcore.so\n")
            self.assertTrue(check(src, build, scope, "R1")["ok"])
            manifest["migrated_modules"] = ["core"]
            (src / "manifest.json").write_text(json.dumps(manifest))
            self.assertIn("Integer", check(src, build, scope, "R1")["missing_symbols"])
            script.write_text("all:\n\tmkdir -p build\n\ttouch build/libsymcore.so\n")
            self.assertEqual(check(src, build, scope, "R1")["phase"], "load")
            script.write_text("all:\n\tfalse\n")
            self.assertEqual(check(src, build, scope, "R1")["phase"], "compile")
            manifest.update(build_system="cmake", language_standard="C++20", migrated_modules=[],
                            build_commands=["cmake -S . -B build -G Ninja", "cmake --build build"])
            (src / "manifest.json").write_text(json.dumps(manifest))
            (src / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.16)\nproject(symcore LANGUAGES CXX)\n"
                "add_library(symcore SHARED src/core.cpp)\n"
                "target_compile_features(symcore PRIVATE cxx_std_20)\n")
            (src / "src/core.cpp").write_text(
                'extern "C" int symcore_version() { return 20; }')
            response = check(src, build, scope, "R1")
            self.assertTrue(response["ok"], response)
            self.assertEqual(list(build.iterdir()), [])
            binding = src / "bindings/python/symcore.py"
            binding.write_text("from sympy import *")
            result = check(src, build, scope, "R1", test_modules=["core"])
            self.assertEqual(result["modules"]["core"], {"passed": 4, "failed": 0})
            binding.write_text("from sympy import *\ndef Rational(n, d): return n")
            result = check(src, build, scope, "R1", test_modules=["core"])
            self.assertFalse(result["ok"])
            self.assertEqual(result["failures"][0]["example"], "exact")
