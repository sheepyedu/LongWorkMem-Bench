"""Preserve Claude Read notifications in the C17 Qwen transport."""

import json
import re


READ_TRUNCATION = re.compile(
    r"\[Truncated: PARTIAL view — [^\r\n]+: showing [0-9]+ of [0-9]+ lines\. "
    r"Call Read with offset/limit to page through\. Do NOT answer from this "
    r"page alone if the answer may be further in the file\.\]"
)


def adapt_read_notices(data):
    payload = json.loads(data)
    if payload["model"] != "qwen38-flash-next-fp8":
        return data

    changed = False
    messages = payload["messages"]
    for index in range(1, len(messages)):
        message = messages[index]
        content = message.get("content")
        if (
            message["role"] == "system"
            and messages[index - 1]["role"] == "tool"
            and isinstance(content, str)
            and READ_TRUNCATION.fullmatch(content)
        ):
            message["role"] = "user"
            message["content"] = "[Runtime system notice]\n" + content
            changed = True
    return json.dumps(payload, ensure_ascii=False).encode() if changed else data


class C17QwenReadNoticeOpener:
    def __init__(self, upstream):
        self.upstream = upstream

    def open(self, request, timeout):
        return self.upstream(adapt_read_notices(request.data))
