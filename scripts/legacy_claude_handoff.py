"""Protect native turns of sessions which started before gateway admission was installed."""

import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from urllib.parse import urlsplit

from scripts.request_slots import process_identity, request_slot


def main():
    native, directory, *args = sys.argv[1:]
    root = Path(directory)
    parent = os.getppid()
    identity = process_identity(parent)
    legacy = json.loads((root / "legacy.json").read_bytes())
    if not identity or legacy.get(str(parent)) != identity[1] or "--version" in args:
        os.execv(native, [native, *args])
    source = urlsplit(os.environ["ANTHROPIC_BASE_URL"])
    if (
        source.scheme != "http"
        or source.hostname != "127.0.0.1"
        or not source.port
        or source.path not in ("", "/")
    ):
        raise ValueError("Expected the session's local benchmark gateway")
    token = os.environ["ANTHROPIC_API_KEY"]

    class Forward(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            path = urlsplit(self.path).path
            if path not in (
                "/v1/messages",
                "/v1/messages/count_tokens",
            ) or not hmac.compare_digest(self.headers.get("x-api-key", ""), token):
                self.send_error(403)
                return
            body = self.rfile.read(int(self.headers["Content-Length"]))
            headers = {
                k: v
                for k, v in self.headers.items()
                if k.lower() not in ("host", "connection", "transfer-encoding")
            }
            conn = http.client.HTTPConnection("127.0.0.1", source.port, timeout=1200)
            try:
                with request_slot(root if path == "/v1/messages" else None):
                    conn.request("POST", self.path, body, headers)
                    result = conn.getresponse()
                    self.send_response(result.status)
                    for k, v in result.getheaders():
                        if k.lower() in (
                            "content-type",
                            "content-length",
                            "request-id",
                            "retry-after",
                        ):
                            self.send_header(k, v)
                    self.end_headers()
                    while chunk := result.read(65536):
                        self.wfile.write(chunk)
            finally:
                conn.close()

    with ThreadingHTTPServer(("127.0.0.1", 0), Forward) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        # run_claude starts turns sequentially. The preceding direct turn has exited.
        marker = root / f"migrated-{parent}-{identity[1]}"
        try:
            marker.touch(exist_ok=False)
        except FileExistsError:
            pass
        env = {
            **os.environ,
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{server.server_port}",
        }
        return subprocess.call([native, *args], env=env)


if __name__ == "__main__":
    raise SystemExit(main())
