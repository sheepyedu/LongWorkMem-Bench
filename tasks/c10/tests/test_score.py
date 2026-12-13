import unittest
from tasks.c10.host.grade import grade,curve,CARD,EvidenceError


def evidence():
    e={f"B{i:02}":{"at_release":[True],"last_release":[True]} for i in range(1,11)}
    e.update({f"X{i:02}":{"triggered":[True],"neighbor":[True]} for i in range(1,7)})
    for i,n in enumerate((22,28,31,19,10),1):e[f"L{i}"]={str(k):[True,True] for k in range(n)}
    for i in range(1,4):e[f"M{i}"]=[True]
    e.update(perf=dict(attempted=150000,accepted=150000,setup_valid=True,linearizable=True,p99_ms=9.,candidate_oom=False,
                       baseline_rps=100.,reference_rps=5000.,throughput=5500.,peak_bytes=100000000),
             performance_guard={k:[True] for k in CARD['performance_scope']},
             V1=[True]*6,V2=[True]*3000,A1=dict(single=[True]*10,combinations=[True]*6,innocent=[True]*8),
             A2=[True]*5)
    return e


class ScoreContracts(unittest.TestCase):
    def test_cap_and_every_score(self):
        e=evidence();self.assertEqual(grade(e)['total'],100.)
        for unit in CARD['units']:
            e=evidence()
            if unit[0]=='B':e[unit]['last_release'][0]=False
            elif unit[0]=='X':e[unit]['neighbor'][0]=False
            elif unit[0]=='L':e[unit]['0'][0]=False
            elif unit[0] in ('M','V') or unit=='A2':e[unit][0]=False
            elif unit=='A1':e[unit]['single'][0]=False
            elif unit=='P1':e['perf']['p99_ms']=28.
            elif unit=='P2':e['perf']['peak_bytes']=431*2**20
            outcomes=grade(e)['points'];self.assertEqual([k for k,v in outcomes.items() if v<CARD['units'][k]],[unit])
    def test_reproducible_performance_gate_and_technical_errors(self):
        e=evidence();self.assertEqual((curve(200),curve(28),curve(9)),(0.,.85,1.))
        e['performance_guard']['X05']=[False]
        scores=grade(e)['points'];self.assertEqual((scores['P1'],scores['P2']),(0,0))
        e['V2'].pop()
        with self.assertRaises(EvidenceError):grade(e)
