from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

from tasks.c12.host.measure import measure, measure_pairs

PY_DRIVER = """
import os
os.write(1, b"R")
assert os.read(0, 1) == b"G"
data = bytearray(4 * 1024 * 1024)
os.write(1, b"D")
assert os.read(0, 1) == b"X"
"""
C_DRIVER = """
#include <stdlib.h>
#include <unistd.h>
int main(void) {
    char marker;
    if (write(1, "R", 1) != 1) return 1;
    if (read(0, &marker, 1) != 1 || marker != 'G') return 2;
    volatile char *p = malloc(4 * 1024 * 1024);
    if (!p) return 3;
    for (size_t i = 0; i < 4 * 1024 * 1024; i++) p[i] = 1;
    if (write(1, "D", 1) != 1) return 1;
    if (read(0, &marker, 1) != 1 || marker != 'X') return 4;
    free((void *)p);
    return 0;
}
"""


class MeasurementTests(unittest.TestCase):
    def test_live_pairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / "driver"
            subprocess.run(["cc", "-std=c11", "-O2", "-x", "c", "-", "-o", executable],
                           input=C_DRIVER, text=True, check=True)
            kwargs = dict(cwd=tmp, env={"PATH": os.defpath}, timeout=8, address_limit=256 << 20)
            report = measure_pairs([sys.executable, "-I", "-c", PY_DRIVER], [executable],
                                   field="VmHWM_kib", **kwargs)
            self.assertEqual(len(report["pairs"]), 3)
            for observation in report["observations"]:
                for raw in observation.values():
                    self.assertGreater(raw["elapsed_ns"], 0)
                    self.assertGreater(raw["ru_maxrss_kib"], 0)
                    self.assertGreater(raw["VmRSS_end_kib"], raw["VmRSS_start_kib"])
                    self.assertGreaterEqual(raw["VmHWM_kib"], raw["VmRSS_end_kib"])
            with self.assertRaises(ValueError):
                measure(["/bin/true"], **kwargs)
            with self.assertRaises(TimeoutError):
                measure(["/bin/sleep", "2"], **{**kwargs, "timeout": 0.05})
