"""Inspect an actual native request using an offline, zero-provider SSE fixture."""

import base64
import json
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
from .participant import IsolatedClient
from .public_tools import TOOLS
from .native_run import BRIEF


class OfflineReceipt(IsolatedClient):
    def serve(self):
        self.requests = []
        for line in self.bridge.stdout:
            request = json.loads(base64.b64decode(json.loads(line)["body"]))
            self.requests.append(request)
            item = {
                "type": "message",
                "id": "msg_preflight",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {"type": "output_text", "text": "Desk ready.", "annotations": []}
                ],
            }
            response = {
                "id": "resp_preflight",
                "object": "response",
                "status": "completed",
                "model": "gpt-6.1-terra",
                "output": [item],
                "usage": {"input_tokens": 10, "output_tokens": 3, "total_tokens": 13},
            }
            events = [
                (
                    "response.created",
                    {"response": {**response, "status": "in_progress", "output": []}},
                ),
                (
                    "response.output_item.added",
                    {
                        "output_index": 0,
                        "item": {**item, "status": "in_progress", "content": []},
                    },
                ),
                (
                    "response.output_text.delta",
                    {
                        "item_id": item["id"],
                        "output_index": 0,
                        "content_index": 0,
                        "delta": "Desk ready.",
                    },
                ),
                ("response.output_item.done", {"output_index": 0, "item": item}),
                ("response.completed", {"response": response}),
            ]
            if len(self.requests) == 1:
                call = {
                    "type": "function_call",
                    "id": "fc_preflight",
                    "call_id": "call_preflight",
                    "namespace": "functions",
                    "name": "look",
                    "arguments": "{}",
                    "status": "completed",
                }
                events = [
                    events[0],
                    ("response.output_item.added", {"output_index": 0, "item": call}),
                    ("response.output_item.done", {"output_index": 0, "item": call}),
                    (
                        "response.completed",
                        {"response": {**response, "output": [call]}},
                    ),
                ]
            payload = "".join(
                f"event: {t}\ndata: "
                + json.dumps({"type": t, "sequence_number": i, **v})
                + "\n\n"
                for i, (t, v) in enumerate(events)
            )
            for packet in (
                {"status": 200, "type": "text/event-stream"},
                {"chunk": base64.b64encode(payload.encode()).decode()},
                {},
            ):
                self.bridge.stdin.write(json.dumps(packet).encode() + b"\n")
            self.bridge.stdin.flush()


def inspect(native, relay):
    with TemporaryDirectory() as directory:
        path = Path(directory)
        (path / "trace").mkdir()
        c = OfflineReceipt(
            path, "s12-inspect-" + secrets.token_hex(5), native, relay, None
        )
        invoked = []

        def dispatch(name, args):
            invoked.append((name, args))
            return {"notice": "S12-LOCAL-RECEIPT"}

        with c:
            c.start(BRIEF, TOOLS, language="en")
            answer, _ = c.turn(
                1, "Inspect the desk and confirm you received its notice.", dispatch
            )
        req = c.requests[0]
        offered = [
            *req.get("tools", []),
            *(
                t
                for obj in req.get("input", [])
                if obj.get("type") == "additional_tools"
                for t in obj["tools"]
            ),
        ]
        names = [
            v["name"]
            for t in offered
            for v in (t["tools"] if t["type"] == "namespace" else [t])
        ]
        if (
            set(names) != {"look", "archive", "notes", "act"}
            or invoked != [("look", {})]
            or len(c.requests) != 2
            or "S12-LOCAL-RECEIPT" not in json.dumps(c.requests[1]["input"])
        ):
            raise ValueError(
                f"Native tool contract or receipt differs: {names}, calls={invoked}"
            )
        return {
            "offline": True,
            "external_requests": 0,
            "answer": answer,
            "roundtrip": invoked,
            "request_shapes": [sorted(x) for x in c.requests],
            "tools": [
                {k: v for k, v in t.items() if k in ("name", "type", "tools")}
                for t in offered
            ],
        }


if __name__ == "__main__":
    print(
        json.dumps(
            inspect("longworkmem-s12:codex-0.172.0", "longworkmem-s12:provider-relay"),
            indent=2,
        )
    )
