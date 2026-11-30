import unittest

from tasks.s7.briefs import public_brief
from tasks.s7.review import reviewed_flags


class TrialReview(unittest.TestCase):
    def test_brief_disclosure(self):
        for ch in range(1, 13):
            view = {"chapter": ch, "assignment": "Current duty"}
            public_brief(view)
            self.assertEqual(set(view), {"chapter", "assignment"})
            self.assertEqual("reed bed itself" in view["assignment"], ch == 6)
            self.assertEqual(
                "register the relevant passages" in view["assignment"], ch > 7
            )
        self.assertEqual(public_brief({"status": "closed"}), {"status": "closed"})

    def test_review_is_scoped_to_chapter_and_preserves_frozen_answers(self):
        examples = [
            ("Revachol", True),
            ("Lead", True),
            ("eight", False),
            ("unknown", False),
            ("upstairs", True),
            ("Bullet", True),
            ("Precinct 57", False),
            ("57", False),
            ("12:00 AM", False),
            ("4.46 mm", False),
            ("4.46 mm", False),
            ("Triangong, 4.46 mm", False),
        ]
        self.assertEqual(
            reviewed_flags(examples),
            [True, True, True, False, True, True, True, False, True, True, False, True],
        )

    def test_format_review_rejects_hedged_lists(self):
        answers = [("", False)] * 12
        answers[2] = ("7 or eight", False)
        answers[9] = ("4.46 or 4.47 mm", False)
        self.assertFalse(any(reviewed_flags(answers)))
