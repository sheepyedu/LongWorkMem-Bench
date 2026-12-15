"""Inside an offline, non-root CLI container. No real API credentials."""

import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import socket
import threading
import subprocess
import sys


class Unix(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect("/gate/cc.sock")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path.split("?")[0] != "/v1/messages":
            self.send_error(404)
            return
        c = Unix("localhost", timeout=1800)
        c.request(
            "POST", "/", body=self.rfile.read(int(self.headers["Content-Length"]))
        )
        r = c.getresponse()
        self.send_response(r.status)
        self.send_header("Content-Type", r.getheader("Content-Type"))
        self.end_headers()
        while chunk := r.read1(65536):
            self.wfile.write(chunk)
        c.close()


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 7878), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sys.exit(
        subprocess.call(
            [
                "claude",
                "-p",
                "--verbose",
                "--output-format",
                "stream-json",
                "--dangerously-skip-permissions",
                *sys.argv[1:],
            ]
        )
    )
