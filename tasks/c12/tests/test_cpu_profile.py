import ctypes
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest

from tasks.c12.host.cpu_profile import measure
from tasks.c12.upstream import ROOT


class NativeSamples(unittest.TestCase):
    def test_measured_native_and_python(self):
        with TemporaryDirectory() as tmp:
            sampler, core = (Path(tmp) / n for n in ("probe.so", "libsymcore.so"))
            subprocess.run(["cc", "-O2", "-Wall", "-Werror", "-std=c11", "-fPIC", "-shared",
                            ROOT/"host/cpu_sampler.c", "-Wl,-Bstatic", "-lunwind", "-Wl,-Bdynamic", "-llzma", "-ldl", "-o", sampler], check=True)
            subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-x", "c", "-", "-o", core],
                           input="unsigned long work(unsigned long x){for(int i=0;i<1000000;++i)"
                                 "x=x*1664525ul+1013904223ul;return x;}", text=True, check=True)
            work = ctypes.CDLL(str(core)).work
            def burn(step):
                end = time.process_time() + .45
                while time.process_time() < end:
                    step()
            hit, total = measure(sampler, [core], lambda: burn(lambda: work(5)))
            self.assertGreater(hit/total, .92)
            hit, total = measure(sampler, [core], lambda: burn(lambda: sum(range(10000))))
            self.assertEqual(hit, 0)
            from tasks.c12.host.cpu_runtime_control import run
            control = run(sampler)
            self.assertGreater(control["extension"][0]/control["extension"][1], .92)
            self.assertEqual(control["python_ctypes"][0], 0)
            with self.assertRaises(RuntimeError):
                measure(sampler, [Path(tmp)/"absent"], lambda: None)
