from types import SimpleNamespace
import json
import unittest

from tasks.w1.c17_qwen_read_notice import C17QwenReadNoticeOpener, adapt_read_notices


MODEL = "qwen38-flash-next-fp8"
NOTICE = (
    "[Truncated: PARTIAL view — synthetic.py: showing 10 of 20 lines. "
    "Call Read with offset/limit to page through. Do NOT answer from this "
    "page alone if the answer may be further in the file.]"
)


def synthetic_payload():
    messages = [
        {"role": "system", "content": "Use existing tool results."},
        {"role": "user", "content": "Inspect the synthetic text."},
    ]
    for number in range(9):
        call_id = f"fixture_{number}"
        messages.extend((
            {
                "role": "assistant", "content": None,
                "tool_calls": [{
                    "id": call_id, "type": "function",
                    "function": {"name": "fixture_read", "arguments": "{}"},
                }],
            },
            {"role": "tool", "tool_call_id": call_id, "content": "synthetic result"},
        ))
        if number == 7:
            messages.append({"role": "system", "content": NOTICE})
    messages.append({"role": "user", "content": "Respond OK."})
    return {
        "model": MODEL, "messages": messages, "max_tokens": 1,
        "enable_thinking": False,
        "chat_template_kwargs": {"enable_thinking": False},
        "tools": [{"type": "function", "function": {
            "name": "fixture_read", "parameters": {"type": "object", "properties": {}},
        }}],
    }


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode()


class TestC17QwenReadNotice(unittest.TestCase):
    def test_matches_incident_shape(self):
        payload = synthetic_payload()
        expected = synthetic_payload()
        self.assertEqual(len(payload["messages"]), 22)
        self.assertEqual(
            [index for index, msg in enumerate(payload["messages"]) if msg["role"] == "system"],
            [0, 18],
        )
        expected["messages"][18] = {"role": "user", "content": "[Runtime system notice]\n" + NOTICE}
        self.assertEqual(json.loads(adapt_read_notices(encode(payload))), expected)

    def test_other_system_text_remains_subject_to_provider_validation(self):
        payload = synthetic_payload()
        payload["messages"][18]["content"] = "A later system instruction"
        data = encode(payload)
        self.assertIs(adapt_read_notices(data), data)

    def test_other_provider_is_byte_preserving(self):
        payload = synthetic_payload()
        payload["model"] = "other-provider"
        data = encode(payload)
        self.assertIs(adapt_read_notices(data), data)

    def test_notice_with_no_associated_tool_is_untouched(self):
        payload = synthetic_payload()
        payload["messages"].insert(18, {"role": "user", "content": "Continue."})
        data = encode(payload)
        self.assertIs(adapt_read_notices(data), data)

    def test_opener_sends_the_rewritten_payload(self):
        sentinel = object()
        receipts = []

        def upstream(data):
            receipts.append(json.loads(data))
            return sentinel

        payload = synthetic_payload()
        response = C17QwenReadNoticeOpener(upstream).open(SimpleNamespace(data=encode(payload)), 8)
        self.assertIs(response, sentinel)
        self.assertEqual(receipts[0]["messages"][18]["role"], "user")


if __name__ == "__main__":
    unittest.main()
