"""Public synthetic receipts, with optional offline Docker regrading."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from plugins.dsh import __main__ as cli, compare, nightline
from plugins.dsh.bridge import append_json
from tasks.c5 import scenario


IMAGE = "sha256:" + "1" * 64
SCORE = dict(total=0, tracks=dict(new=0, continued=0, regression=0), shifts={})


def fixture(root, play, *, metadata, **kwargs):
    events = root / "dsh/events.jsonl"
    events.parent.mkdir()
    (root / "dsh/calls.jsonl").touch()
    session = "fixture"

    def turn(shift, prompt):
        for event in [
            dict(type="user/message", data=dict(source=dict(kind="user"), content=[dict(type="text", text=prompt)])),
            dict(type="turn/end", data=dict(reason=dict(kind="completed"))),
        ]:
            append_json(events, dict(shift=shift, attempt=shift, method="session.event",
                                     payload=dict(sessionId=session, event=event)))
    play(turn)
    status = "short" if metadata["stopAfter"] < metadata["shifts"] else "complete"
    scenario.write(root / "dsh/run.json", dict(metadata, sessionId=session, provider="fixture", model="sample",
                                              status=status, elapsedSeconds=10, usage=dict(totalTokens=None)))


class Nightline(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "trial"

    def capture(self, **options):
        with patch.object(nightline, "image_id", return_value=IMAGE), patch.object(nightline, "run", fixture), \
             patch.object(nightline.c5_run, "verify_input") as verify:
            nightline.start(self.root, None, **options)
            self.assertEqual(verify.call_count, options.get("stop_after", 8))
            for call in verify.call_args_list:
                self.assertEqual(call.kwargs["image"], IMAGE)

    @patch.object(nightline, "grade", return_value=SCORE)
    def test_receipts_and_zero_score(self, grade):
        self.capture()
        self.assertEqual(compare.summarize(self.root, verify=True)[3:],
                         ("complete", "8/8", 0, 0, 0, 0, 10, None))
        self.assertEqual(grade.call_count, 2)
        self.assertEqual(grade.call_args.args, (self.root, IMAGE))
        with patch.object(cli, "load_route") as route, redirect_stdout(StringIO()) as output:
            cli.main(["c5", str(self.root), "--replay"])
            self.assertEqual(json.loads(output.getvalue()), SCORE)
            route.assert_not_called()
        with redirect_stdout(StringIO()) as output:
            compare.main([str(self.root)])
            self.assertIn("8/8 | 0 | 0 | 0 | 0", output.getvalue())

    def test_short_run_is_unscored(self):
        self.capture(stop_after=2)
        self.assertEqual(compare.summarize(self.root)[3:6], ("short", "2/8", None))
        with self.assertRaises(ValueError):
            nightline.replay(self.root)

    def test_changed_prompt_or_abandoned_attempt_rejected(self):
        self.capture()
        ticket = self.root / "snapshots/4/input/ticket.txt"
        original = ticket.read_text()
        ticket.write_text("changed")
        with self.assertRaisesRegex(ValueError, "ticket"):
            nightline.replay(self.root)
        ticket.write_text(original)
        append_json(self.root / "dsh/calls.jsonl", dict(sessionId="other", shift=4, attempt=1))
        with self.assertRaisesRegex(ValueError, "session or attempt"):
            nightline.replay(self.root)

    def test_unfinished_host_call_rejected(self):
        self.capture()
        append_json(self.root / "dsh/calls.jsonl", dict(sessionId="fixture", shift=1, attempt=1,
                    phase="started", name="nightline_shell", callId="one", args={"command": "pwd"}))
        with self.assertRaisesRegex(ValueError, "Unfinished DSH host receipt"):
            nightline.replay(self.root)

    def test_verify_compares_all_checks_even_when_totals_match(self):
        self.capture()
        with patch.object(nightline, "grade", side_effect=[SCORE, SCORE | {"shifts": {"1": []}}]):
            with self.assertRaisesRegex(ValueError, "regrade differs"):
                compare.summarize(self.root, verify=True)

    @unittest.skipUnless(os.environ.get("DSH_C5_DOCKER_TEST"), "needs local Nightline Docker image")
    def test_real_docker_starter(self):
        with patch.object(nightline, "run", fixture):
            nightline.start(self.root, None)
        self.assertEqual(compare.summarize(self.root)[4:9], ("8/8", 0, 0, 0, 0))
