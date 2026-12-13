"""Participant compiler affinity is independent of the scoring process."""

import os
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch


COMPILER = Path(__file__).resolve().parents[1] / "tasks/c7/agent-run/compiler.py"


@unittest.skipUnless(hasattr(os, "sched_setaffinity"), "Linux CPU affinity required")
class ParticipantCompiler(unittest.TestCase):
    def test_compiler_cpu_and_arguments(self):
        for language, cpus in (("cc", {7}), ("c++", {3, 9, 14})):
            with self.subTest(language=language):
                args = [language, "-target", "x86_64-linux-gnu.2.36", "-O0", "a b.c"]
                with (
                    patch.object(sys, "argv", [str(COMPILER), *args]),
                    patch.object(os, "sched_getaffinity", return_value=cpus) as get,
                    patch.object(os, "sched_setaffinity") as pin,
                    patch.object(os, "execv") as execute,
                ):
                    runpy.run_path(str(COMPILER), run_name="__main__")
                get.assert_called_once_with(0)
                if len(cpus) == 1:
                    pin.assert_not_called()
                else:
                    pin.assert_called_once_with(0, {min(cpus)})
                execute.assert_called_once_with(sys.executable, [sys.executable, "-m", "ziglang", *args])
