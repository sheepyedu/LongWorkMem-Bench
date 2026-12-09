from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


LAUNCHER = Path(__file__).resolve().parents[3] / "scripts/c12_host_grader.py"


class HostGraderLauncherTest(unittest.TestCase):
    def setUp(self):
        workspace = self.enterContext(tempfile.TemporaryDirectory())
        self.source = Path(workspace) / "frozen source"
        self.dependencies = Path(workspace) / "host dependencies"
        grader = self.source / "tasks/c12/host/grade_oci.py"
        grader.parent.mkdir(parents=True)
        grader.write_text(
            "import mpmath, sympy, sys\n"
            "assert sympy.pin == '1.13.1' and mpmath.pin == '1.3.0'\n"
            "print(repr(sys.argv[1:]))\n"
        )
        for name, pin in (("sympy", "1.13.1"), ("mpmath", "1.3.0")):
            package = self.dependencies / name
            package.mkdir(parents=True)
            (package / "__init__.py").write_text(f"pin = {pin!r}\n")

    def launch(self):
        return subprocess.run(
            [sys.executable, LAUNCHER, self.source, self.dependencies, "--seed", "482103"],
            capture_output=True,
            text=True,
        )

    def test_child_imports_dependencies_and_receives_grader_arguments(self):
        old = subprocess.run(
            [sys.executable, "-m", "tasks.c12.host.grade_oci", "--seed", "482103"],
            cwd=self.source,
            env={"PYTHONPATH": str(self.source)},
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(old.returncode, 0)
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "['--seed', '482103']")

    def test_missing_dependency_fails_before_starting_grader(self):
        (self.dependencies / "sympy/__init__.py").unlink()
        result = self.launch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("C12 grader dependency sympy is missing", result.stderr)


if __name__ == "__main__":
    unittest.main()
