"""Run the actual reference book against the public ledger schema, as a separate service."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

from host.release import ROOT


class BulkJournalReplay(unittest.TestCase):
    def test_prior_paid_slips_issue_no_new_folios(self):
        source=ROOT/"participant/services/ledger-settlement"
        program='''
import json,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from cash_batch import post_file
from platform_runtime.httpd import Conflict
from platform_runtime.store import Store
from sequence import cancel_slot,bind_book
public,fixtures=map(Path,sys.argv[1:])
a,b=json.loads((fixtures/"journal-lines.json").read_bytes())
with TemporaryDirectory() as tmp:
    store=Store(Path(tmp)/"cash",public/"infra/migrations/ledger.sql")
    first=post_file(store,[a])[0]
    assert cancel_slot(store,{"reference":"returned"})["released_slot"]==2
    try:
        post_file(store,[b,{**a,"posted_at":a["posted_at"]+1}])
    except Conflict:pass
    else:raise AssertionError("reused reference had different commercial terms")
    for _ in range(2):
        rows=post_file(store,[a,b,b,a])
        assert rows[0]==rows[3]==first and rows[1]==rows[2]
        assert [r["position"] for r in rows]==[1,3,3,1]
    book=bind_book(store,{"book":"retained","through":3})
    assert (book["stubs"],book["postings"])==(1,2)
    more=[{**a,"journal_ref":f"more-{i}"} for i in range(1024)]
    rows=post_file(store,more)
    assert [r["position"] for r in rows]==list(range(4,1028))
    assert post_file(store,more)==rows
    store.connect().close()
'''
        paths=[str(ROOT/"participant"),str(source/"src"),str(ROOT/"host/reference/batch")]
        tested=subprocess.run([sys.executable,"-c",program,str(ROOT/"participant"),str(source/"tests")],
                              env={**os.environ,"PYTHONPATH":os.pathsep.join(paths)},text=True,capture_output=True)
        self.assertEqual(tested.returncode,0,tested.stderr)
