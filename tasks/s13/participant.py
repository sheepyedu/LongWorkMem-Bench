"""Run the native Codex client on an internal bridge; keep data and credentials on the host."""

import base64
import json
from urllib import request, error

from tasks.s12.participant import IsolatedClient
from tasks.s12.provider_trace import Inputs
from .tools import TOOLS

ORIGIN = "https://cn.affordablerouter.com/v1"
ALLOWED = {t["name"] for t in TOOLS}


def checked(line):
    if not line.startswith(b"data:"):
        return
    payload = line[5:].strip()
    if not payload or payload == b"[DONE]":
        return
    event = json.loads(payload)
    for item in [event.get("item", {}), *event.get("response", {}).get("output", [])]:
        kind = item.get("type", "")
        if kind.endswith("_call") and not (
            kind == "function_call"
            and item.get("name") in ALLOWED
            and item.get("namespace") in (None, "functions")
        ):
            raise ValueError("Provider returned an unavailable tool")
    return event


class DeskClient(IsolatedClient):
    def __init__(self, path, network, native, relay, key, effort):
        super().__init__(path, network, native, relay, None, effort)
        if not key:
            raise ValueError("Missing authorized provider credential")
        self._credential = key

    def serve(self):
        def send(data):
            self.bridge.stdin.write(
                json.dumps(data, separators=(",", ":")).encode() + b"\n"
            )
            self.bridge.stdin.flush()

        try:
            with (
                (self.run / "trace/upstream.jsonl").open("x", buffering=1) as audit,
                Inputs(self.run / "trace") as inputs,
            ):
                for idx, line in enumerate(self.bridge.stdout):
                    packet = json.loads(line)
                    path = packet["path"]
                    if path not in ("/v1/responses", "/v1/responses/compact"):
                        raise ValueError("Unknown provider endpoint")
                    payload = base64.b64decode(packet["body"], validate=True)
                    if json.loads(payload).get("model") != "gpt-6.1-terra":
                        raise ValueError("Unexpected requested model")
                    inputs.record(packet, idx)
                    req = request.Request(
                        ORIGIN + path.removeprefix("/v1"),
                        data=payload,
                        headers={
                            "Content-Type": "application/json",
                            "Authorization": "Bearer " + self._credential,
                        },
                    )
                    try:
                        resp = request.urlopen(req, timeout=600)
                    except error.HTTPError as exc:
                        resp = exc
                    completed = False
                    usage = None
                    model = None
                    with resp:
                        hdr = {
                            "status": resp.status,
                            "type": resp.headers.get("Content-Type", ""),
                            "request_id": resp.headers.get("x-request-id"),
                        }
                        print(
                            json.dumps(
                                dict(index=idx, event="headers", path=path, **hdr)
                            ),
                            file=audit,
                        )
                        send(hdr)
                        streaming = "text/event-stream" in hdr["type"]
                        compact = bytearray()
                        for data in (
                            iter(resp.readline, b"")
                            if streaming
                            else iter(lambda: resp.read1(65536), b"")
                        ):
                            ev = checked(data) if streaming else None
                            if ev and ev.get("type") == "response.completed":
                                end = ev["response"]
                                completed = True
                                usage = end.get("usage")
                                model = end.get("model")
                            if (
                                not streaming
                                and path.endswith("/compact")
                                and resp.status == 200
                            ):
                                compact.extend(data)
                            send({"chunk": base64.b64encode(data).decode()})
                        if compact:
                            end = json.loads(compact)
                            completed = True
                            usage = end.get("usage")
                            model = end.get("model")
                    result = dict(
                        done=True, completed=completed, usage=usage, model=model
                    )
                    print(
                        json.dumps(dict(index=idx, event="end", path=path, **result)),
                        file=audit,
                    )
                    send(result)
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.provider_error = type(exc).__name__ + ": " + str(exc)
            if self.bridge.poll() is None:
                self.bridge.terminate()
