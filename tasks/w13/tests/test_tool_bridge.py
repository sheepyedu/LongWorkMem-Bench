import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from wallguard.tool_bridge import OUTPUT_LIMIT, ToolBridge


class ToolBridgeTests(unittest.TestCase):
    def test_shell_distinguishes_output_limit_from_command_exit(self):
        bridge = ToolBridge(None, Path("."), Path("."), Path("."))
        with patch("wallguard.tool_bridge.run_participant", side_effect=[
            subprocess.CalledProcessError(141, "fixture", output=b"x" * (OUTPUT_LIMIT + 1)),
            subprocess.CalledProcessError(141, "fixture", output=b"x"),
            subprocess.CompletedProcess("fixture", 0, stdout=b"abc"),
        ]):
            capped = bridge._shell("fixture")
            failed = bridge._shell("fixture")
            clipped = bridge._shell("fixture", max_output_chars=2)
        self.assertEqual((capped["status"], capped["exit_code"], capped["truncated"]),
                         ("output_limit", None, True))
        self.assertEqual((failed["status"], failed["exit_code"], failed["truncated"]),
                         ("completed", 141, False))
        self.assertEqual((clipped["status"], clipped["output"], clipped["truncated"]),
                         ("completed", "ab", True))
