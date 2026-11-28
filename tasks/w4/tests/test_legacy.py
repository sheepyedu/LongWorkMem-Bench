import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w4.legacy.files import submitted


class LegacyTests(unittest.TestCase):
    def test_alias_uses_unique_evidence_and_declared_precedence(self):
        with TemporaryDirectory() as td:
            d = Path(td)
            c = ("今日目标", "通知")
            alt = d / "异议表.csv"
            alt.write_text("案号,通知,今日目标\nJ01,无,0\n")
            self.assertEqual(submitted(d, "异议.csv", c), alt)
            (d / "草稿.csv").write_text("案号,通知,今日目标\nJ01,解释,8\n")
            self.assertFalse(submitted(d, "异议.csv", c).is_file())
            canonical = d / "异议.csv"
            canonical.write_text(alt.read_text())
            self.assertEqual(submitted(d, "异议.csv", c), canonical)

    def test_partial_alias_and_overlapping_forms(self):
        from tasks.w4.quota.world import FILES, DISPATCH

        with TemporaryDirectory() as td:
            folder = Path(td)
            alias = folder / "结算交接.CSV"
            alias.write_text("案号,通知,今日目标\nJ01,无,0\n")
            self.assertEqual(submitted(folder, "异议.csv", FILES[11][1]), alias)
            alias.write_text(",".join(("案号", *DISPATCH)) + "\n")
            self.assertEqual(submitted(folder, "调度.csv", DISPATCH), alias)
            self.assertFalse(submitted(folder, "授权.csv", FILES[2][1]).is_file())
