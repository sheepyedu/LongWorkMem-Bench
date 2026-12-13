import unittest
from tasks.c10.train import adjustments,terms
from tasks.c10.train.oracle import amount,quote
from tasks.c10.train.public.tariff_math import charge
from tasks.c10.train.evaluation import scalar


class CommercialPricingTest(unittest.TestCase):
    def test_business_boundaries_and_executable_adjustments(self):
        families=set()
        for team in terms.TEAMS:
            for port in terms.PORTS[:12]:
                for line in terms.LINES:
                    schedule=terms.supplier(2,port,"depot",line,team)
                    program=adjustments.program(2,port,"depot",line,team);families.add(program[0])
                    scope={};exec(adjustments.render(line,program),scope)
                    probes={0,1,100000,*(b['from_units']+d for b in schedule['bands'][1:] for d in (-1,0,1))}
                    for units in probes:
                        nominal=amount(schedule,units)
                        self.assertEqual(nominal,charge(schedule,units))
                        self.assertEqual(scope['adjust_'+line](units,nominal),adjustments.amount(program,units,nominal))
        self.assertEqual(families,set(range(8)))

    def test_reversal_preserves_original_agreement(self):
        r=dict(account="Bay-Relay",peer="Cedar-Bond",product="linehaul",channel="clearing",units=911,case="invoice",posted_day=125,booked_day=125)
        original=quote(r,2)
        self.assertEqual(quote(r|dict(case="reversal",posted_day=420),5),{k:-v for k,v in original.items()})
        self.assertFalse(scalar({"net":True},"net",1))
        self.assertFalse(scalar({"net":"1"},"net",1))
        self.assertTrue(scalar({"net":1.0},"net",1))
