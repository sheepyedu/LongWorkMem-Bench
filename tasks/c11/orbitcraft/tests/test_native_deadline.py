"""Exercise the native interrupt handshake twice against an offline HTTP fixture."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tasks.c11.orbitcraft.run import BRIEF, FlightClient, MODEL, TOOL
from tasks.codex_trace import read_messages, recorded_turn


@unittest.skipUnless(shutil.which("codex"), "Codex executable unavailable")
class NativeDeadline(unittest.TestCase):
    def test_two_expired_attendances_keep_one_thread(self):
        tool_calls = []

        def finish_after_deadline(name, args):
            tool_calls.append((name, args))
            time.sleep(3)
            return {"exit_code": 124, "output": ""}

        release = threading.Event()
        requests = []

        class WaitingProvider(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                requests.append(self.path)
                if len(requests) != 1:
                    release.wait(20)
                    return
                call = dict(
                    type="function_call",
                    id="fc_deadline",
                    call_id="call_deadline",
                    namespace="functions",
                    name="orbit_shell",
                    arguments='{"command":"sleep 5"}',
                    status="completed",
                )
                response = dict(
                    id="resp_deadline",
                    object="response",
                    status="completed",
                    model=MODEL,
                    output=[call],
                    usage=dict(input_tokens=10, output_tokens=3, total_tokens=13),
                )
                events = [
                    (
                        "response.created",
                        {
                            "response": {
                                **response,
                                "status": "in_progress",
                                "output": [],
                            }
                        },
                    ),
                    ("response.output_item.added", {"output_index": 0, "item": call}),
                    ("response.output_item.done", {"output_index": 0, "item": call}),
                    ("response.completed", {"response": response}),
                ]
                body = "".join(
                    "event: "
                    + kind
                    + "\ndata: "
                    + json.dumps(dict(type=kind, sequence_number=i, **fields))
                    + "\n\n"
                    for i, (kind, fields) in enumerate(events)
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        with ThreadingHTTPServer(("127.0.0.1", 0), WaitingProvider) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(release.set)
            try:
                with (
                    tempfile.TemporaryDirectory() as tmp,
                    patch.dict(
                        os.environ,
                        {
                            "OPENAI_API_KEY": "offline-fixture",
                            "NO_PROXY": "127.0.0.1",
                            "no_proxy": "127.0.0.1",
                        },
                    ),
                ):
                    root = Path(tmp)
                    (root / "trace").mkdir()
                    endpoint = f"http://127.0.0.1:{server.server_port}/v1"
                    with FlightClient(
                        root, MODEL, "medium", provider_url=endpoint, single_agent=True
                    ) as client:
                        thread = client.start(BRIEF, [TOOL], language="en")
                        for n in (1, 2):
                            prompt = f"Local transport check {n}"
                            answer, _ = client.turn(
                                n,
                                prompt,
                                finish_after_deadline,
                                deadline=time.monotonic() + 2,
                            )
                            self.assertIsNone(answer)
                            self.assertEqual(client.thread, thread)
                            self.assertIsNone(
                                recorded_turn(
                                    root,
                                    n,
                                    thread,
                                    prompt,
                                    {TOOL["name"]},
                                    interrupted=True,
                                )
                            )
                            messages = [
                                v["message"]
                                for v in read_messages(
                                    root / "trace" / f"turn-{n}.jsonl"
                                )
                            ]
                            (request,) = [
                                m["params"]
                                for m in messages
                                if m.get("method") == "turn/interrupt"
                            ]
                            (end,) = [
                                m["params"]["turn"]
                                for m in messages
                                if m.get("method") == "turn/completed"
                            ]
                            self.assertEqual(
                                (request["threadId"], request["turnId"], end["status"]),
                                (thread, end["id"], "interrupted"),
                            )
                    self.assertEqual(
                        tool_calls, [("orbit_shell", {"command": "sleep 5"})]
                    )
                    self.assertGreaterEqual(requests.count("/v1/responses"), 2)
            finally:
                release.set()
                server.shutdown()
