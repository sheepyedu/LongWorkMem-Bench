"""The six dialects and the final optimizer rule are C13 additions to SQLGlot 25.34.1."""
import unittest

import c13_sqlglot as warehouse
from sqlglot import exp


class WarehouseTests(unittest.TestCase):
    def test_dialect_semantics(self):
        self.assertEqual(len(warehouse.Dialect.classes), 32)
        for dialect, (base, sql, kind) in warehouse.EXTENSIONS.items():
            with self.subTest(dialect=dialect):
                tree = warehouse.parse_one(sql, dialect)
                self.assertIs(type(tree), getattr(exp, kind))
                self.assertNotEqual(type(warehouse.parse_one(sql, base)), type(tree))
                self.assertEqual(tree.sql(dialect), sql)
                self.assertNotIn(sql.partition("(")[0], tree.sql("duckdb"))

    def test_window_scope_and_idempotence(self):
        self.assertEqual(len(warehouse.RULES), 15)
        q = warehouse.parse_one("WITH a AS (SELECT SUM(x) OVER w AS s FROM t WINDOW w AS (ORDER BY x)) "
                                "SELECT SUM(s) OVER w FROM a WINDOW w AS (PARTITION BY s)")
        out = warehouse.eliminate_window_aliases(q)
        self.assertIn("OVER (ORDER BY x)", out.sql())
        self.assertIn("OVER (PARTITION BY s)", out.sql())
        self.assertEqual(warehouse.eliminate_window_aliases(out.copy()).sql(), out.sql())
