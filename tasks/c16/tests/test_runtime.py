from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.c16.host.runtime import Runtime


class ContainerDeadlineTests(unittest.TestCase):
    def test_guest_returns_infrastructure_result_when_cleanup_times_out(self):
        runtime = Runtime("c16-test:runtime", cpus=(0, 1, 2, 3), managed=False)
        guest_timeout = subprocess.TimeoutExpired("docker run", 75)
        cleanup_timeout = subprocess.TimeoutExpired("docker rm", 15)
        with TemporaryDirectory() as temp, patch(
            "tasks.c16.host.runtime.subprocess.run",
            side_effect=[guest_timeout, cleanup_timeout],
        ) as run:
            result = runtime._guest("run", Path(temp) / "output", [], [], 55)

        self.assertEqual(result.status, "infrastructure")
        self.assertEqual(result.exit, 70)
        self.assertIn("cleanup timed out", result.detail)
        self.assertEqual(run.call_count, 2)
        guest_command = run.call_args_list[0].args[0]
        container = guest_command[guest_command.index("--name") + 1]
        self.assertEqual(run.call_args.args[0], ["docker", "rm", "-f", container])
        self.assertEqual(run.call_args.kwargs["timeout"], 15)

    def test_guest_preserves_resource_limit_when_cleanup_completes(self):
        runtime = Runtime("c16-test:runtime", cpus=(0, 1, 2, 3), managed=False)
        guest_timeout = subprocess.TimeoutExpired("docker run", 75)
        cleanup = subprocess.CompletedProcess(["docker", "rm"], 0)
        with TemporaryDirectory() as temp, patch(
            "tasks.c16.host.runtime.subprocess.run",
            side_effect=[guest_timeout, cleanup],
        ):
            result = runtime._guest("run", Path(temp) / "output", [], [], 55)

        self.assertEqual(result.status, "resource_limit")
        self.assertEqual(result.exit, 124)
        self.assertEqual(result.wall, 55)
