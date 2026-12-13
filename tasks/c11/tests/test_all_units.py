import unittest
from tasks.c11.tests.test_score import receipts,batch
from tasks.c11.author.score import measure


class LossControls(unittest.TestCase):
    def test_single_dimension_and_known_shared_inputs(self):
        base=receipts()
        expected=measure(base)['points']
        for unit in expected:
            e=receipts();changed={unit}
            if unit in ('O1','O2','O3'):
                # The independently declared worst-decile score consumes the same final outcomes.
                e[unit]=batch(len(e[unit]),15);changed.add('O4')
            elif unit=='O4':
                # Keep the mean by moving equal amounts on opposite sides of the linear segment.
                e['O1']=batch(30,45)
                before=measure(e)['points'];e['O1'][0]=batch(1,30)[0]
                from dataclasses import replace
                e['O1'][1]=replace(e['O1'][1],value=60)
                after=measure(e)['points']
                self.assertAlmostEqual(after['O1'],before['O1'])
                self.assertLess(after['O4'],before['O4']);continue
            elif unit.startswith('M'):e[unit]=batch(20,10)
            elif unit.startswith('H'):e[unit][0]=False
            elif unit=='E1':e['profile_curves']=[[batch(4,10)] for _ in range(5)]
            elif unit=='E2':e['fixed']=[e['route']]
            elif unit=='E3':e['half_second']=batch(20,10)
            elif unit=='V1':
                # Zero-yield plans can be legal; readiness requires a real delivery.
                from dataclasses import replace
                e['O3'][0]=replace(e['O3'][0],value=0)
                changed.update(('O3','O4'))
            elif unit=='V2':e['deterministic_builds'][1]=False
            after=measure(e)['points']
            self.assertEqual({k for k in expected if abs(after[k]-expected[k])>1e-8},changed,unit)
