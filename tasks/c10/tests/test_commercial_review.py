import unittest
from copy import deepcopy
from unittest.mock import patch
from pathlib import Path
from tasks.c10.host.transport import decode,CandidateError
from tasks.c10.host.grade import CARD,EvidenceError
from tasks.c10.train.evaluation import scalar,execute
from tasks.c10.train.reviewed_score import operating_points


class ReviewedContracts(unittest.TestCase):
    def test_monetary_values_keep_exactness_and_partial_credit(self):
        d=decode(b'{"ok":true,"data":{"a":1.00000000000000001,"b":2e0,"c":0.123,"extra":0.2}}',exact_integers=True)
        self.assertFalse(scalar(d,'a',1))
        self.assertTrue(scalar(d,'b',2))
        self.assertFalse(scalar(d,'c',0))
        d=decode(b'{"ok":true,"data":{"x":1e-999}}',exact_integers=True)
        self.assertFalse(scalar(d,'x',0))
        with self.assertRaises(CandidateError):decode(b'{"ok":true,"data":{"x":1,"x":2}}',exact_integers=True)

    def test_published_operating_targets_and_missing_receipts(self):
        row=dict(attempted=150000,accepted=150000,setup_valid=True,linearizable=True,candidate_oom=False,
                 p99_ms=28.,throughput=5100.,peak_bytes=512*2**20)
        e=dict(perf=dict(baseline_rps=3700.,reference_rps=5100.),performance_guard={k:[True] for k in CARD['performance_scope']},load_trials=[row.copy() for _ in range(3)])
        self.assertEqual(operating_points(e),(5,3))
        for key,value in [('peak_bytes',None),('p99_ms',float('nan')),('linearizable',1),('accepted',True)]:
            bad=deepcopy(e);bad['load_trials'][0][key]=value
            with self.subTest(key=key),self.assertRaises(EvidenceError):operating_points(bad)
        e['load_trials'][0]['accepted']-=1
        self.assertEqual(operating_points(e),(0,0))

    def test_host_start_failure_does_not_grade_participant(self):
        import subprocess
        with patch('tasks.c10.train.evaluation.subprocess.check_output',side_effect=subprocess.CalledProcessError(1,'docker')):
            with self.assertRaises(subprocess.CalledProcessError):execute(Path('.'),[{'op':'commercial'}],'tmp')
