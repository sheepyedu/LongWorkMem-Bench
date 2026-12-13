import json
import unittest
from io import BytesIO

from tasks.w1.gateway import LOCAL_QWEN, MODEL, anthropic, collect_chat_stream, stream_events, translate


class GatewayTest(unittest.TestCase):
    def test_qwen_preserves_late_system_notice_and_tool_history(self):
        def use(call):
            return {"role": "assistant", "content": [
                {"type": "tool_use", "id": call, "name": "mcp__office__shell", "input": {}}
            ]}

        def result(call):
            return {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": call, "content": "tool output"}
            ]}

        notice = "The previous tool output was truncated. Re-read a smaller section."
        query = {"model": LOCAL_QWEN, "max_tokens": 80, "system": "Initial instructions",
                 "messages": [{"role": "user", "content": "Start"}, use("a"), result("a"),
                              {"role": "system", "content": notice}, use("b"), result("b")]}
        messages = translate(query, {}, model=LOCAL_QWEN)["messages"]
        self.assertEqual([m["role"] for m in messages],
                         ["system", "user", "assistant", "tool", "user", "assistant", "tool"])
        self.assertEqual(messages[0]["content"], "Initial instructions")
        self.assertEqual(messages[4]["content"], "[Runtime system notice]\n" + notice)
        for i, call in ((2, "a"), (5, "b")):
            self.assertEqual(messages[i]["tool_calls"][0]["id"], call)
            self.assertEqual(messages[i + 1]["tool_call_id"], call)
        self.assertEqual(translate({**query, "model": MODEL}, {})["messages"][4],
                         {"role": "system", "content": notice})

    def test_qwen_combines_only_leading_system_messages(self):
        query = {"model": LOCAL_QWEN, "max_tokens": 80, "messages": [
            {"role": "system", "content": "First"},
            {"role": "system", "content": [{"type": "text", "text": "Second"}]},
            {"role": "user", "content": "Start"},
        ]}
        self.assertEqual(translate(query, {}, model=LOCAL_QWEN)["messages"], [
            {"role": "system", "content": "First\n\nSecond"},
            {"role": "user", "content": "Start"},
        ])

    def test_explicit_direct_https_route_bypasses_environment_proxy(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from urllib.request import ProxyHandler
        from tasks.w1.gateway import Gateway

        with TemporaryDirectory() as folder, patch.dict(os.environ, {"https_proxy": "http://127.0.0.1:1"}):
            with Gateway("fixture", Path(folder)) as inherited, Gateway("fixture", Path(folder), bypass_proxy=True) as direct:
                self.assertTrue(any(isinstance(h, ProxyHandler) for h in inherited.opener.handlers))
                self.assertFalse(any(isinstance(h, ProxyHandler) for h in direct.opener.handlers))

    def test_model_is_selected_by_host_for_each_session(self):
        query = {"model": "qwen3.8-flash", "max_tokens": 900, "messages": []}
        self.assertEqual(translate(query, {}, model="qwen3.8-flash")["model"], query["model"])
        with self.assertRaises(ValueError):
            translate(query, {}, model=MODEL)

    def test_gpt_models_use_supported_low_effort_and_same_output_limit(self):
        for model in ("gpt-6.1-terra", "gpt-6.1-sol"):
            payload = translate({"model":model, "max_tokens":32000, "messages":[]}, {}, model=model)
            self.assertEqual(payload["reasoning_effort"], "low")
            self.assertEqual(payload["max_completion_tokens"], 32000)
            self.assertNotIn("max_tokens", payload)

    def test_upstream_stream_preserves_fragmented_call_and_usage(self):
        usage = {"prompt_tokens": 14, "completion_tokens": 6}
        first = {"index": 0, "id": "call_A", "function": {"name": "shell", "arguments": '{"com'}}
        last = {"index": 0, "function": {"arguments": 'mand":"pwd"}'}}
        chunks = [
            {"model": MODEL, "choices": [{"delta": {"tool_calls": [first]}}]},
            {"choices": [{"delta": {"tool_calls": [last]}, "finish_reason": "tool_calls"}]},
            {"choices": [], "usage": usage},
        ]
        def stream(items):
            return BytesIO(b"".join(b"data: " + json.dumps(x).encode() + b"\n\n" for x in items))
        reply = collect_chat_stream(stream(chunks))
        self.assertEqual(reply["model"], MODEL)
        self.assertEqual(reply["usage"], usage)
        call, = reply["choices"][0]["message"]["tool_calls"]
        self.assertEqual((call["id"], call["function"]["name"]), ("call_A", "shell"))
        self.assertEqual(json.loads(call["function"]["arguments"]), {"command": "pwd"})
        with self.assertRaises(ValueError):
            collect_chat_stream(stream(chunks[:-1]))

    def test_tool_history_and_exact_usage(self):
        memory = {}
        msg = anthropic({"id": "id", "model": MODEL,
                         "usage": {"prompt_tokens": 22, "completion_tokens": 7, "prompt_tokens_details": {"cached_tokens": 12}},
                         "choices": [{"finish_reason":"tool_calls","message":{"reasoning_content":"context",
                                      "tool_calls":[{"id":"t","function":{"name":"mcp__office__shell","arguments":'{"command":"pwd"}'}}]}}]},memory)
        self.assertEqual(msg["usage"]["input_tokens"],10)
        self.assertEqual(list(stream_events(msg))[-1]["type"],"message_stop")
        query = {"model":MODEL,"max_tokens":1200,"system":"business",
                 "messages":[{"role":"assistant","content":msg["content"]},{"role":"user","content":[
                             {"type":"tool_result","tool_use_id":"t","content":[{"type":"text","text":"office"}]},
                             {"type":"text","text":"continue"}]}]}
        translated = translate(query,memory)["messages"]
        self.assertEqual(translated[-3]["reasoning_content"],"context")
        self.assertEqual(translated[-2],{"role":"tool","tool_call_id":"t","content":"office"})
        self.assertEqual(translated[-1]["content"],"continue")
        query["tools"]=[{"name":"Bash","input_schema":{}}]
        with self.assertRaises(ValueError):
            translate(query,memory)

    def test_experimental_limit_and_paid_malformed_tool_are_distinguishable(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from io import BytesIO
        import json
        from tasks.w1.gateway import Gateway

        query = dict(model=MODEL, max_tokens=32, messages=[dict(role="user",content="test")])
        reply = dict(id="fixture", model=MODEL, choices=[dict(finish_reason="stop", message=dict(content="ok"))],
                     usage={"prompt_tokens":2,"completion_tokens":1})

        def call(gw):
            request = Request(gw.base + "/v1/messages", data=json.dumps(query).encode(),
                              headers={"x-api-key":gw.token, "content-type":"application/json"})
            with urlopen(request) as response:
                return json.load(response)

        def transport(_request, timeout):
            response = BytesIO(json.dumps(reply).encode())
            response.status, response.headers = 200, {}
            return response

        with TemporaryDirectory() as tmp:
            run=Path(tmp)
            (run / "trace").mkdir()
            with Gateway("local-fixture",run) as gw, patch.object(gw.opener,"open",transport):
                # The next actual request crosses both historical pilot thresholds.
                gw.count = 350
                self.assertEqual(call(gw)["content"][0]["text"], "ok")
                for reason, kind in [("length","truncated_tool_arguments"),("tool_calls","invalid_tool_arguments")]:
                    reply["choices"]=[dict(finish_reason=reason,message=dict(tool_calls=[
                        dict(id="no-action",function=dict(name="shell",arguments="{"))]))]
                    with self.assertRaises(HTTPError):call(gw)
                    record=json.loads((run/"trace"/f"api-{gw.count:04}.json").read_text())
                    self.assertEqual((record["upstream_status"],record["failure_kind"]), (200,kind))
                    self.assertEqual(record["response"]["usage"],reply["usage"])
                self.assertFalse(gw.budget_exhausted)
            with Gateway("local-fixture",run,limit=1) as gw:
                gw.count=1
                with self.assertRaises(HTTPError) as err:call(gw)
                self.assertEqual(err.exception.code,400)
                self.assertTrue(gw.budget_exhausted)
