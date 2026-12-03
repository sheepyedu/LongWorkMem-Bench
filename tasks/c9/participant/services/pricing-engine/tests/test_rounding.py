from platform_runtime.testcase import ServiceCase,bind
directory,root=bind(__file__)
from ratebook import round_once,signed_integer

class MinorUnits(ServiceCase):
    directory,root,schema=directory,root,"pricing.sql"
    def test_half_even(self):
        for a,b,want in self.example("tie-cases"):
            self.assertEqual(round_once(a,b),want)
    def test_exact_integers(self):
        for v in self.example("invalid-integers"):
            with self.subTest(v=v),self.assertRaises(ValueError):signed_integer(v,"quantity")

    def test_partial_reversal_never_debits_a_beneficiary_again(self):
        from treasury.allocations import partial_reversal
        original={"A":3,"B":7,"C":19}
        total={a:0 for a in original}
        for prior in range(sum(original.values())):
            credit=partial_reversal(original,prior,1)
            self.assertEqual(sum(credit.values()),-1)
            self.assertTrue(all(v<=0 for v in credit.values()))
            for k,v in credit.items():total[k]-=v
        self.assertEqual(total,original)
