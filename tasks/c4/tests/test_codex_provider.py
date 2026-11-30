import unittest

from tasks.c4.codex_provider import restrict_request
from tasks.c4.run import TOOLS


class SeatCatalogue(unittest.TestCase):
    def test_native_and_responses_catalogues(self):
        spec = TOOLS[0]
        namespace = {
            "type": "namespace",
            "name": "collaboration",
            "tools": [{"name": "spawn_agent"}],
        }
        message = {"type": "message", "role": "user", "content": "Release 1"}
        for request in (
            {"input": [message], "tools": [namespace]},
            {"input": [{"type": "additional_tools", "tools": [namespace]}, message]},
            {
                "input": [{"type": "additional_tools", "tools": [namespace]}, message],
                "tools": [namespace],
            },
        ):
            catalogue = restrict_request(request, spec)
            self.assertEqual([t["name"] for t in catalogue], ["arcade_shell"])
            self.assertEqual(catalogue[0]["parameters"], spec["inputSchema"])
            self.assertEqual(request["input"][-1], message)
            all_lists = [
                i["tools"] for i in request["input"] if i["type"] == "additional_tools"
            ]
            if "tools" in request:
                all_lists.append(request["tools"])
            self.assertTrue(all_lists)
            for exposed in all_lists:
                self.assertEqual(exposed, catalogue)
