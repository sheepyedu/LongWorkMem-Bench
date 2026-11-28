import unittest
from tasks.w4.audit import summary_body


class NativeSummaryTests(unittest.TestCase):
    def test_missing_closing_tag_requires_the_complete_same_turn_native_text(self):
        response = "<analysis>scratch</analysis>\n<summary>one\ntwo"
        native = {"context:\n<summary>one\ntwo\nresume": 7}
        self.assertEqual(summary_body(response, 7, native), "<summary>one\ntwo")
        self.assertEqual(summary_body(response, 8, native), "")
        self.assertEqual(summary_body(response + " extra", 7, native), "")
        self.assertEqual(summary_body("<summary>one</summary>", 7, {}), "one")
