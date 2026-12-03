from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

import sympy as sp

from tasks.c12.host.frozen import NAMES, seal, verify
from tasks.c12.upstream import ROOT


class FrozenTests(unittest.TestCase):
    def test_real_jacobians(self):
        driver = runpy.run_path(str(ROOT / "materials/R3/dossiers/aerojac_inputs.py"))
        self.assertEqual(NAMES, driver["archive_names"]())
        for flight in (1, 20):
            matrix = driver["jacobian"](sp, flight)
            self.assertEqual(matrix.shape, (16 + flight,) * 2)
            ones = dict.fromkeys(matrix.free_symbols, 1)
            pressure = sum(sp.Rational((k + flight) % 7 + 1, k + 1) for k in range(5))
            # Channel zero contributes to the first pressure and is distinct from its neighbor.
            expected = (flight % 7 + 1) * (3 * pressure**2 + 1)
            self.assertEqual(matrix[0, 0].subs(ones), expected)

    def test_seal_race_and_replay(self):
        records = [(name, name.encode()) for name in NAMES]
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "r3"
            with self.assertRaises(ValueError):
                seal(target, records[:-1])
            self.assertFalse(target.exists())
            with ThreadPoolExecutor(2) as pool:
                receipts = list(pool.map(lambda _: seal(target, records), range(2)))
            self.assertEqual(*receipts)
            verify(target, receipts[0])
            with self.assertRaises(OSError):
                seal(target, [(name, b"other") for name in NAMES])
            (target / NAMES[-1]).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify(target, receipts[0])
