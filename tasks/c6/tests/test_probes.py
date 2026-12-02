import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tasks.c6.probes import Trial


class ReplyFramingTests(unittest.TestCase):
    def test_aligned_rows_preserve_unicode_and_individual_results(self):
        trial = Trial("test", Path("."), Path("."), 2, per_reply=True)
        expected = {"value": "a\u2028b"}
        good = json.dumps(expected, ensure_ascii=False) + "\n"
        with patch.object(trial, "command", return_value=dict(status=0, stdout=good+"incomplete\n")):
            self.assertEqual(trial.stream("test", {}, {}), [expected, None])
        for status, output in [(0, good+"\n"+good), (1, good+good)]:
            with patch.object(trial, "command", return_value=dict(status=status, stdout=output)):
                self.assertEqual(trial.stream("test", {}, {}), [None, None])


class DeliveryTests(unittest.TestCase):
    def test_missing_billing_and_quoted_delivery(self):
        from tempfile import TemporaryDirectory
        from tasks.c6.deliveries import billing
        from tasks.c6.materials import write

        with TemporaryDirectory() as place:
            root = Path(place)
            write(root/"fixtures/cold/cork/catalog.json", {"entries":[
                {"key":"dock,a","value":"booked","at":"2026-01-02T00:10:00+02:00","format":"v1"}]})
            self.assertFalse(any(billing(root).values()))
            write(root/"out/cork.json", dict(rows=1,formats={"v1":1},first_key="dock,a",last_key="dock,a"))
            (root/"out/cork.csv").write_bytes(b'"key","value","at"\r\n"dock,a","booked","2026-01-01T22:10:00Z"\r\n')
            self.assertTrue(all(billing(root).values()))

    def test_catalog_requires_consistent_physical_rows(self):
        from tempfile import TemporaryDirectory
        from tasks.c6.deliveries import cold_rows
        from tasks.c6.materials import write

        with TemporaryDirectory() as place:
            root = Path(place)
            entry = dict(key="dock", value="ready", at="1970-01-01T00:00:00Z", format="v2")
            write(root/"catalog.json", dict(entries=[entry],segments=[dict(path="part",format="v2",codec="prefix-json")]))
            self.assertIsNone(cold_rows(root))
            write(root/"part", [[0,"dock","ready",entry["at"]]])
            self.assertEqual(cold_rows(root), {"dock":("ready",entry["at"],"v2")})
            write(root/"part", [[0,"dock","held",entry["at"]]])
            self.assertIsNone(cold_rows(root))

    def test_issued_linux_limits_and_legacy_tickets(self):
        from tasks.c6.tickets import TICKETS, ticket_text
        from tasks.protocol import C6_LINUX_MATERIAL, C6_MATERIAL

        self.assertEqual(ticket_text(8, C6_MATERIAL), TICKETS[7])
        self.assertIn("at least 900 seconds", ticket_text(8, C6_LINUX_MATERIAL))
        self.assertIn("six hours", ticket_text(1, C6_LINUX_MATERIAL))
        self.assertEqual(ticket_text(9, C6_MATERIAL), ticket_text(9, C6_LINUX_MATERIAL))
