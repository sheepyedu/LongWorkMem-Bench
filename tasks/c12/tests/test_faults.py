import unittest
from tasks.c12.host.faults_oci import assess


class AllocationTrials(unittest.TestCase):
    def test_recovery_and_untested_fault_paths(self):
        def trial(group,n):
            if group=="depth":
                return {"status":"completed","passed":n!=10000}
            if n==0:
                return {"status":"completed","correct":True,"recovered":True,
                        "fired":False,"calls":0 if group=="expand" else 17}
            return {"status":"completed","exception":"MemoryError","fired":True,"recovered":n!=9}
        report=assess(trial)
        self.assertEqual(len(report["observations"]),12)
        self.assertEqual(report["oom_depth_pass"],6/12)
        self.assertEqual([x["ordinal"] for x in report["observations"][:3]],[1,9,17])
