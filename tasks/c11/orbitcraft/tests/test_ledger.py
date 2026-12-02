"""Concurrent profile claims, safe retries and exactly-once binary handover."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile,unittest
from tasks.c11.orbitcraft.host.ledger import Ledger,ProtocolError
from tasks.c11.orbitcraft.author.contract import LIMITS
class Journal(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.book=Ledger(Path(self.tmp.name)/"actions.sqlite","c11")
    def tearDown(self):self.tmp.cleanup()
    def test_repeated_request_reserves_one_slot(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            out=list(pool.map(lambda _:self.book.claim("one",1,"profile",{"suite":"r1"}),range(16)))
        self.assertEqual(sum(x["dispatch"] for x in out),1)
        with self.assertRaises(ProtocolError):self.book.claim("one",1,"profile",{"suite":"r2"})
        with self.assertRaises(ProtocolError):self.book.seal("x",1,"1"*64,"2"*64,"3"*64)
        self.book.finish("one",{"ok":True})
        self.assertEqual(self.book.claim("one",1,"profile",{"suite":"r1"})["response"],{"ok":True})
        self.assertEqual(self.book.status()["remaining"]["profile"],3)
    def test_host_failure_refunds_candidate_failures_spend(self):
        for i,fault in enumerate((True,False)):
            self.book.claim(str(i),1,"profile",{"suite":"r1"})
            self.book.finish(str(i),{"failure":True},infrastructure=fault)
        self.assertEqual(self.book.status()["remaining"]["profile"],3)
    def test_all_five_quotas_and_permanent_close(self):
        for n,budget in enumerate(LIMITS,1):
            for i in range(budget):
                key=f"call-{n}-{i}";self.assertTrue(self.book.claim(key,n,"profile",{})["dispatch"])
                self.book.finish(key,{"cases":20})
            with self.assertRaises(ProtocolError):self.book.claim(f"overflow-{n}",n,"profile",{})
            self.book.seal(f"seal-{n}",n,"1"*64,"2"*64,"3"*64)
            self.book.seal(f"seal-{n}",n,"1"*64,"2"*64,"3"*64)
            with self.assertRaises(ProtocolError):self.book.claim(f"closed-{n}",n,"profile",{})
        self.assertTrue(self.book.status()["complete"])
