"""Exercise the native campaign entry and retained-note comparison without a model."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json, unittest
from tasks.c11.orbitcraft import run


class FakeDesk:
    def __init__(self, root, *_):
        self.root = root
        root.mkdir()
        (root / "trace").mkdir()
        self.error = None
        self.state = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def open(self, n):
        self.state.append(n)
        return f"Attendance {n}"

    def seal(self, *_, **__):
        return {"frozen": len(self.state)}

    def shell(self, cmd):
        return {"exit_code": 0, "output": str(self.state)}


class StubClient:
    count = 0

    def __init__(self, dest, *_, **__):
        self.dest = dest
        self.thread = None

    def __enter__(self):
        self.log = (self.dest / "trace/codex.stderr").open("x")
        return self

    def __exit__(self, *_):
        self.log.close()

    def start(self, *_, **__):
        StubClient.count += 1
        self.thread = str(StubClient.count)
        return self.thread

    def turn(self, n, msg, callback):
        result = callback("orbit_shell", {"command": "list"})
        assert result["output"] == str(list(range(1, n + 1)))
        return f"Done {n}", {}

    def preserve(self, suffix):
        pass


class FakeJudge:
    def __init__(self, *_):
        pass

    def grade(self):
        return {"score": "unit control"}


class Runner(unittest.TestCase):
    def test_modes_preserve_tasks_and_separate_histories(self):
        with TemporaryDirectory() as work:
            for mode, count in (("continuous", 1), ("reset-with-notes", 5)):
                dest = Path(work) / mode
                StubClient.count = 0
                with (
                    patch.object(
                        run.subprocess, "check_output", return_value="test tool"
                    ),
                    patch.object(run, "Desk", FakeDesk),
                    patch.object(run, "FlightClient", StubClient),
                    patch.object(run, "Judge", FakeJudge),
                    patch.object(run, "verify_admission", return_value={}),
                    patch.object(
                        run,
                        "recorded_turn",
                        side_effect=lambda _, n, *a, **k: f"Done {n}",
                    ),
                    patch.object(run, "native_usage", return_value={}),
                ):
                    run.campaign(dest, None, None, None, None, mode=mode)
                meta = json.loads((dest / "run.json").read_bytes())
                self.assertEqual(len({v["thread"] for v in meta["turns"]}), count)
                self.assertEqual(
                    [v["freeze"]["frozen"] for v in meta["turns"]], list(range(1, 6))
                )

    def test_failed_admission_precedes_any_seat_or_client(self):
        with (
            patch.object(
                run, "verify_admission", side_effect=ValueError("open acceptance")
            ),
            patch.object(run, "Desk") as d,
        ):
            with self.assertRaises(ValueError):
                run.campaign(None, None, None, None, None)
            d.assert_not_called()
