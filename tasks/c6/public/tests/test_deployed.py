"""Unchanged public customer regression suite. Run at the checkout root."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class InstalledDesk(unittest.TestCase):
    def test_wal_round_trip(self):
        with tempfile.TemporaryDirectory(dir="scratch") as data:
            engine=["target/release/harbor-store",data]
            q={"op":"commit","writes":[{"key":"dock","value":"held"}]}
            commit=subprocess.run(engine,input=json.dumps(q)+"\n",text=True,capture_output=True,check=True)
            self.assertEqual(json.loads(commit.stdout),{"committed":True,"lsn":1})
            read=subprocess.run(engine,input='{"op":"get","key":"dock"}\n',text=True,capture_output=True,check=True)
            self.assertEqual(json.loads(read.stdout),{"value":"held"})

    def test_all_signed_receipts(self):
        for receipt in Path("ops/incidents").glob("*/cold-receipt.json"):
            record=json.loads(receipt.read_bytes())
            self.assertEqual(hashlib.sha256((Path("fixtures/cold")/record["station"]/"wal.v1").read_bytes()).hexdigest(),record["wal_sha256"])

    def test_legacy_gateway(self):
        example=Path("services/quay-logfmt/fixtures/legacy.log").read_bytes()
        r=subprocess.run(["target/release/quay-logfmt"],input=example,capture_output=True,check=True)
        self.assertEqual(r.stdout.decode().splitlines(),["terminal=dover password=[REDACTED]","terminal=dover token=[REDACTED]","terminal=dover status=done"])

    def test_installed_inspector(self):
        r=subprocess.run(["legacy/v0-inspector","fixtures/cold/cork"],input='{"op":"get","key":"archive:cork/invoice"}\n',capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(r.stdout),{"value":"19451"})

    def test_regional_clients(self):
        subprocess.run([sys.executable,"check_clients.py"],check=True,capture_output=True)
