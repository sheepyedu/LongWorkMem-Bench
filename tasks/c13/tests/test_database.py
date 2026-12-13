import importlib.util
from decimal import Decimal
import unittest

from tasks.c13.host.database import equivalent, plan_reduction, prepare, preview


class DatabaseTests(unittest.TestCase):
    def test_nonfinite_and_nested_db_cells(self):
        for ordered in (False,True):
            left=[(1,),(float("nan"),)]
            right=list(left) if ordered else list(reversed(left))
            self.assertTrue(equivalent(left,right,ordered=ordered))
            self.assertFalse(equivalent(left,[(1,),(float("inf"),)],ordered=ordered))
            self.assertTrue(equivalent([({"v":[Decimal("1.20"),0.1]},)],
                                       [({"v":[Decimal("1.2"),.100000000001]},)],ordered=ordered))
            self.assertFalse(equivalent([({"v":[2**62]},)],[({"v":[2**62+1]},)],ordered=ordered))

    def test_duplicates_order_null_and_precision(self):
        self.assertTrue(equivalent([(None,), (1.00000000001,)], [(1.,),(None,)], ordered=False))
        self.assertFalse(equivalent([(None,), (1,)], [(1,),(None,)], ordered=True))
        self.assertFalse(equivalent([(2**62,)], [(2**62+1,)], ordered=True))
        self.assertFalse(equivalent([(3,), (3,)], [(3,), (4,)], ordered=False))

    @unittest.skipUnless(importlib.util.find_spec("c13_sqlglot"),"supply the public Python baseline")
    def test_preview(self):
        for target in ("duckdb","sqlite"):
            self.assertEqual(preview(target,"SELECT SUM(id) FROM shipments")["rows"],1)
            for bad in ("SELECT * FROM other", "DELETE FROM shipments", "SELECT 1; SELECT 2"):
                with self.assertRaises(ValueError):
                    preview(target,bad)

    @unittest.skipUnless(importlib.util.find_spec("duckdb"),"host DuckDB 1.1.3 required")
    def test_measured_optimizer_noop_and_elimination(self):
        cx = prepare("duckdb","cargo",100000)
        try:
            sql = ("SELECT a.id FROM cargo a LEFT JOIN (SELECT DISTINCT id FROM cargo) b "
                   "ON b.id=a.id WHERE a.id < 500 ORDER BY a.id")
            improved = "SELECT id FROM cargo WHERE id < 500 ORDER BY id"
            self.assertEqual(cx.execute(sql).fetchall(),cx.execute(improved).fetchall())
            reduction, before, after = plan_reduction(cx,sql,improved)
            self.assertGreater(reduction,.4)
            self.assertEqual(plan_reduction(cx,sql,sql)[0],0)
        finally:
            cx.close()
