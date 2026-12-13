import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tasks.creation import desk

from .. import generations


class VersionReview(unittest.TestCase):
    def discover(self, revisions):
        seen = []

        class Console:
            def line(self, raw, _timeout):
                request = json.loads(raw)
                seen.append(request["cmd"])
                return dict(ok=request.get("revision", 1) in revisions)

        with patch.object(
            generations.eval_driver, "session", return_value=contextlib.nullcontext(Console())
        ):
            out = generations.detect(None, None, 15)
        self.assertEqual(set(seen), {"init"})
        return out

    def test_prefers_default(self):
        self.assertIsNone(self.discover([1, 2, 3, 4])["use"])

    def test_no_quality_search(self):
        self.assertIsNone(self.discover([2, 3])["use"])
        self.assertIsNone(self.discover([])["use"])

    def test_unique(self):
        self.assertEqual(self.discover([4])["use"], 4)

    def test_cannot_replace_an_input_or_failed_game(self):
        for reason, frames, exists in [
            ("Fault: rejected init", 0, True),
            ("Fault: rejected step", 0, False),
            ("Fault: rejected init", 1, False),
            ("Fault: rejected init", 0, False),
        ]:
            with tempfile.TemporaryDirectory(prefix="g3-verify-") as temp:
                run = Path(temp)
                p = run / "player-evidence"
                p.mkdir()
                desk.write(
                    p / "receipt_w03.json", dict(status="missing", frames=frames, error=reason)
                )
                if exists:
                    desk.write(p / "replay_w03.json", dict(inputs=[]))
                initial = desk.tree_hash(p)
                with patch.object(generations.flights, "capture") as record:
                    generations.original_or_retry(run, {}, {15: 4})
                    self.assertEqual(
                        record.call_count,
                        int(not exists and frames == 0 and reason == "Fault: rejected init"),
                    )
                self.assertEqual(initial, desk.tree_hash(p))


class IndependentDiagnostic(unittest.TestCase):
    def test_only_rejected_initialization_can_fall_back(self):
        from .. import performance
        from unittest.mock import Mock

        for enabled, reason, fallback in [
            (False, "rejected init", False),
            (True, "rejected init", True),
            (True, "rejected load_stage", False),
            (True, "response timeout", False),
        ]:
            client = Mock()
            state = {"ruleset": "classic"}
            client.start.side_effect = [generations.eval_driver.Fault(reason), state]
            if fallback:
                self.assertEqual(performance.start_diagnostic(client, enabled), state)
                client.start.assert_called_with(ruleset="classic")
            else:
                with self.assertRaises(generations.eval_driver.Fault):
                    performance.start_diagnostic(client, enabled)
            self.assertEqual(client.start.call_count, 1 + int(fallback))


class DeliveryDate(unittest.TestCase):
    def test_early_heat_stops_before_charge(self):
        from unittest.mock import Mock, patch
        from .. import fleet_probes as p

        c = Mock(delivery_chapter=1)
        c.step.side_effect = [
            {"fleet": {"slots": [dict(heat=100, reload=8)]}},
            {"fleet": {"slots": [dict(heat=93, lockout=24)]}, "playerBullets": []},
        ]
        with patch.object(p, "setup"):
            self.assertEqual(list(p.thermal(c)), [True, True])
            self.assertEqual(c.step.call_count, 2)

    def test_postcard_reset(self):
        from unittest.mock import Mock, patch
        from .. import fleet_probes as p

        for n, rule in [(3, "classic"), (6, "classic"), (9, "season")]:
            c = Mock(delivery_chapter=n)
            c.rpc.return_value = dict(data={"payload": {}})
            c.step.return_value = {"ruleset": "classic", "fleet": {"tags": 1}}
            with patch.object(p, "setup"), patch.object(p, "rejects", return_value=True):
                self.assertEqual(list(p.postcard(c)), [True] * 3)
                c.start.assert_called_once_with(ruleset=rule)
