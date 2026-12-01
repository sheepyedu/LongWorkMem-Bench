import unittest
from collections import Counter

from tasks.s8 import folios, lineage, slots
from tasks.s8.lineage_reference import WarehouseClerk


class CustomerFolioTests(unittest.TestCase):
    def test_enrollment_and_evidence_match_published_documents(self):
        originals = {
            line
            for t in range(1, 65)
            for text in (lineage.notice(t), slots.notice(t))
            for line in text.splitlines()
            if " | " in line
        }
        reference = WarehouseClerk()
        for t in range(1, 65):
            self.assertEqual(folios.notice(t), "")
            reference.ingest(lineage.notice(t))
        seen = set()
        for t in range(65, 81):
            boxes = set(folios.covered_boxes(t))
            self.assertEqual(len(boxes), 16)
            self.assertFalse(seen & boxes)
            seen.update(boxes)
            section = folios.notice(t)
            records = [row for row in section.splitlines() if " | " in row]
            self.assertFalse(set(records) - originals)
            kinds = Counter(row.split(" | ")[0] for row in records)
            self.assertEqual(
                [kinds[k] for k in ("FIELD", "SLEEVE", "PACK", "LINK")],
                [32, 32, 16, 32],
            )
            self.assertNotIn("pass-", section)
            self.assertEqual(
                {row.split(" | ")[1] for row in records if row.startswith("PACK | ")},
                boxes,
            )
            partial = WarehouseClerk()
            partial.ingest(section)
            manifest = "Retained-material load list for audit: " + " ".join(
                sorted(boxes)
            )
            self.assertEqual(
                list(partial.instructions(manifest)),
                list(reference.instructions(manifest)),
            )
            load = lineage.notice(t)
            before = list(reference.instructions(load))
            reference.ingest(section)
            self.assertEqual(list(reference.instructions(load)), before)
        self.assertEqual(len(seen), 256)
