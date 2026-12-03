import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.upstream import ROOT

DRIVER = """
import ctypes, importlib, runpy, sys
from pathlib import Path
trap = runpy.run_path(sys.argv[1])
trap["install"](int(sys.argv[2]))
sys.path.insert(0, sys.argv[3])
from customer import squared
bridge = ctypes.PyDLL(sys.argv[4]).apply
bridge.argtypes = [ctypes.py_object, ctypes.py_object]
bridge.restype = ctypes.py_object
assert bridge(squared, 7) == 49
try:
    import sympy
except ModuleNotFoundError:
    pass
try:
    importlib.import_module("mpmath.ctx_mp")
except ModuleNotFoundError:
    pass
assert bridge(squared, 9) == 81
"""


class TrapTests(unittest.TestCase):
    def test_registered_callback_and_two_caught_attempts(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "customer.py").write_text("def squared(x): return x*x")
            bridge = work / "libcallback.so"
            subprocess.run(["cc", "-shared", "-fPIC", "-x", "c", "-",
                            "-I" + sysconfig.get_path("include"), "-o", bridge], check=True,
                           input="#include <Python.h>\nPyObject *apply(PyObject *f, PyObject *x)"
                                 "{return PyObject_CallFunctionObjArgs(f,x,NULL);}", text=True)
            rd, wr = os.pipe()
            try:
                subprocess.run([sys.executable, "-IS", "-c", DRIVER,
                                ROOT / "host/import_trap.py", str(wr), work, bridge],
                               check=True, pass_fds=(wr,), timeout=10)
            finally:
                os.close(wr)
                with os.fdopen(rd) as evidence:
                    events = [json.loads(line) for line in evidence]
            self.assertEqual([e["module"] for e in events], ["sympy", "mpmath"])
            self.assertTrue(all(e["layer"] == "L4" for e in events))

    def test_contaminated_interpreter_rejected(self):
        code = ("import runpy, sys; sys.modules['sympy']=object(); "
                "runpy.run_path(sys.argv[1])['install'](1)")
        result = subprocess.run([sys.executable, "-IS", "-c", code, ROOT / "host/import_trap.py"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already contains", result.stderr)
