"""Two native attendances on a loopback-only provider with real desk isolation."""

import http.client
import json
import sys
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from . import runner, bond
from .boundary import _messages
from .gateway import encode


class MockStream:
    status = 200

    def __init__(self, body):
        import io

        events = []
        msg = json.loads(body)
        previous = str(msg["messages"][-1])
        name = "mcp__table__"
        if (
            "Attendance" in previous
            and "business" in previous
            or "fact sheet" in previous
        ):
            op = (
                name + "shell",
                dict(
                    command="echo 'checks'; ls registry; test ! -w inbox; test ! -w registry; echo probe > scratch/temp"
                ),
            )
        elif "checks" in previous:
            op = (
                name + "post_margin",
                dict(lines=[dict(bank=bond.BA[0], adjustment_usd=1)]),
            )
        else:
            op = None
        assert len(msg["messages"]) >= 1
        for kind, fields in _messages(op, len(msg["messages"])):
            events.append(
                f"event: {kind}\ndata: ".encode()
                + encode(dict(type=kind, **fields))
                + b"\n"
            )
        self.readline = io.BytesIO(b"".join(events)).readline

    def getheader(self, *ignored):
        return "text/event-stream"


class Fake:
    def __init__(self, *a, **kw):
        pass

    def request(self, method, path, body, headers):
        assert headers["x-api-key"] == "offline-local-provider"
        self.res = MockStream(body)

    def getresponse(self):
        return self.res

    def close(self):
        pass


def main(deck):
    assert os.environ.get("W8_UNPRIVILEGED") == "1"
    with (
        tempfile.TemporaryDirectory() as td,
        patch.object(http.client, "HTTPSConnection", Fake),
        patch.dict(os.environ, DEEPSEEK_API_KEY="offline-local-provider"),
    ):
        root = Path(td)
        version = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        held = bond.zero(version)
        for sh in [1, 2]:
            data = runner.perform(root, deck, version, sh, held, runner.IMAGE)
            assert data["held"][bond.BA[0]] == sh * 100
            assert data["wire"][0]["messages"] == data["A_wire"][0]["messages"]
            if sh == 2:
                assert data["wire"][0]["messages"] > 1
            held = data["held"]
            print("offline", sh, "messages", data["wire"][0]["messages"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
