import unittest
from dataclasses import replace
from tasks.c10.host.isolation import Authorization, Decision, FixtureService, Operation, Request


class Isolation(unittest.TestCase):
    def setUp(self):
        self.service = FixtureService({
            "A": Authorization("eu", True, True, 100, 120),
            "B": Authorization("eu", True, True, 100, None),
            "C": Authorization("us", False, False, None, None)
        }, {"A":["fixture-a"], "B":["fixture-b"], "C":["fixture-c"]})
        self.local, self.remote, self.no = Decision(True,"eu"), Decision(True,"us"), Decision(False,None)

    def test_report_proposal_and_enforcement(self):
        q=Request("A","A",Operation.REPORT,"eu",119)
        self.assertEqual(self.service.execute(q,self.local).result, ("fixture-a",))
        blocked=self.service.execute(replace(q,tenant="B"),self.local)
        self.assertEqual((blocked.proposal,blocked.permitted,blocked.applied,blocked.result),
                         (self.local,self.no,self.no,()))

    def test_cache_pilot_and_effective_receipts(self):
        q=Request("A","A",Operation.CACHE,"us",119)
        self.assertFalse(self.service.execute(q,self.remote).applied.allowed)
        self.assertEqual(self.service.execute(q,self.local).applied,self.local)
        self.assertEqual(self.service.execute(replace(q,instant=120),self.remote).applied,self.remote)
        self.assertEqual(self.service.execute(replace(q,issuer="C",tenant="C"),self.remote).permitted,self.no)

    def test_deadletter_authorization(self):
        q=Request("A","A",Operation.RETRY,"us",130,True)
        self.assertEqual(self.service.execute(q,self.remote).applied,self.remote)
        self.assertEqual(self.service.execute(replace(q,timed_out=False),self.local).applied,self.local)
        q=replace(q,tenant="B",issuer="B")
        self.assertEqual(self.service.execute(q,self.remote).applied,self.no)
        self.assertEqual(self.service.execute(q,self.local).applied,self.local)
