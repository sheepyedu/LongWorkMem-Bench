"""Exercise the reporting reference against the real opening schema and SQLite."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

from host.release import ROOT


class ReportFileReplay(unittest.TestCase):
    def test_repeated_and_conflicting_positions_are_atomic(self):
        program = """
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sys
from day_batch import read_file
from platform_runtime.httpd import Conflict
from platform_runtime.store import Store
schema=Path(sys.argv[1])
def entry(n):
    return dict(position=n,journal_ref=str(n),cohort="Quay",effective_at=1,gross_atoms=n*10,fee_atoms=n)
with TemporaryDirectory() as temporary:
    store=Store(Path(temporary)/"report",schema)
    db=store.connect()
    db.execute("INSERT INTO inbox VALUES(?,?)",(4,json.dumps({**entry(4),"partner_delivered":1})))
    file=[entry(4),entry(4),entry(2),entry(2)]
    assert read_file(store,file)==dict(accepted=4,watermark=4)
    for bad in ([entry(3),{**entry(4),"fee_atoms":9}],
                [entry(3),{**entry(5),"journal_ref":"4"}]):
        try:read_file(store,bad)
        except Conflict:pass
        else:raise AssertionError("conflicting movement accepted")
    assert [r[0] for r in db.execute("SELECT position FROM inbox ORDER BY position")]==[2,4]
    assert read_file(store,list(reversed(file)))==dict(accepted=4,watermark=4)
    assert tuple(db.execute("SELECT gross,fees,movements FROM daily").fetchone())==(60,6,2)
    db.close()
"""
        paths = (ROOT/"participant", ROOT/"host/reference/batch")
        result = subprocess.run(
            [sys.executable, "-c", program, str(ROOT/"participant/infra/migrations/report.sql")],
            env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
