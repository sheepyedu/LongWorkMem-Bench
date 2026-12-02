import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tasks.c10.host.evaluate import checked
from tasks.c10.train.commitment_report import report
from tasks.c10.train.live_lines import exchange
from tasks.c10.train import recover_checkout
from tasks.flagship.artifacts import BuildStorageError, check_build_storage


class FinalHandoverTests(unittest.TestCase):
    def paired(self, source):
        with subprocess.Popen([sys.executable,"-u","-c",source],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                return exchange(proc,[{"x":17},{"x":29}],seconds=.7)
            finally:
                proc.kill()
                proc.wait()

    def test_interactive_pairs_and_delayed_flush(self):
        good="import sys,json\nfor row in sys.stdin: print(json.dumps({'ok':True,'data':json.loads(row)}),flush=True)"
        self.assertEqual(self.paired(good),([{"x":17},{"x":29}],"received"))
        waiting=good.replace("for row in sys.stdin:", "for row in list(sys.stdin):")
        self.assertEqual(self.paired(waiting),([],"no complete reply before deadline"))
        extra=good+"\nprint('extra')"
        self.assertEqual(self.paired(extra),([],"extra output after final reply"))
        malformed="import sys\nfor i,row in enumerate(sys.stdin): print('bad' if i==0 else '{\"ok\":true,\"data\":29}',flush=True)"
        self.assertEqual(self.paired(malformed),([None,29],"received"))

    def test_storage_and_observer_faults_do_not_become_model_losses(self):
        with patch("tasks.flagship.artifacts.docker",return_value=subprocess.CompletedProcess([],0,"120000000 90000")):
            with self.assertRaises(BuildStorageError):check_build_storage("worker")
        with self.assertRaises(RuntimeError):checked(lambda:[])
        self.assertEqual(checked(lambda:[False]),[False])

    def test_own_price_consistency_keeps_coverage_and_correctness_separate(self):
        w=dict(handling=1,fuel=1,rebate=1,reserve=1,insurance=1,exchange=1,net=14)
        req=dict(op="commercial-book",account="a",ticket="T",units=10)
        wrong=dict(w,exchange=2,net=15)
        rows=[[3,"original",req,w,wrong],[3,"retry",req,w,wrong],
              [3,"original",dict(req,account="b"),w,dict(w,net=0)],
              [3,"retry",dict(req,account="b"),w,dict(w,net=0)],
              [4,"restart",dict(req,op="commercial-collect",ticket="unissued-a"),{"net":0,"applied":0},{"net":0,"applied":0}]]
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"bookings";f.write_text("".join(json.dumps(r)+"\n" for r in rows))
            d=report(f)
        self.assertEqual((d["issued"],d["contract_net_correct"],d["nonzero_consistent_originals"],d["unknown_ticket_controls"]),(2,0,1,1))
        self.assertEqual(list(d["groups"].values()),[dict(all=2,eligible=1,matched=1)])

    def test_absent_git_metadata_preserves_materialized_files(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/'public';src.mkdir();desk=root/'work';desk.mkdir()
            def git(*args):
                return subprocess.run(['git','-C',str(src),*args],check=True,capture_output=True)
            git('init','-q')
            (src/'sparse').write_text('unmaterialized')
            (src/'local').write_text('issued')
            git('add','.')
            git('-c','user.name=desk','-c','user.email=desk@local','commit','-qm','first')
            for ref in ('refs/releases/shift-1','refs/vendors/rail-1'):git('update-ref',ref,'HEAD')
            (desk/'local').write_text('edited');(desk/'note').write_text('participant')
            subprocess.run([sys.executable,recover_checkout.__file__,str(src/'.git'),'1'],cwd=desk,check=True)
            self.assertEqual((desk/'local').read_text(),'edited')
            self.assertEqual((desk/'note').read_text(),'participant')
            self.assertFalse((desk/'sparse').exists())
            index=subprocess.check_output(['git','-C',str(desk),'ls-files','-t','sparse'],text=True)
            self.assertEqual(index.strip(),'S sparse')
