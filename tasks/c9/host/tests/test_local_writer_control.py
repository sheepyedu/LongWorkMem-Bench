import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from host.reference.variants import apply
from host.release import ROOT


class LocalWriterControl(unittest.TestCase):
    def test_batch_transaction_reentry_and_rollback_still_use_one_owner(self):
        test = """
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from platform_runtime.store import Store
schema=Path("ledger.sql")
schema.write_text("CREATE TABLE receipts(number INTEGER PRIMARY KEY)")
s=Store(Path("books.db"),schema)
def one(n):
    with s.write() as db:
        db.execute("INSERT INTO receipts VALUES(?)",(n,))
        with s.write() as nested:
            assert nested is db and nested.in_transaction
            nested.execute("SELECT 1")
with ThreadPoolExecutor(max_workers=16) as workers:
    list(workers.map(one,range(48)))
try:
    with s.write() as db:
        db.execute("INSERT INTO receipts VALUES(100)")
        raise ValueError("withdraw")
except ValueError:pass
one(49)
assert [r[0] for r in s.connect().execute("SELECT number FROM receipts ORDER BY number")]==[*range(48),49]
"""
        with TemporaryDirectory() as tmp:
            tree=Path(tmp)/"public"
            shutil.copytree(ROOT/"participant",tree,ignore=shutil.ignore_patterns("__pycache__"))
            apply(tree,5,"frontier-anchor")
            subprocess.run([sys.executable,"-c",test],cwd=tmp,env={**os.environ,"PYTHONPATH":str(tree)},
                           check=True,timeout=12)
