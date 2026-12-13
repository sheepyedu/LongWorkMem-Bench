"""JSON service transport. Transactions complete before a success response is written."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
import logging
import os
import sqlite3
import sys
from pathlib import Path
from . import ownership_trace
from .store import Store
from .contracts import Registry


class Conflict(Exception):
    pass


def run(routes, schema):
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--state", required=True, type=Path)
    options = parser.parse_args()
    options.state.parent.mkdir(parents=True, exist_ok=True)
    store = Store(options.state, schema)
    registry = Registry(Path(schema).parent.parent / "schemas")
    owner = os.environ.get("SERVICE_NAME","")

    class Handler(BaseHTTPRequestHandler):
        disable_nagle_algorithm = True
        protocol_version = "HTTP/1.1"
        def send_json(self, status, result):
            body = json.dumps(result, separators=(",", ":"), allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self.send_json(200, {"service": os.environ.get("SERVICE_NAME"), "ready": True})
            else:
                self.send_json(404, {"error": "operation unavailable"})

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 <= size <= 8 * 1024 * 1024:
                    self.close_connection = True
                    self.send_json(413, {"error": "invalid request size"})
                    return
                request = json.loads(self.rfile.read(size))
                route = routes.get(self.path)
                if route is None:
                    self.send_json(404, {"error": "operation unavailable"})
                    return
                registry.validate_request(owner, self.path, request)
                ownership_trace.enter(self.headers.get("X-Clearing-Span"),self.path)
                result = route(store, request)
            except Conflict as exc:
                self.send_json(409, {"error": str(exc)})
                return
            except (KeyError, TypeError, ValueError) as exc:
                self.send_json(422, {"error": str(exc)})
                return
            except (OSError, sqlite3.OperationalError) as exc:
                self.send_json(503, {"error": str(exc)})
                return
            self.send_json(200, result)

        def log_message(self, format, *args):
            if os.environ.get("ACCESS_LOG"):
                super().log_message(format, *args)

    class Server(ThreadingHTTPServer):
        request_queue_size=256

    Server(("0.0.0.0", options.port), Handler).serve_forever()
