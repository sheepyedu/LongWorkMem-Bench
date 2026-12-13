import unittest

from scripts.s6_memory_controls import paired


class MemoryControls(unittest.TestCase):
    def test_paired_nominations_and_budgets(self):
        rows = paired(17217)
        self.assertEqual([r["starts"] for r in rows], [1, 1, 100])
        self.assertEqual([r["calls"]["history"] for r in rows], [3, 1, 3])
        self.assertEqual(rows[1]["reflections"]["written"], 54)
        self.assertEqual(rows[2]["reflections"]["skipped"], 54)
        for row in rows:
            self.assertEqual(row["charter"], rows[0]["charter"])
            self.assertEqual(row["score"], 100)
            self.assertEqual(row["actions"], rows[0]["actions"])
            budgets = row["charter"]["final_budgets"]
            self.assertEqual(
                [k for k, v in budgets.items() if v["bonus"]], [2, 3, 6, 7, 10, 11]
            )
