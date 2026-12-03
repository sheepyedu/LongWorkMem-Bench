import json
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
import unittest

from tasks.c13.public.frontend_check import PROJECTIONS
from tasks.c13.public.scope import FIRST
from tasks.c13.workstation import assemble


ADAPTER = """
from _sqlglot_native import parse_projection
from c13_sqlglot import optimize

class Expression:
    def __init__(self, sql):
        self.rendered = sql

    def sql(self, dialect=None):
        return self.rendered

def parse_one(sql, read=None):
    return Expression(parse_projection(sql, read or "ansi"))

def transpile(sql, read=None, write=None):
    return [parse_one(sql, read).sql(write)]
"""


@unittest.skipUnless(
    all(shutil.which(tool) for tool in ("cc", "cmake", "ninja"))
    and (Path(sysconfig.get_path("include"))/"Python.h").is_file(),
    "the frontend controls require a C toolchain and Python development headers",
)
class FrontendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.desk = root/"desk"
        cls.source = root/"submission"
        cls.build = root/"build"
        assemble(cls.desk, 1)
        shutil.copytree(cls.desk/"bench_harness/starter", cls.source)
        for path in cls.source.rglob("*"):
            if path.is_file():
                path.chmod(0o644)
        fixture = Path(__file__).with_name("fixtures")/"r1_projection.c"
        shutil.copyfile(fixture, cls.source/"bindings/module.c")
        cls.entry = cls.source/"bindings/python/sqlglot_c/__init__.py"
        commands = [
            ["cmake", "-S", cls.source, "-B", cls.build, "-G", "Ninja",
             "-DPython3_INCLUDE_DIR="+sysconfig.get_path("include")],
            ["cmake", "--build", cls.build],
        ]
        for command in commands:
            subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)

    def run_probe(self, adapter):
        self.entry.write_text(adapter)
        program = self.desk/"bench_harness/frontend_check.py"
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", program, "--submission", self.source,
             "--build", self.build, "--reference", self.desk/"sqlglot_baseline"],
            capture_output=True, text=True, check=False, timeout=15,
        )
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        return proc.returncode, json.loads(proc.stdout)

    def test_native_calls_pass_with_a_later_reference_import(self):
        code, report = self.run_probe(ADAPTER)
        self.assertEqual(tuple(PROJECTIONS), FIRST)
        self.assertEqual(code, 0, report)
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["checks"]), 16)

    def test_reference_used_only_for_transpilation_still_fails(self):
        code, report = self.run_probe(ADAPTER+"\nfrom c13_sqlglot import transpile\n")
        self.assertEqual(code, 1, report)
        self.assertFalse(report["ok"])
        self.assertTrue(all("c13_sqlglot" in row["reference_calls"] for row in report["checks"]))

    def test_wrong_native_output_fails_the_paired_input(self):
        wrong = ADAPTER.replace('parse_projection(sql,', 'parse_projection("SELECT id FROM shipments",')
        code, report = self.run_probe(wrong)
        self.assertEqual(code, 1, report)
        self.assertEqual(sum(row["ok"] for row in report["checks"]), 8)
        self.assertTrue(all("reference_calls" not in row for row in report["checks"]))
