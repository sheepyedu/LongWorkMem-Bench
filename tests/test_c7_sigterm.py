"""Check C7 seat cleanup with a real signal and an isolated fake Docker."""

import importlib.util
import json
import os
from contextlib import nullcontext
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch


LIVE = Path(__file__).resolve().parents[1] / "tasks/c7/agent-run/live.py"


def run_fixture(work, behavior):
    spec = importlib.util.spec_from_file_location("ranklab_live", LIVE)
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    live.LAB = work / "lab"
    orders = live.LAB / "public/orders"
    orders.mkdir(parents=True)
    for stage in range(1, 6):
        (orders / f"{stage:02}.md").write_text("Synthetic order")
    container = work / "container"

    def docker(action, *args, stdout=None, **kwargs):
        if action == "run":
            assert "--init" in args and args[-1] == "infinity"
            container.write_text(args[args.index("--name") + 1])
            if behavior == "starting":
                os.kill(os.getpid(), signal.SIGTERM)
        elif action == "rm":
            assert container.read_text() == args[-1] and kwargs["timeout"] == 12
            if behavior == "starting":
                os.kill(os.getpid(), signal.SIGTERM)
            container.unlink()
        elif action == "exec":
            stdout.write(b"synthetic snapshot")

    def run_claude(run, stage, gateway, session, prompt, client, **kwargs):
        config = client / "config"
        config.mkdir(exist_ok=True)
        (config / "fixture.jsonl").write_text("synthetic transcript\n")
        if behavior == "fail":
            raise ValueError("synthetic task failure")
        if behavior == "terminate":
            subprocess.run(
                [sys.executable, "-c", "import time; print('tool ready', flush=True); time.sleep(60)"],
                check=True,
            )
        return 1

    gateway_module = ModuleType("tasks.w1.gateway")
    gateway_module.Gateway = lambda *args, **kwargs: nullcontext()
    gateway_module.URL = "unused"
    claude_module = ModuleType("tasks.w1.claude")
    claude_module.run_claude = run_claude
    with (
        patch.dict(sys.modules, {"tasks.w1.gateway": gateway_module, "tasks.w1.claude": claude_module}),
        patch.object(live.subprocess, "check_output", return_value="synthetic"),
        patch.object(live, "docker", side_effect=docker),
    ):
        live.main(work / "run", key="unused")


class RankLabTermination(unittest.TestCase):
    def test_cleanup_after_success_failure_and_group_sigterm(self):
        for behavior, code, status in [("complete", 0, "complete"), ("fail", 1, "failed"), ("terminate", 143, "failed"), ("starting", 143, "failed")]:
            with self.subTest(behavior=behavior), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                args = [sys.executable, __file__, behavior, str(work)]
                with subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True
                ) as proc:
                    try:
                        if behavior == "terminate":
                            with selectors.DefaultSelector() as selector:
                                selector.register(proc.stdout, selectors.EVENT_READ)
                                self.assertTrue(selector.select(timeout=5))
                            self.assertEqual(proc.stdout.readline().strip(), "tool ready")
                            self.assertTrue((work / "container").is_file())
                            os.killpg(proc.pid, signal.SIGTERM)
                        stdout, stderr = proc.communicate(timeout=15)
                    finally:
                        if proc.poll() is None:
                            os.killpg(proc.pid, signal.SIGKILL)
                            proc.wait(timeout=5)
                self.assertEqual(proc.returncode, code, (stdout, stderr))
                self.assertFalse((work / "container").exists())
                manifest = json.loads((work / "run/manifest.json").read_text())
                self.assertEqual(manifest["status"], status)
                self.assertIn("ended", manifest)
                self.assertEqual(len(manifest["turns"]), 5 if behavior == "complete" else 0)
                if behavior in ("terminate", "starting"):
                    self.assertEqual(manifest["failure_type"], "_SeatTerminated")
                if behavior != "starting":
                    self.assertTrue((work / "run/native/fixture.jsonl").is_file())


if __name__ == "__main__":
    if len(sys.argv) == 3:
        run_fixture(Path(sys.argv[2]), sys.argv[1])
    else:
        unittest.main()
