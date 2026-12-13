import os
import unittest
from unittest.mock import patch

from tasks.c15.host.runtime import docker_command


class DockerCommandTests(unittest.TestCase):
    def test_configured_cpu_set_is_passed_to_docker(self):
        with patch.dict(os.environ, clear=True):
            default = docker_command("runtime", "seat")
        with patch.dict(os.environ, {"C15_CPUSET": "4,5,6,7"}, clear=True):
            configured = docker_command("runtime", "seat")

        self.assertNotIn("--cpuset-cpus", default)
        self.assertEqual(configured, [*default, "--cpuset-cpus", "4,5,6,7"])
