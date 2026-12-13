import unittest

from tasks.c12.host.rules import cases, comparison, desk_control, evaluate


class RuleTests(unittest.TestCase):
    def test_five_scope_boundaries_and_context_restoration(self):
        rows = list(cases(42))
        self.assertEqual(len(rows),40)
        for rule in range(5):
            selected = [c for k,c in rows if k==rule]
            self.assertEqual(sum("archive" in c for c in selected),4)
            self.assertEqual(len({tuple(c["context"].values()) for c in selected}),2)
            for c in selected:
                with self.subTest(rule=rule,expr=c["expr"]):
                    before,after = evaluate(desk_control,c)
                    self.assertEqual(before, after)
                    if c["expr"] == "mixed":
                        self.assertEqual(before,[False,2,True,False] if rule==0 else [True,0,False,True])
                    elif c["expr"] == "power":
                        self.assertEqual(before,[False,True] if rule==1 else [True,False])
                    else:
                        self.assertEqual(before,[False,1,True] if rule==1 else [True,2,False])

    def test_one_misapplied_rule_preserves_other_credits(self):
        def wrong_desk(c):
            if c["expr"]=="mixed":
                c = {**c,"context":{**c["context"],"helios":False}}
            return evaluate(desk_control,c)
        self.assertEqual(comparison(wrong_desk,12)["rule_pass"],[0,1,1,1,1])
