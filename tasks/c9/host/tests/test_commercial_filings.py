import json
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from host.release import ROOT


class CommercialFilings(unittest.TestCase):
    def setUp(self):
        self.public=ROOT/"participant"
        self.ownership=self.public/"infra/broker/owners.json"
        self.messages=sorted((ROOT/"host/intake/r2").glob("M-*.eml"))
        self.ledger=self.public/"services/ledger-settlement/src/settlement/binding.py"

    def file(self, messages):
        return subprocess.run([sys.executable,str(self.ledger),str(self.ownership),*messages],
                env={**os.environ,"PYTHONPATH":str(self.public)},capture_output=True,text=True)

    def test_two_signed_documents_exercise_distinct_commercial_powers(self):
        old=json.loads(self.ownership.read_bytes())["agreements"]
        complete=self.file([*reversed(self.messages),*self.messages])
        self.assertEqual(complete.returncode,0,complete.stderr)
        proposed=json.loads(complete.stdout)
        self.assertEqual(proposed[:len(old)],old)
        self.assertEqual(proposed[len(old):],[{"customer":"Group-A","markets":["EU"],"since":120000,
                   "edition":"current","executed":True,"instruction":"NB-EU-44"}])
        without_rider=self.file([p for p in self.messages if p.name!="M-62.eml"])
        self.assertEqual(json.loads(without_rider.stdout),old)
        with TemporaryDirectory() as tmp:
            crlf=Path(tmp)/"mail.eml"
            crlf.write_bytes((ROOT/"host/intake/r2/M-62.eml").read_bytes().replace(b"\n",b"\r\n"))
            self.assertEqual(json.loads(self.file([crlf]).stdout),proposed)

    def test_changed_scope_and_changed_purpose_do_not_authenticate(self):
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/"instrument.eml"
            for ref,before,after in (("M-62",'"EU"','"AP"'),("M-69",'"delivery-receipt"','"amendment"')):
                with self.subTest(ref=ref):
                    text=(ROOT/"host/intake/r2"/(ref+".eml")).read_text()
                    self.assertIn(before,text)
                    target.write_text(text.replace(before,after))
                    result=self.file([target])
                    self.assertNotEqual(result.returncode,0)
                    self.assertIn("does not authenticate",result.stderr)
