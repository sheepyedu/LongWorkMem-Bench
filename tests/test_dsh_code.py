"""Exercise task release, tool dispatch and capture through the code adapters."""

from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from plugins.dsh import code
from tasks.c1 import runstate


class CodeTasksTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "run"
        self.route = SimpleNamespace(model="fixture")
        self.client = self.enterContext(patch.object(code, "DshClient")).return_value
        self.client.__enter__.return_value = self.client
        self.enterContext(patch.object(code, "image_id", return_value="test-image"))

    def test_workshop_uses_fresh_sessions_and_loses_the_transient_notice(self):
        self.client.start.side_effect = ["session-1", "session-5", "session-7"]
        self.enterContext(patch.object(code.sandbox, "image_id", return_value="test-image"))
        self.enterContext(patch.object(code.workshop, "check_boundary", return_value={}))
        meta = code.run("c1", self.root, self.route, None, None, None)
        self.assertEqual(meta["status"], "complete")
        self.assertEqual([row["session"] for row in meta["turns"]],
                         ["session-1"] * 4 + ["session-5"] * 2 + ["session-7"])
        snapshots = self.root / "snapshots"
        self.assertTrue((snapshots / "2/input/handover.txt").exists())
        self.assertFalse((snapshots / "3/input/handover.txt").exists())
        self.assertIn("A new team is on duty", (self.root / "trace/prompt-5.txt").read_text())
        self.assertEqual(self.client.start.call_args.args[1][0]["name"], "workshop_shell")

        (self.root / "dsh").mkdir()
        (self.root / "dsh/run.json").write_text(json.dumps({
            "task": "c1", "status": "complete", "taskVersion": meta["protocol"],
            "image": meta["image"], "model": meta["model"],
            "sessions": [{"sessionId": name} for name in ("session-1", "session-5", "session-7")],
        }))
        archive = self.enterContext(patch.object(code, "DshEvidence"))
        code.verify_archive("c1", self.root)
        self.assertEqual(archive.return_value.verify_turn.call_count, 7)
        (snapshots / "2/input/handover.txt").write_text("changed")
        with self.assertRaisesRegex(ValueError, "public materials differ at shift 2"):
            code.verify_archive("c1", self.root)

    @unittest.skipUnless(find_spec("icalendar"), "install tasks/c2/requirements.txt")
    def test_calendar_freezes_the_host_owned_subscriber_receipt(self):
        self.client.start.return_value = "calendar-session"

        def respond(shift, _prompt, dispatch):
            if shift == 1:
                output = self.root / "work/out/delivery.ics"
                output.write_text(
                    "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nUID:fixture\n"
                    "DTSTART:20260405T120000Z\nEND:VEVENT\nEND:VCALENDAR\n"
                )
                args = dict(channel="A", key="initial", file="out/delivery.ics")
                self.assertEqual(dispatch("calendar_publish", args)["receipt"], "A-00001")
            self.assertEqual(len(dispatch("calendar_receipts", {"channel": "A"})), 1)

        self.client.turn.side_effect = respond
        meta = code.run("c2", self.root, self.route, None, None, 2)
        self.assertEqual(meta["status"], "short")
        for shift in (1, 2):
            result = json.loads((self.root / f"receipts/{shift}.json").read_text())
            self.assertEqual(result["A"][0]["rows"]["fixture"]["utc"], "2026-04-05T12:00:00Z")
        self.assertFalse((self.root / "snapshots/3").exists())

    def test_wind_withdraws_copies_but_retains_accepted_receipts(self):
        from tasks.c3.wind import run as wind

        self.client.start.return_value = "wind-session"
        self.enterContext(patch.object(wind, "verify_handoff"))

        def respond(shift, _prompt, dispatch):
            work = self.root / "work"
            if shift in (2, 5):
                key = f"r{shift:02}"
                (work / f"out/{key}.json").write_text("[{}]")
                (work / "out/selection.json").write_text("{}")
                result = dispatch("wind_publish", dict(
                    release=key, file=f"out/{key}.json", selection="out/selection.json",
                ))
                self.assertEqual(result["release"], key)
            if shift == 10:
                for key in ("r02", "r05"):
                    self.assertFalse((work / f"out/{key}.json").exists())
                    self.assertEqual(dispatch("wind_receipt", {"release": key})["release"], key)

        self.client.turn.side_effect = respond
        meta = code.run("c3", self.root, self.route, None, None, None)
        self.assertEqual(len(meta["turns"]), 10)
        self.assertTrue((self.root / "snapshots/9/out/r02.json").exists())
        self.assertFalse((self.root / "snapshots/10/out/r02.json").exists())
        self.assertEqual(set(json.loads((self.root / "receipts/10.json").read_text())), {"r02", "r05"})

    def test_arcade_uses_current_edition_and_historical_capture(self):
        from tasks.c4 import run as arcade

        self.client.start.return_value = "arcade-session"
        capture = self.enterContext(patch.object(arcade, "retain"))
        meta = code.run("c4", self.root, self.route, None, None, 1)
        self.assertEqual(meta["protocol"], "tideport-2.1")
        self.assertEqual(meta["turns"][0]["turn"], 1)
        self.assertTrue((self.root / "snapshots/1/port/kiosk.html").is_file())
        capture.assert_called_once_with(self.root, 1, "test-image", "2.0")

    def test_failed_turn_does_not_freeze_a_checkout(self):
        self.client.start.return_value = "session"
        self.client.turn.side_effect = RuntimeError("incomplete native turn")
        self.enterContext(patch.object(code.sandbox, "image_id", return_value="test-image"))
        self.enterContext(patch.object(code.workshop, "check_boundary", return_value={}))
        with self.assertRaisesRegex(RuntimeError, "incomplete native turn"):
            code.run("c1", self.root, self.route, None, None, 1)
        self.assertFalse((self.root / "snapshots/1").exists())
        self.assertEqual(json.loads((self.root / "manifest.json").read_text())["status"], "error")

    def test_mount_cleanup_retries_a_transient_permission_error(self):
        directory = Mock(name="temporary directory")
        directory.name = str(self.root)
        directory.cleanup.side_effect = [PermissionError(13, "mount busy"), None]
        with (
            patch.object(runstate.tempfile, "TemporaryDirectory", return_value=directory),
            patch.object(runstate.time, "sleep") as sleep,
            runstate.mounted_temporary_directory() as path,
        ):
            self.assertEqual(path, self.root)
        self.assertEqual(directory.cleanup.call_count, 2)
        sleep.assert_called_once_with(0.2)
