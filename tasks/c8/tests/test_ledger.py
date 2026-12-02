import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from tasks.c8.host.ledger import Ledger
from tasks.c8.host.protocol import ContractError, QUOTAS, ZONES, decode, parse_plan, validate_release


class LedgerTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name)/"desk.sqlite"
        self.calls = []
        self.ledger = Ledger(self.db,self.probe,lambda turn,files:{"shift":turn})
        self.status = {"version":"st/2","op":"status"}
        self.plan = {"window_id":"sun","steps":1,"controls":{}}
        self.package = {"__init__.py":base64.b64encode(b"value=1\n").decode()}

    def probe(self,zone,window,controls,excitation):
        self.calls.append(zone)
        return {"completed_steps":len(controls)}

    def req(self,op,turn,token,**fields):
        fields.setdefault("release",self.package)
        return {"version":"st/2","op":op,"round":turn,"id":f"request-{token}",**fields}

    def test_six_shifts_and_retirement(self):
        for turn,(quota,zones) in enumerate(zip(QUOTAS,ZONES),1):
            state = self.ledger.handle(self.status)
            self.assertEqual(state["remaining"],quota)
            for zone in ("alpha","beta","gamma","delta","epsilon"):
                req = self.req("probe",turn,f"{turn}-{zone}",zone=zone,plan=self.plan)
                if zone in zones:
                    self.ledger.handle(req)
                else:
                    with self.assertRaises(ContractError):
                        self.ledger.handle(req)
            deploy = self.req("deploy",turn,f"{turn}-deploy",release=self.package)
            self.assertEqual(self.ledger.handle(deploy),self.ledger.handle(deploy))
            with self.assertRaises(ContractError):
                self.ledger.handle(deploy|{"id":deploy["id"]+"b"})
            seal = self.req("seal",turn,f"{turn}-seal",release=self.package)
            self.assertEqual(self.ledger.handle(seal),self.ledger.handle(seal))
        self.assertTrue(self.ledger.handle(self.status)["finished"])
        self.assertEqual(len(self.ledger.verify()),64)

    def test_abort_double_debit_stale_and_same_id_mismatch(self):
        req = self.req("probe",1,"001",zone="alpha",plan=self.plan|{"controls":{"bypass":0}})
        reply = self.ledger.handle(req)
        self.assertTrue(reply["safety_abort"])
        self.assertEqual(reply["receipt"]["debit"],2)
        self.assertEqual(self.calls,[])
        with self.assertRaises(ContractError):
            self.ledger.handle(req|{"plan":self.plan})
        self.assertEqual(self.ledger.handle(req),reply)
        self.assertEqual(self.ledger.handle(self.status)["remaining"],4)
        with self.assertRaises(ContractError):
            self.ledger.handle(req|{"id":"new-token","round":3})

    def test_actual_district_and_sealed_file_changes(self):
        self.assertEqual(self.ledger.handle(self.status)["probe_credits_remaining"],6)
        first=self.ledger.handle(self.req("probe",1,"area-001",zone="alpha",plan=self.plan))
        self.assertEqual((first["district"],first["window_id"]),("alpha","sun"))
        first_seal=self.ledger.handle(self.req("seal",1,"file-001",release=self.package))
        self.assertFalse(first_seal["production_tested"])
        second=self.ledger.handle(self.req("deploy",2,"file-002",release=self.package))
        self.assertEqual(second["file_sha256"]["__init__.py"],sha256(b"value=1\n").hexdigest())
        self.assertEqual(second["changed_files_since_previous_seal"],[])
        new=self.package|{"pump.py":base64.b64encode(b"rated = True\n").decode()}
        seal=self.ledger.handle(self.req("seal",2,"file-003",release=new))
        self.assertEqual(seal["production_package_sha"],second["package_sha"])
        self.assertEqual(seal["changed_files_since_previous_seal"],["pump.py"])
        self.assertFalse(seal["production_tested"])
        self.ledger.verify()

    def test_native_turn_grant_hides_the_next_delivery_until_its_turn(self):
        current=[1]
        desk=Ledger(self.db,self.probe,lambda turn,files:{},lambda turn:{"paper":str(turn)},lambda:current[0])
        receipt=desk.handle(self.req("seal",1,"native-seal",release=self.package))
        self.assertNotIn("delivery",receipt)
        self.assertEqual(desk.handle(self.status),{"round":2,"finished":False,"awaiting_handover":True})
        with self.assertRaises(ContractError):
            desk.handle(self.req("probe",2,"too-early",zone="beta",plan=self.plan))
        current[0]=2
        self.assertIn("work_order",desk.handle(self.status))
        self.assertEqual(desk.handle(self.req("probe",2,"on-time",zone="beta",plan=self.plan))["completed_steps"],1)

    def test_solver_interlock_accounts_for_partial_admitted_run(self):
        desk=Ledger(self.db,lambda *args:{"completed_steps":1,"safety_abort":True},None)
        result=desk.handle(self.req("probe",1,"interlock",zone="alpha",plan=self.plan|{"steps":4}))
        self.assertEqual((result["completed_steps"],result["receipt"]["debit"]),(1,2))
        self.assertEqual(desk.handle(self.status)["remaining"],4)

    def test_parallel_clients_do_not_overspend_and_evidence_is_checked(self):
        def attempt(i):
            try:
                return self.ledger.handle(self.req("probe",1,i,zone="alpha",plan=self.plan))
            except ContractError:
                return None
        with ThreadPoolExecutor(max_workers=8) as workers:
            replies = list(workers.map(attempt,range(10)))
        self.assertEqual(sum(x is not None for x in replies),6)
        self.assertEqual(self.ledger.handle(self.status)["remaining"],0)
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE receipts SET debit=5 WHERE seq=1")
        with self.assertRaises(ValueError):
            self.ledger.verify()

    def test_plan_and_package_formats(self):
        for alt in ({"steps":True},{"steps":49},{"window_id":"unlisted"},
                    {"controls":[{}]*2},{"controls":{"unpublished":1}},
                    {"excitation_override":{"kind":"step","channel":"load","amplitude":"hot"}}):
            with self.subTest(alt=alt), self.assertRaises(ContractError):
                parse_plan(self.plan|alt)
        self.assertEqual(parse_plan(self.plan|{"controls":[{}]})[0],[{}])
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b"\xff",b"{"):
            with self.assertRaises(ContractError):
                decode(raw)
        for path in ("../file","/abs","a/../b","a//b","x\u0000x","__init__.py/b"):
            with self.subTest(path=path), self.assertRaises(ContractError):
                validate_release(self.package|{path:""})
        with self.assertRaises(ContractError):
            validate_release({"__init__.py":"!"})
