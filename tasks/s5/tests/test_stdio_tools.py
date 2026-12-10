"""The MCP bridge must advertise the actual Guandan tools in both modes."""
import json
import subprocess
import sys
import unittest

from tasks.s5.tools import ALLOWED


class StdioToolsTest(unittest.TestCase):
    def test_tool_list_for_each_input_mode(self):
        request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}) + "\n"
        for flags in ([], ["--semantic"]):
            with self.subTest(flags=flags):
                result = subprocess.run(
                    [sys.executable, "-m", "tasks.s5.tools", *flags, "http://localhost", "token"],
                    input=request, text=True, capture_output=True, check=True, timeout=10,
                )
                tools = json.loads(result.stdout)["result"]["tools"]
                self.assertEqual({"mcp__table__" + tool["name"] for tool in tools}, ALLOWED)
