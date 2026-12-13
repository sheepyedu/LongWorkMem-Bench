from datetime import date, timedelta
import unittest
from tasks.s13.masking import Masker
from tasks.s13.participant import checked


class Privacy(unittest.TestCase):
    def test_mask_repeated_entities_dates_and_issuer_labels(self):
        origin = date(2025, 11, 26)
        mask = Masker(
            {origin: 0, origin + timedelta(days=2): 1}, people=["Jane Howell"]
        )
        text = mask.apply(
            "BDC-Financial reports Belden results. Jane Howell received 2,025 shares on 2025-11-28. "
            "Data source https://\nwww.example.org. RETURN ON INVESTMENT."
        )
        self.assertIn("EQ08-Financial reports EQ08", text)
        self.assertIn("2,025 shares on T+1", text)
        self.assertIn("RETURN ON INVESTMENT", text)
        self.assertNotIn("https://", text)
        self.assertNotIn("Howell", text)

    def test_unpublished_tools_are_refused(self):
        self.assertRaises(
            ValueError,
            checked,
            b'data: {"item":{"type":"function_call","name":"shell"}}',
        )
        self.assertIsNotNone(
            checked(b'data: {"item":{"type":"function_call","name":"market_quote"}}')
        )
