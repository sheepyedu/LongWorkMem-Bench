import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("_warehouse_core") and importlib.util.find_spec("c13_sqlglot"),
                     "supply a compiled native reference and the public baseline")
class NativeBatchTests(unittest.TestCase):
    def test_preserves_empty_statements_and_quoted_delimiters(self):
        import c13_sqlglot as reference
        import sqlglot_c as native
        for sql in ("",";a","a;;b;","SELECT 'a;b'; SELECT 2"," ; ; ","-- note"):
            with self.subTest(sql=sql):
                expected=[v.sql() if v is not None else None for v in reference.parse(sql)]
                self.assertEqual([v.sql() if v is not None else None for v in native.parse(sql)],expected)
                self.assertEqual(native.transpile(sql),reference.transpile(sql))
        self.assertEqual(native.parse_one("SELECT 1; SELECT 2").sql(),"SELECT 1")

    def test_batch_error_uses_original_line_and_column(self):
        import sqlglot_c as native
        with self.assertRaises(native.ParseError) as observed:
            native.parse("SELECT 1;\nSELECT )")
        error=observed.exception.errors[0]
        self.assertEqual((error["line"],error["col"],error["highlight"]),(2,8,")"))
