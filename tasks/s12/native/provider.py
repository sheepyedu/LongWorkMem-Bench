"""Run on the credential host. Read exactly one whitelisted native Responses call."""

import base64
import json
import os
import sys
from urllib import error, request


def validate_event(line):
    if not line.startswith(b"data:"):
        return
    body = line[5:].strip()
    if not body or body == b"[DONE]":
        return
    event = json.loads(body)
    items = [event.get("item", {}), *event.get("response", {}).get("output", [])]
    for item in items:
        kind = item.get("type", "")
        if (
            kind == "function_call"
            and item.get("name") in ("look", "archive", "notes", "act")
            and item.get("namespace") in (None, "functions")
        ):
            continue
        if kind.endswith("_call"):
            raise RuntimeError(
                "Provider requested an action outside the four seat tools."
            )
    return event


def main():
    row = json.loads(sys.stdin.readline())
    path = row["path"]
    if path not in ("/v1/responses", "/v1/responses/compact"):
        raise ValueError("Unexpected provider path")
    body = base64.b64decode(row["body"], validate=True)
    if json.loads(body).get("model") != "gpt-6.1-terra":
        raise ValueError("Unexpected model")
    base = os.environ["OPENAI_BASE_URL"].rstrip("/")
    url = base + path.removeprefix("/v1")
    req = request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
        },
    )
    try:
        response = request.urlopen(req, timeout=600)
    except error.HTTPError as exc:
        response = exc
    with response:
        print(
            json.dumps(
                {
                    "status": response.status,
                    "type": response.headers.get("Content-Type"),
                    "request_id": response.headers.get("x-request-id"),
                }
            ),
            flush=True,
        )
        stream = "text/event-stream" in response.headers.get("Content-Type", "")
        chunks = (
            iter(response.readline, b"")
            if stream
            else iter(lambda: response.read1(65536), b"")
        )
        usage = None
        returned_model = None
        completed = False
        compact_body = bytearray()
        for data in chunks:
            if stream:
                event = validate_event(data)
                if event and event.get("type") == "response.completed":
                    result = event["response"]
                    usage, returned_model = result.get("usage"), result.get("model")
                    completed = True
            elif path.endswith("/compact") and response.status == 200:
                compact_body.extend(data)
            print(json.dumps({"chunk": base64.b64encode(data).decode()}), flush=True)
        if compact_body:
            result = json.loads(compact_body)
            usage, returned_model = result.get("usage"), result.get("model")
            completed = True
        print(
            json.dumps(
                {
                    "done": True,
                    "completed": completed,
                    "usage": usage,
                    "model": returned_model,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
