import unittest
import sympy

from tasks.c12.host.stability import steady
from tasks.c12.host import stability_worker


class Stability(unittest.TestCase):
    def test_actual_symbolic_work(self):
        self.assertEqual(stability_worker.steady(sympy,{"start":10,"count":30}),30)
        self.assertEqual(stability_worker.threaded(sympy,{"count":35,"point":7}),[True]*4)

    def test_post_warmup_and_incomplete_work(self):
        def complete(group,c,timeout):
            return c["count"],{"VmHWM":100,"VmRSS":100 if c["start"]<0 else 109}
        result = steady(complete)
        self.assertEqual(result["rss_growth"],.09)
        self.assertEqual(len(result["checkpoints"]),11)
        self.assertFalse(steady(lambda *args:(0,{}))["completed"])
