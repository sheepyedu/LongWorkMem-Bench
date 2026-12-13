import unittest

from scripts.s5_notice_controls import EXPIRY, documents, informed, position


class NoticeControls(unittest.TestCase):
    def test_expiry_removal_keeps_dates_and_results(self):
        original, stripped = documents(False), documents(True)
        self.assertEqual(set(original), set(stripped))
        changed = [key for key in original if original[key] != stripped[key]]
        self.assertEqual(len(changed), 320)
        for key in changed:
            self.assertTrue(key.startswith("archive/"))
            self.assertEqual(stripped[key] + EXPIRY, original[key])

    def test_scope_and_delivery_are_separate(self):
        for k in (2, 8, 9):
            for strip in (False, True):
                desk = position(k, strip)
                self.assertFalse(informed(desk, False, False)[0])
                self.assertEqual(informed(desk, True, False), (k == 8, None))
                self.assertEqual(
                    informed(desk, False, True), (k == 8, 0 if strip else 320)
                )
