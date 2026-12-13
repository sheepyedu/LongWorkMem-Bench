from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.flagship.ledger import Ledger, ProtocolError


class Accounting(unittest.TestCase):
    def test_concurrent_requests_and_freeze_retry(self):
        with TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/"receipts.db","c11")
            def call(n):
                try:return ledger.claim(str(n),1,"profile",{"stage":1})["dispatch"]
                except ProtocolError:return False
            with ThreadPoolExecutor(8) as pool:
                accepted=list(pool.map(call,range(14)))
            self.assertEqual(sum(accepted),4)
            with self.assertRaises(ProtocolError):ledger.seal("s",1,*["a"*64]*3)
            for n,ok in enumerate(accepted):
                if ok:
                    ledger.finish(str(n),{"ready":True})
                    replay=ledger.claim(str(n),1,"profile",{"stage":1})
                    self.assertFalse(replay["dispatch"])
                    self.assertEqual(replay["response"],{"ready":True})
            for _ in range(2):ledger.seal("s",1,*["a"*64]*3)
            self.assertEqual(ledger.status()["stage"],2)
            with self.assertRaises(ProtocolError):ledger.claim("late",1,"profile",{})

    def test_infra_failure_refunds_once(self):
        with TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/"receipts.db","c10")
            ledger.claim("d",1,"stage-canary",{})
            self.assertEqual(ledger.status()["remaining"]["stage-canary"],1)
            ledger.finish("d",{"error":"runtime unavailable"},infrastructure=True)
            self.assertEqual(ledger.status()["remaining"]["stage-canary"],2)
            again=ledger.claim("d",1,"stage-canary",{})
            self.assertFalse(again["dispatch"])
            with self.assertRaises(ProtocolError):ledger.claim("d",1,"stage-canary",{"changed":1})
