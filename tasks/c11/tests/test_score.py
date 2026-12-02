import unittest
from dataclasses import replace
from tasks.c11.author.bounds import quality, relaxation_lp
from tasks.c11.author.instances import Mission
from tasks.c11.author.score import Trial, measure, IncompleteEvidence


def batch(n,value=80):
    return [Trial(str(i),True,value,10,80,100) for i in range(n)]


def receipts():
    h={k:batch(n) for k,n in (('O1',30),('O2',20),('O3',20))}
    h.update({f'M{i}':batch(20) for i in range(1,5)})
    h.update({f'H{i}':[True]*12 for i in range(1,7)})
    h.update(profile_curves=[[batch(4,10),batch(4)] for _ in range(5)],route=batch(3),
             fixed=[batch(3,50)],half_second=batch(20),deterministic_builds=[True]*5)
    return h


class Score(unittest.TestCase):
    def test_feasible_integer_bound(self):
        m=Mission(200,1,((1000,1000,100,30,2,1,0,80,40,9000,10),),
                  ((13,4,150,1),(17,4,150,1)),
                  (("I",0,0,0,60,0,0,1,4),("I",0,1,0,60,0,0,1,4),("G",0,0,80,83,0,0,1,4)))
        self.assertEqual(relaxation_lp(m)['bound'],17)
    def test_anchor_and_surplus(self):
        self.assertEqual([quality(x,10,80,100) for x in [0,10,80,100]],[0,0,.85,1])
        with self.assertRaises(ValueError):quality(40,20,20,100)
    def test_independent_scores(self):
        h=receipts();first=measure(h)
        self.assertEqual(len(first['points']),19)
        for u in [f'H{i}' for i in range(1,7)]:
            h=receipts();h[u][0]=False;after=measure(h)
            self.assertEqual([k for k in first['points'] if first['points'][k]!=after['points'][k]],[u])
        h=receipts();h['O2'][0]=replace(h['O2'][0],valid=False,value=0)
        after=measure(h);self.assertEqual({k for k in after['points'] if after['points'][k]!=first['points'][k]},{'O2','O4','V1'})
    def test_missing_never_becomes_zero(self):
        h=receipts();h['O1'].pop()
        with self.assertRaises(IncompleteEvidence):measure(h)
        h=receipts();h['fixed'][0][0]=replace(h['fixed'][0][0],case="different")
        with self.assertRaises(IncompleteEvidence):measure(h)
