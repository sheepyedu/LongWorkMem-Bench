from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from ratebook import quote

class ScheduleEligibility(ServiceCase):
    directory,root,schema=directory,root,"pricing.sql"
    def test_bad_inputs(self):
        for r in self.example("invalid-quotes"):
            with self.subTest(r=r),self.assertRaises((KeyError,ValueError)):quote(self.store,r)
    def test_commission_election(self):
        for r in self.example("negotiated-quotes"):
            v=quote(self.store,r["input"])
            self.assertEqual(v["fee_atoms"],r["expect"][1])
