import io
import json
import tempfile
from pathlib import Path
import unittest

from wallguard.gateway import provider_error_code, Gateway, Upstream, _verified_blocks, anthropic_base, omit_host_only_tools, verify_request

RESPONSES = Upstream("https://example.com", "fixture-model", "responses")


class GatewayTests(unittest.TestCase):
    def test_only_desk_namespace_members_are_permitted(self):
        wrapper = {"type": "namespace", "name": "mcp__wallguard__",
                   "tools": [{"type": "function", "name": "shell"}]}
        request = {"model": "fixture-model", "tools": [wrapper, {"type": "function", "name": "view_image"}]}
        permitted = omit_host_only_tools(request)
        self.assertEqual(permitted["tools"], [wrapper])
        verify_request(permitted, RESPONSES)
        with self.assertRaisesRegex(ValueError, "Unexpected tool namespace"):
            verify_request({"model": "fixture-model", "tools": [
                {**wrapper, "tools": [{"type": "function", "name": "view_image"}]},
            ]}, RESPONSES)

    def test_response_cannot_call_host_view_image_or_include_credentials(self):
        for payload in (
            b'data: {"item":{"type":"function_call","name":"view_image"}}\n\n',
            b'data: {"text":"contains-fixture-secret"}\n\n',
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                list(_verified_blocks(io.BytesIO(payload), "text/event-stream", RESPONSES,
                                      b"fixture-secret", b"client-token"))
        clean = b'data: {"item":{"type":"function_call","namespace":"mcp__wallguard__","name":"shell"}}\n\n'
        self.assertEqual(list(_verified_blocks(io.BytesIO(clean), "text/event-stream", RESPONSES,
                                              b"fixture-secret", b"client-token")), [clean])

    def test_ark_api_family_mapping(self):
        url = "https://ark.cn-beijing.volces.com/api/v3"
        self.assertEqual(anthropic_base(url), "https://ark.cn-beijing.volces.com/api/compatible")
        with self.assertRaises(ValueError):
            anthropic_base("https://example.com/api/v3")

    def test_request_archive_records_round_and_route_without_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "wire"
            gateway = Gateway(RESPONSES, "unused-test-key", archive, lambda: 3)
            self.assertEqual(gateway.record_request(b"{}", "/responses/compact"), "000001")
            self.assertEqual(json.loads((archive / "requests.jsonl").read_bytes()), {
                "number": "000001", "round": 3, "route": "/responses/compact",
            })

    def test_records_sse_provider_failure_on_http_success(self):
        block = (b'event: response.failed\n'
                 b'data: {"response":{"status":"failed","error":{"code":"fixture_error","message":"details"}}}\n\n')
        self.assertEqual(provider_error_code(block, "text/event-stream"), "fixture_error")
        with tempfile.TemporaryDirectory() as tmp:
            gateway = Gateway(RESPONSES, "unused-test-key", Path(tmp) / "wire", lambda: 14)
            identifier = gateway.record_request(b"{}", "/responses")
            gateway.record_metadata(identifier, 200, "text/event-stream", provider_error="fixture_error")
            self.assertEqual(gateway.errors_during_round(14), ["fixture_error"])
            self.assertEqual(gateway.errors_during_round(13), [])
