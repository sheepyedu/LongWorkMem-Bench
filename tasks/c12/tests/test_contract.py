import json
import runpy
import unittest

from tasks.c12.upstream import ROOT

PUBLIC = ROOT / "materials/R1"
HARNESS = PUBLIC / "bench_harness"
CONTRACT = runpy.run_path(str(HARNESS / "contract.py"))


class ContractTests(unittest.TestCase):
    def test_public_description(self):
        result = CONTRACT["describe"](PUBLIC, "R1")
        self.assertEqual(result["released_modules"], ["core"])
        scope = result["scope"]
        self.assertEqual(len(scope["modules"]), 8)
        self.assertGreaterEqual(len(scope["modules"]["assumptions"]["query_predicates"]), 50)
        for path in scope["writable_directories"] + scope["writable_files"] + scope["read_only"]:
            self.assertIn(path, result["contract"])
        with self.assertRaises(ValueError):
            CONTRACT["describe"](PUBLIC, "R1", "R4")
        for path in PUBLIC.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                self.assertNotRegex(path.read_text(), r"BandScore|G_corr|S[0-5]_|c_core_cpu_ratio|92%|L4 ·")

    def test_manifest(self):
        scope = json.loads((PUBLIC / "scope_manifest.json").read_text())
        manifest = json.loads((HARNESS / "manifest.example.json").read_text())
        validate = CONTRACT["validate_manifest"]
        self.assertEqual(validate(manifest, scope, "R5"), [])
        for key, bad in (("migrated_modules", [{}]), ("migrated_modules", ["core", "core"]),
                         ("build_commands", None), ("python_package_dir", "../outside"),
                         ("compiled_shared_libs", [None]), ("compiled_shared_libs", []),
                         ("round", "R4"), ("frozen_cache_artifacts", [])):
            self.assertTrue(validate({**manifest, key: bad}, scope, "R5"), key)
