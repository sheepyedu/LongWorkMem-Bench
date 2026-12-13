import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.s13.trace_review import filed_batch
from tasks.s13.archive_run import archive
from tasks.s13.rollout_audit import audit_rollout


class FinalArchiveTests(unittest.TestCase):
    def test_retried_accepted_batch_is_one_decision(self):
        def receipt(orders):
            return dict(
                tool="portfolio_and_trade",
                args=dict(op="submit_orders", orders=orders),
                result={"filed": 1},
            )

        orders = [dict(action="BUY", symbol="EQ01", qty=10)]
        self.assertEqual(filed_batch([receipt(orders), receipt(orders)]), orders)
        with self.assertRaises(ValueError):
            filed_batch([receipt([]), receipt(orders)])

    def test_cannot_downgrade_missing_official_score(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "manifest.json").write_text(
                json.dumps(
                    {
                        "status": "complete",
                        "official_score_file": "quarterly-score.json",
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "Missing official"):
                archive(path, path / "release.tar.gz")

    def test_incomplete_audit_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "quarterly-score.json").write_text('{"score":10}')
            (path / "audit.json").write_text(
                '{"status":"complete","quarterly":{"score":10},"issues":[],"windows":[]}'
            )
            with self.assertRaisesRegex(ValueError, "independent replay"):
                archive(path, path / "release.tar.gz")

    def test_missing_or_duplicate_window_rejected_before_replay(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for windows in ([1] * 90, list(range(1, 90))):
                (path / "manifest.json").write_text(
                    json.dumps(
                        {
                            "status": "complete",
                            "turns": [{"window": w, "filed": True} for w in windows],
                        }
                    )
                )
                with self.assertRaisesRegex(ValueError, "90 filed windows"):
                    audit_rollout(path, path)
