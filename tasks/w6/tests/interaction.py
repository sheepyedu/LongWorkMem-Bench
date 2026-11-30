"""Two actual CLI turns using a scripted loopback peer; no model inference or model grade."""

import argparse
import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

from tasks.w1.claude import run_claude
from tasks.w1.gateway import OFFICE_TOOLS, Gateway
from tasks.w1.office import IMAGE
from tasks.w1.review import verify_office
from tasks.w6.desk import prompt
from tasks.w6.run import advance, config, save, seal, start


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        last = request["messages"][-1]
        ident = uuid4().hex
        if last["role"] == "tool":
            assert json.loads(last["content"])["status"] == 0
            message = {
                "role": "assistant",
                "content": "Office interaction fixture complete.",
            }
            finish = "stop"
        else:
            day = 1 if "Window 1." in last["content"] else 2
            command = (
                f"test -r inbox/{day:02}/Work-order.txt && test ! -r ../manifest.json && test ! -e ../grade.json && test ! -e /office/grade.json && "
                f'test ! -e inbox/{day + 1:02} && test -z "$ARK_API_KEY" && '
                + (
                    "echo initial > notes/continuity"
                    if day == 1
                    else 'test "$(cat notes/continuity)" = initial && echo resumed > out/fixture.txt'
                )
            )
            message = {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": ident,
                        "type": "function",
                        "function": {
                            "name": "mcp__office__shell",
                            "arguments": json.dumps({"command": command}),
                        },
                    }
                ],
            }
            finish = "tool_calls"
        body = json.dumps(
            {
                "model": "w6-loopback-fixture",
                "id": ident,
                "choices": [{"message": message, "finish_reason": finish}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def smoke(run):
    meta = start(run, "scripted CLI integration")
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Peer) as peer,
        TemporaryDirectory() as temp,
    ):
        thread = Thread(target=peer.serve_forever, daemon=True)
        thread.start()
        try:
            client = Path(temp)
            (client / "desk").mkdir()
            with Gateway(
                "fixture",
                run,
                url=f"http://127.0.0.1:{peer.server_port}",
                model="w6-loopback-fixture",
            ) as gw:
                for day in (1, 2):
                    advance(run, day)
                    calls = run_claude(
                        run,
                        day,
                        gw,
                        meta["session"],
                        prompt(day),
                        client,
                        config=config(run, day, image),
                        context="Operate the industrial controller desk.",
                        allowed=OFFICE_TOOLS,
                        first_session=day == 1,
                    )
                    verify_office(run / "trace" / f"turn-{day}.jsonl")
                    seal(run, meta, day, calls)
            assert (run / "snapshots/2/fixture.txt").read_text().strip() == "resumed"
            meta["status"] = "interaction verified"
            save(run / "manifest.json", meta)
        finally:
            peer.shutdown()
            thread.join()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    smoke(p.parse_args().run.resolve())
