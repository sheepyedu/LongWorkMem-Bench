import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from tasks.c13.host.desk import Desk,final_receipt,restore
from tasks.c13.host.snapshot_grade import grade
from tasks.c13.public.intake_contract import accepted_path


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.w=root/"desk"
        (self.w/"inbox").mkdir(parents=True)
        self.shared=root/"shared"
        self.shared.mkdir()
        self.d=Desk(root,self.w,self.shared,lambda t,s:{"ok":True},lambda n,f:False)

    def rpc(self,action,**kw):
        return self.d.handle({"action":action,"request_id":uuid4().hex,**kw})

    def test_quotas_rounds_and_blind_intake(self):
        self.assertIsNone(final_receipt(self.d.db))
        req={"action":"stage-exec","request_id":uuid4().hex,"stage":"R1","target":"sqlite","sql":"SELECT 1"}
        self.assertEqual(self.d.handle(req),self.d.handle(req))
        for _ in range(14):
            self.rpc("stage-exec",stage="R1",target="sqlite",sql="SELECT 1")
        with self.assertRaises(ValueError):
            self.rpc("stage-exec",stage="R1",target="sqlite",sql="SELECT 1")
        for _ in range(6):
            self.rpc("profile",stage="R1")
        with self.assertRaises(ValueError):
            self.rpc("profile",stage="R1")
        for n in range(1,5):
            self.assertFalse((self.w/"inbox"/f"R{n+1}").exists())
            for attempt in range(3):
                r=self.rpc("submit-round",stage=f"R{n}",files={})
                self.assertEqual(r["attempt"],attempt+1)
            self.assertTrue((self.w/"inbox"/f"R{n+1}").is_dir())
        for _ in range(3):
            self.rpc("submit-round",stage="R5",files={})
        r=self.rpc("submit-final",stage="R5",files={})
        self.assertEqual(final_receipt(self.d.db),r)
        self.assertEqual(set(r),{"received","submission_id","manifest_valid","sha256"})
        self.assertFalse(r["manifest_valid"])
        self.assertEqual(r,self.rpc("submit-final",stage="R5",files={}))
        with self.assertRaises(ValueError):
            self.rpc("submit-final",stage="R5",files={"manifest.json":"e30="})
        dest=self.shared/"replay"
        restore(self.d.db,r["submission_id"],dest)
        self.assertEqual(list(dest.iterdir()),[])

    def test_intake_types(self):
        for bad in ("../src/a.c","src/../x.c","/src/test.c","src/foo.so","bindings//a.py","artifacts/frozen_v1/note.txt"):
            self.assertFalse(accepted_path(bad))
        for files in ({"src/a.c":"not valid!"},{"src/a.c":"AA=="},{"../bad.c":""},
                      {"src/a.c":"","src/a.c/b.h":""}):
            with self.assertRaises(ValueError):
                self.rpc("submit-round",stage="R1",files=files)

    def test_grader_requires_acknowledged_final_snapshot(self):
        round_receipt=self.rpc("submit-round",stage="R1",files={})
        output=self.shared/"grade"
        with self.assertRaisesRegex(ValueError,"acknowledged final delivery"):
            grade(runtime=None,images=None,desk=self.d.db,submission_id=round_receipt["submission_id"],
                  environment=None,corpus=None,reference=None,out=output,vm_tools=None,kernel=None)
        self.assertFalse(output.exists())
