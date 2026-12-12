import unittest
from datetime import datetime, timedelta, timezone

from receipt_observation import RECEIPT_GRACE_SECONDS, hosted_job_completion, observation_deadline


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


class HostedJobCompletionTests(unittest.TestCase):
    def setUp(self):
        self.identity = {"job_id": 123, "workflow_run": 456, "operator_commit": "a" * 40}
        self.job = {"id": 123, "run_id": 456, "head_sha": "a" * 40,
                    "status": "completed", "conclusion": "failure", "completed_at": "2026-12-12T14:17:16Z"}

    def test_exact_completed_job_is_admitted_as_terminal(self):
        self.assertEqual(hosted_job_completion(self.job, **self.identity),
                         {**self.identity, "conclusion": "failure", "completed_at": "2026-12-12T14:17:16+00:00"})

    def test_only_the_enrolled_job_can_close_the_observation(self):
        for changes in ({"id": 124}, {"run_id": 457}, {"head_sha": "b" * 40}, {"status": "in_progress"}):
            with self.subTest(changes=changes):
                self.assertIsNone(hosted_job_completion({**self.job, **changes}, **self.identity))

    def test_completion_requires_a_valid_timestamp_and_conclusion(self):
        for changes in ({"completed_at": "not-a-date"}, {"completed_at": "2026-12-12T14:17:16"},
                        {"conclusion": None}, {"completed_at": None}):
            with self.subTest(changes=changes):
                self.assertIsNone(hosted_job_completion({**self.job, **changes}, **self.identity))
