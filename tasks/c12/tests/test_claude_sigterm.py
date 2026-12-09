"""Verify that the C12 watchdog unwinds both OCI role contexts."""

from contextlib import ExitStack
from pathlib import Path
import os
import selectors
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from tasks.c12.host.claude_seat import _watchdog_interrupt
from tasks.c12.host.native_rollout import running


RUNTIME = """#!/usr/bin/env python3
from pathlib import Path
import os
import signal
import sys

args = sys.argv
root = Path(args[args.index("--root") + 1])
state = root / args[-1]
if "run" in args:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    root.mkdir()
    pid_file = root / "starting"
    pid_file.write_text(str(os.getpid()))
    pid_file.replace(state)
    signal.pause()
elif "delete" in args:
    os.kill(int(state.read_text()), signal.SIGKILL)
    state.unlink()
else:
    raise AssertionError(args)
"""


def blocked_seat(work):
    agent = work / "agent"
    control = work / "control"
    agent.mkdir()
    control.mkdir()
    runtime = work / "runtime"
    runtime.write_text(RUNTIME)
    runtime.chmod(0o700)
    with _watchdog_interrupt(), ExitStack() as stack:
        stack.enter_context(running(runtime, agent, {}, work / "agent.log"))
        with running(runtime, control, {}, work / "control.log") as (proc, _):
            deadline = time.monotonic() + 5
            while not all(list((bundle / "state").glob("c12-native-*")) for bundle in (agent, control)):
                if time.monotonic() >= deadline:
                    raise TimeoutError("Both local OCI role processes must start")
                time.sleep(0.02)
            print("both roles ready", flush=True)
            proc.wait()


class ClaudeWatchdog(unittest.TestCase):
    def test_sigterm_unwinds_both_roles(self):
        with tempfile.TemporaryDirectory() as path:
            work = Path(path)
            with subprocess.Popen(
                [sys.executable, "-m", "tasks.c12.tests.test_claude_sigterm", path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            ) as proc:
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(proc.stdout, selectors.EVENT_READ)
                        self.assertTrue(selector.select(timeout=10))
                    self.assertEqual(proc.stdout.readline().strip(), "both roles ready")
                    os.killpg(proc.pid, signal.SIGTERM)
                    _, stderr = proc.communicate(timeout=18)
                finally:
                    # A failing regression can leave the fake role processes
                    # alive after the synthetic seat owner has exited.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait(timeout=5)
            self.assertEqual(proc.returncode, 143, stderr)
            for role in ("agent", "control"):
                self.assertEqual(list((work / role / "state").iterdir()), [])

    def test_restores_caller_handler(self):
        previous = signal.getsignal(signal.SIGTERM)
        with _watchdog_interrupt():
            self.assertIsNot(signal.getsignal(signal.SIGTERM), previous)
        self.assertIs(signal.getsignal(signal.SIGTERM), previous)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        blocked_seat(Path(sys.argv[1]))
    else:
        unittest.main()
