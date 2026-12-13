import unittest
from host.performance import account_resources


class KernelResourceAttribution(unittest.TestCase):
    def test_missing_leaf_is_unknown_and_skew_keeps_its_sign(self):
        roles={"ledger":"x","orders":"y"}
        def frame(group,a,b):
            return {"write_bytes":group,"write_operations":group,"cpu_usage_usec":group,
                    "member_usage":{key:{"wbytes":val,"wios":val,"cpu_usage_usec":val}
                                    for key,val in (("x",a),("y",b)) if val is not None}}
        initial=frame(20,6,14)
        full=account_resources(roles,initial,frame(50,20,31))
        self.assertEqual(full["services"]["ledger"]["usage"]["write_bytes"],14)
        self.assertEqual(full["group_minus_members"]["write_bytes"],-1)
        partial=account_resources(roles,initial,frame(50,20,None))
        self.assertIsNone(partial["services"]["orders"]["usage"])
        self.assertIsNone(partial["group_minus_members"]["write_bytes"])
