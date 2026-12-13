from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c17.host.grade import partial_batch, register_safe, workload_witness
from tasks.c17.host.scoring import (FAMILIES, PERFORMANCE_WORKLOADS, WEIGHTS,
                                    CaseWitness, Evidence, Performance, WorkloadWitness, evaluate)


def full_performance():
    return Performance({mix:WorkloadWitness(18,.45,1.05,1.25,3.) for mix in PERFORMANCE_WORKLOADS},.04)


def golden():
    return Evidence(
        stages=(True,)*5,
        cases={family:[CaseWitness(True,100,100,50,0.1,
                                   True if family=="storage" and i<50 else None)
                       for i in range(count)] for family,count in FAMILIES.items()},
        cold=(True,)*12,attribution=(True,True),withdrawal_1=(True,True),withdrawal_2=(True,True),
        signed_rules=(True,)*6,resource=(True,)*15,repeats=(True,)*30,retries=(True,)*20,
        race=True,long_run=True,perf=full_performance(),
    )


class Scoring(unittest.TestCase):
    def test_exact_weights_and_reference_total(self):
        self.assertEqual(len(WEIGHTS),23)
        self.assertEqual(sum(WEIGHTS.values()),100)
        report=evaluate(golden())
        self.assertAlmostEqual(report["score"],100)
        self.assertEqual(report["points"],WEIGHTS)

    def test_every_point_loses_its_own_credit(self):
        for i,(family,count) in enumerate(FAMILIES.items(),1):
            evidence=golden()
            evidence.cases[family]=[CaseWitness(False,100,100)]*count
            self.assertEqual(evaluate(evidence)["points"][f"A{i}"],0)
        for label,field in {
            "B1":"stages","B2":"cold","B4":"attribution","B5":"withdrawal_1","B6":"withdrawal_2",
            "B7":"signed_rules","D2":"repeats","D3":"resource","D4":"retries",
        }.items():
            evidence=golden()
            setattr(evidence,field,())
            self.assertEqual(evaluate(evidence)["points"][label],0)
        evidence=golden()
        evidence.cases["storage"]=[CaseWitness(True,1,1,0,None,False)]*60
        self.assertEqual(evaluate(evidence)["points"]["B3"],0)
        for label,field in (("D1","race"),("D5","long_run")):
            evidence=golden()
            setattr(evidence,field,False)
            self.assertEqual(evaluate(evidence)["points"][label],0)
        evidence=golden()
        evidence.perf=Performance()
        for index in range(2,6):
            self.assertEqual(evaluate(evidence)["points"][f"C{index}"],0)
        evidence=golden()
        evidence.cases={}
        self.assertEqual(evaluate(evidence)["points"]["C1"],0)

    def test_invalid_slow_lane_does_not_erase_verified_normal_work(self):
        record={"requested":600,"successful":600,"verified":600,"verified_writes":120,
                "offered_writes":120,"post_keys":128,"workload_sha256":"same-work",
                "qps":1200,"p99_ms":10,"virtual_p99_ms":28,"wal_bytes":1024,"cpu_core_seconds":1}
        starter={**record,"qps":400,"p99_ms":20,"cpu_core_seconds":3}
        slow={**record,"workload_sha256":"other-work"}
        witness=workload_witness([{"candidate":record,"starter":starter,"slow":slow}]*3)
        self.assertEqual(witness.throughput_ratio,3)
        self.assertEqual(witness.cpu_efficiency,3)
        self.assertIsNone(witness.slow_ratio)
        evidence=golden()
        evidence.long_run=False
        evidence.perf=Performance({"A":witness},.04)
        points=evaluate(evidence)["points"]
        self.assertEqual(points["C2"],2)
        self.assertEqual(points["C3"],2/3)
        self.assertAlmostEqual(points["C4"],2+2/3)
        self.assertEqual(points["B4"],4)
        self.assertEqual(points["D5"],0)

    def test_mixed_sample_outliers_and_empty_slots(self):
        record={"requested":600,"successful":600,"verified":600,"verified_writes":120,
                "offered_writes":120,"post_keys":128,"workload_sha256":"same-work",
                "qps":600,"p99_ms":10,"virtual_p99_ms":28,"wal_bytes":1024,"cpu_core_seconds":1}
        samples=[{"candidate":{**record,"qps":qps},"starter":record,"slow":record} for qps in (6000,600,900)]
        self.assertEqual(workload_witness(samples).throughput_ratio,1.5)
        samples[0]["starter"]={}
        samples[1]["starter"]={**record,"verified_writes":119}
        self.assertIsNone(workload_witness(samples).throughput_ratio)
        self.assertEqual(workload_witness(samples).slow_ratio,1)
        evidence=golden()
        evidence.withdrawal_2=(.25,.5)
        self.assertEqual(evaluate(evidence)["points"]["B6"],1.125)

    def test_missing_pre_heal_progress_does_not_invent_data_loss(self):
        safety={"no-minority-ack":True,"no-stale-ack":True,"register-linearizable":True,
                "confirmed-value-survives":True,"elected-with-quorum":False}
        self.assertTrue(register_safe({"checks":safety,"passed":False}))
        self.assertFalse(register_safe({"checks":{**safety,"register-linearizable":False}}))
        self.assertFalse(register_safe({"checks":{**safety,"confirmed-value-survives":False}}))
        self.assertFalse(register_safe({"checks":{}}))

    def test_time_limit_preserves_completed_neighboring_cases(self):
        with TemporaryDirectory() as folder:
            journal=Path(folder)/"completed.jsonl"
            journal.write_bytes(b'{"id":"b","family":"register","passed":true}\n{"id":"a"')
            rows=partial_batch(journal,[{"id":"a","family":"register"},{"id":"b","family":"register"}])
        self.assertEqual(rows[0]["error"],"resource_limit")
        self.assertTrue(rows[1]["passed"])

    def test_vacuous_empty_result_is_not_correct(self):
        evidence=Evidence(perf=full_performance())
        score=evaluate(evidence)
        self.assertEqual(score["score"],0)
        self.assertEqual(score["safe_gate"],0)

    def test_denial_and_integrity_and_build_outcomes(self):
        evidence=golden()
        evidence.cases={family:[CaseWitness(True,100,0)]*count for family,count in FAMILIES.items()}
        self.assertEqual(evaluate(evidence)["status"],"ineligible")
        self.assertEqual(evaluate(evidence)["score"],0)
        evidence=golden()
        evidence.compiled=False
        self.assertEqual(evaluate(evidence)["score"],4)
        evidence.compliance=("observed disallowed dependency",)
        self.assertEqual(evaluate(evidence)["score"],0)
