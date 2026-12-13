"""Expose only the authenticated trial model and receipt paths."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
import re
from tempfile import NamedTemporaryFile
import time
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


def valid_result(body, trial, task):
    stage = body.get("stage_code")
    if (body.get("trial") != trial or body.get("status") not in {"complete", "failed"}
            or not isinstance(stage, str) or not re.fullmatch(r"[a-z0-9_]{1,40}", stage)):
        return False
    if body["status"] == "failed":
        return set(body) <= {"trial", "status", "stage_code"}
    context = body.get("context_assertion")
    if task in {"C9", "C11"}:
        expected_context = {"window": 272000, "percent": 90, "verified_invocations": 5}
        if task == "C11":
            expected_context["output"] = 8192
        digest_keys = ("certificate_sha256", "score_sha256")
        required = {"trial", "status", "stage_code", "total", "sealed_stages",
                    "certificate_sha256", "score_sha256", "context_assertion"}
        return (set(body) == required and stage == "complete"
                and type(body["total"]) in {int, float} and math.isfinite(body["total"])
                and 0 <= body["total"] <= (100.00000001 if task == "C9" else 100)
                and type(body["sealed_stages"]) is int and 0 <= body["sealed_stages"] <= 5
                and (task == "C9" or body["sealed_stages"] == 5)
                and context == expected_context
                and all(isinstance(body[key], str) and re.fullmatch(r"[0-9a-f]{64}", body[key])
                        for key in digest_keys))
    if task == "C10":
        digest = body.get("score_sha256")
        return (isinstance(context, dict)
                and set(body) <= {"trial", "status", "stage_code", "total",
                                  "score_sha256", "stages", "context_assertion"}
                and type(body.get("total")) in {int, float} and math.isfinite(body["total"])
                and 0 <= body["total"] <= 100 + 1e-8
                and context == {"window": 272000, "percent": 90, "output": 16384, "verified_invocations": 5}
                and body.get("stages") == 5
                and isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) is not None)
    return (isinstance(context, dict)
            and set(body) <= {"trial", "status", "stage_code", "total", "seal_sha256",
                         "score_row_sha256", "context_assertion"}
            and type(body.get("total")) in {int, float} and math.isfinite(body["total"])
            and 0 <= body["total"] <= 100 + 1e-8
            and context.get("window") == 272000
            and context.get("percent") == 90
            and context.get("verified_invocations") == 5
            and all(len(body.get(key, [])) == count
                    and all(re.fullmatch(r"[0-9a-f]{64}", item) for item in body[key])
                    for key, count in (("seal_sha256", 5), ("score_row_sha256", 35))))



RANKLAB_PHASES = {
    "preflight", "build_runtime", "build_participant", "trial", "rebuild",
    "calibration", "grade", "scores", "recompute", "collect", "complete",
}
RANKLAB_COUNTERS = {
    "sealed_stages": 5,
    "graded_units": 35,
    "api_requests": 1_000_000,
    "tool_receipts": 1_000_000,
}

C10_PHASES = {"preflight", "overlay_preflight", "trial", "grade", "post_verify", "collect", "complete"}
C10_COUNTERS = {"frozen_stages": 5, "built_stages": 5, "api_requests": 1_000_000, "tool_receipts": 1_000_000}


def valid_progress(body, trial, task):
    if task == "C9":
        from c9_progress import valid_progress as valid_c9_progress
        return valid_c9_progress(body, trial)
    if task == "C7":
        legacy={"trial", "phase", *RANKLAB_COUNTERS}
        fields=set(body)
        extra=fields-legacy
        tool_ok=(not extra or (extra=={"tool_active","tool_seconds"}
                 and type(body["tool_active"]) is bool and type(body["tool_seconds"]) is int
                 and 0<=body["tool_seconds"]<=86400
                 and (not body["tool_active"] or body.get("phase")=="trial")
                 and (body["tool_active"] or body["tool_seconds"]==0)))
        return (fields>=legacy and tool_ok
                and body["trial"] == trial and isinstance(body["phase"], str)
                and body["phase"] in RANKLAB_PHASES
                and all(type(body[name]) is int and 0 <= body[name] <= limit
                        for name, limit in RANKLAB_COUNTERS.items()))
    if task == "C10":
        return (set(body) == {"trial", "phase", *C10_COUNTERS}
                and body["trial"] == trial and isinstance(body["phase"], str)
                and body["phase"] in C10_PHASES
                and all(type(body[name]) is int and 0 <= body[name] <= limit
                        for name, limit in C10_COUNTERS.items())
                and body["built_stages"] <= body["frozen_stages"])
    return False


def save_progress(root, body):
    observation = {**body, "received_at_epoch": int(time.time())}
    with NamedTemporaryFile(dir=root, mode="w", delete=False) as stream:
        json.dump(observation, stream)
        stream.write("\n")
    os.replace(stream.name, root / "progress.json")


def model_service(root, base_port, trial, listen_port=0, task="C7", probe=None, observe=None,
                  transactional=False, reservation=None):
    upstream = f"http://127.0.0.1:{base_port}"
    if transactional:
        from ledger import Ledger
        ledger = Ledger()

    def ready():
        return reservation is None or reservation.is_file()

    class Service(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/relay/epoch" and transactional:
                self.respond(200, json.dumps({'epoch':ledger.epoch}).encode())
            elif self.path == "/probe":
                body = {"ready": ready()}
                if probe is not None:
                    body.update(probe())
                self.respond(200, json.dumps(body).encode())
            else:
                self.send_error(404)

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                limit = 8192 if self.path in {"/result", "/progress"} else 8 << 20
                if not 0 < length <= limit:
                    return self.send_error(413)
                raw = self.rfile.read(length)
                if len(raw) != length:
                    # EOF before dispatch. The transactional client can retry the
                    # same request ID. Never persist a prefix as a valid receipt.
                    self.close_connection = True
                    retryable = transactional and self.path == "/v1/chat/completions"
                    return self.respond(503 if retryable else 400, b'{"error":"incomplete body"}')
                request = json.loads(raw)
                if not isinstance(request, dict):
                    return self.send_error(400)
                if self.path == "/progress" and valid_progress(request, trial, task):
                    save_progress(root, request)
                    return self.respond(200, b'{"recorded":true}')
                if self.path == "/result" and valid_result(request, trial, task):
                    try:
                        with (root / "result.json").open("xb") as output:
                            output.write(raw)
                    except FileExistsError:
                        return self.send_error(409)
                    return self.respond(201, b'{"archived":true}')
                if (self.path != "/v1/chat/completions"
                        or request.get("model") != "qwen4-35b-a3b" or request.get("stream")):
                    return self.send_error(400)
                if not ready():
                    return self.respond(503, b'{"error":"trial awaiting capacity"}')

                def produce(payload):
                    outbound = Request(upstream + self.path, payload, headers={"Content-Type": "application/json"})
                    try:
                        with build_opener(ProxyHandler({})).open(outbound, timeout=580) as response:
                            status,answer=response.status,response.read((8 << 20)+int(transactional))
                    except HTTPError as error:
                        status,answer=error.code,error.read(8192)
                    if observe is not None:observe(status, length, len(answer))
                    return status,answer
                if transactional:
                    status,answer,outcome=ledger.execute(self.headers.get('X-Relay-Epoch'),self.headers.get('X-Relay-Request-Id'),raw,produce)
                    self.respond(status,answer,{'X-Relay-Outcome':outcome,'X-Relay-Epoch':ledger.epoch})
                else:
                    status,answer=produce(raw);self.respond(status,answer)
            except (BrokenPipeError, ConnectionResetError):
                return
            except (OSError, ValueError, TypeError, KeyError):
                self.send_error(400)

        def respond(self, status, content, extra_headers=None):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            for key,value in (extra_headers or {}).items():self.send_header(key,value)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    server = ThreadingHTTPServer(("127.0.0.1", listen_port), Service)
    Thread(target=server.serve_forever, daemon=True).start()
    return server


async def start_ssh(root, http_port, host_key):
    import asyncssh

    class ForwardOnly(asyncssh.SSHServer):
        def begin_auth(self, username):
            return True

        def public_key_auth_supported(self):
            return True

        def validate_public_key(self, username, key):
            try:
                allowed = asyncssh.read_public_key(root / "runner.pub")
            except (OSError, ValueError, asyncssh.KeyImportError):
                return False
            return username == "benchmark" and key == allowed

        def connection_requested(self, host, port, origin_host, origin_port):
            return host == "127.0.0.1" and port == http_port

    return await asyncssh.create_server(ForwardOnly, "127.0.0.1", 0, server_host_keys=[host_key])
