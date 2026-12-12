import unittest
from datetime import datetime, timedelta, timezone

from receipt_observation import RECEIPT_GRACE_SECONDS, observation_deadline


class ObservationDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 12, 0, 16, 49, tzinfo=timezone.utc)

    def deadline(self, timeout, started_at=None):
        return observation_deadline(timeout, started_at, wall_now=self.now, monotonic_now=30)

    def test_workflow_can_use_six_hours_without_early_relay_shutdown(self):
        workflow_started = self.now - timedelta(seconds=62)
        expected = 30 + 360 * 60 - 62 + RECEIPT_GRACE_SECONDS
        self.assertEqual(self.deadline(360, workflow_started), expected)
        self.assertGreater(expected, 30 + 21100)

    def test_unknown_start_uses_the_full_hosted_budget(self):
        self.assertEqual(self.deadline(360), 30 + 360 * 60 + RECEIPT_GRACE_SECONDS)

    def test_earlier_expiry_still_grants_full_receipt_grace(self):
        self.assertEqual(self.deadline(350, self.now - timedelta(hours=6)),
                         30 + RECEIPT_GRACE_SECONDS)

    def test_rejects_naive_start(self):
        with self.assertRaises(ValueError):
            self.deadline(360, self.now.replace(tzinfo=None))
