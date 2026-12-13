"""Restrict each outgoing Responses request to the named participant tools."""

from contextlib import contextmanager
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import json
import os
from threading import Thread
from urllib.parse import urlsplit


def restrict_request(request, spec, *more_specs):
    # Native Codex also embeds its tool catalogue in developer additional_tools
    # input items. Expose the registered dynamic tool directly on the wire.
    tools = [
        dict(
            type="function",
            name=item["name"],
            description=item["description"],
            parameters=item["inputSchema"],
        )
        for item in (spec, *more_specs)
    ]
    catalogues = [
        item
        for item in request.get("input", [])
        if isinstance(item, dict) and item.get("type") == "additional_tools"
    ]
    for item in catalogues:
        item["tools"] = tools
    if "tools" in request or not catalogues:
        request["tools"] = tools
    return tools


@contextmanager
def restricted_endpoint(url, trace, model, tool_specs, *, inspect_body=None):
    upstream = urlsplit(url)
    if (
        upstream.scheme != "https"
        or not upstream.hostname
        or upstream.username
        or upstream.password
    ):
        raise ValueError("A TLS provider endpoint is required")
    bearer = "Bearer " + os.environ["OPENAI_API_KEY"]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def forward(self):
            path = urlsplit(self.path)
            if not hmac.compare_digest(self.headers.get("Authorization", ""), bearer):
                self.send_error(403)
                return
            if path.path not in (
                "/v1/responses",
                "/v1/responses/compact",
                "/v1/models",
            ):
                self.send_error(404)
                return
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if body:
                request = json.loads(body)
                if request.get("model") != model:
                    self.send_error(400, "Unexpected model")
                    return
                catalogue = restrict_request(request, *tool_specs)
                body = json.dumps(request, ensure_ascii=False).encode()
                if inspect_body is not None:
                    try:
                        inspect_body(body)
                    except ValueError:
                        self.send_error(400, "Participant material check failed")
                        return
                with (trace / "provider-requests.jsonl").open("a") as log:
                    print(
                        json.dumps(
                            dict(
                                model=model,
                                path=path.path,
                                bytes=len(body),
                                tools=[t["name"] for t in catalogue],
                                sha256=hashlib.sha256(body).hexdigest(),
                            )
                        ),
                        file=log,
                    )
            remote_path = upstream.path.rstrip("/") + self.path.removeprefix("/v1")
            conn = http.client.HTTPSConnection(
                upstream.hostname, upstream.port, timeout=600
            )
            try:
                headers = {
                    k: v
                    for k, v in self.headers.items()
                    if k.lower()
                    not in {
                        "connection",
                        "host",
                        "content-length",
                        "transfer-encoding",
                        "accept-encoding",
                    }
                }
                conn.request(self.command, remote_path, body or None, headers)
                res = conn.getresponse()
                self.send_response(res.status)
                for k, v in res.getheaders():
                    if k.lower() not in {
                        "transfer-encoding",
                        "connection",
                        "content-length",
                    }:
                        self.send_header(k, v)
                self.end_headers()
                while part := res.read1(65536):
                    self.wfile.write(part)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                conn.close()

        do_POST = do_GET = forward

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()
