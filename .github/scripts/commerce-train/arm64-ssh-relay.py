"""Forward authenticated native ARM jobs to one local benchmark HTTP service."""
import argparse
import asyncio
from base64 import b64decode, b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

TUNNEL_HOST = r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:trycloudflare\.com|lhr\.life)"


async def finish_bridge(ws, receive, send, close):
    async def upload():
        while data := await receive():
            await ws.send(data)

    async def download():
        async for data in ws:
            if not isinstance(data, bytes):
                raise ValueError("expected binary WebSocket frames")
            await send(data)

    tasks = [asyncio.create_task(upload()), asyncio.create_task(download())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await close()


async def proxy_command(host):
    if not re.fullmatch(TUNNEL_HOST, host):
        raise ValueError("expected a scoped tunnel hostname")
    async def receive():
        return await asyncio.to_thread(sys.stdin.buffer.read1, 65536)

    async def send(data):
        await asyncio.to_thread(sys.stdout.buffer.write, data)
        await asyncio.to_thread(sys.stdout.buffer.flush)

    async def close():
        pass

    async with connect(f"wss://{host}/benchmark-ssh", proxy=None, compression=None, open_timeout=16) as ws:
        await finish_bridge(ws, receive, send, close)


def valid_result(body, trial, task):
    stage = body.get("stage_code")
    if (body.get("trial") != trial or body.get("status") not in {"complete", "failed"}
            or not isinstance(stage, str) or not re.fullmatch(r"[a-z0-9_]{1,40}", stage)):
        return False
    if body["status"] == "failed":
        return set(body) <= {"trial", "status", "stage_code"}
    context = body.get("context_assertion")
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


def model_service(root, base_port, trial, listen_port=0, task="C7"):
    upstream = f"http://127.0.0.1:{base_port}"

    class Service(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/probe":
                self.respond(200, b'{"ready":true}')
            else:
                self.send_error(404)

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                limit = 8192 if self.path == "/result" else 8 << 20
                if not 0 < length <= limit:
                    return self.send_error(413)
                raw = self.rfile.read(length)
                request = json.loads(raw)
                if not isinstance(request, dict):
                    return self.send_error(400)
                if self.path == "/result" and valid_result(request, trial, task):
                    try:
                        with (root / "result.json").open("xb") as output:
                            output.write(raw)
                    except FileExistsError:
                        return self.send_error(409)
                    return self.respond(201, b'{"archived":true}')
                if (self.path != "/v1/chat/completions"
                        or request.get("model") != "qwen3.8-flash-next" or request.get("stream")):
                    return self.send_error(400)
                outbound = Request(upstream + self.path, raw,
                                   headers={"Content-Type": "application/json"})
                try:
                    with build_opener(ProxyHandler({})).open(outbound, timeout=580) as response:
                        self.respond(response.status, response.read(8 << 20))
                except HTTPError as error:
                    self.respond(error.code, error.read(8192))
            except (OSError, ValueError, TypeError, KeyError):
                self.send_error(400)

        def respond(self, status, content):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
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


async def relay(args):
    import asyncssh
    root = args.root
    host_key = asyncssh.generate_private_key("ssh-ed25519")
    http = model_service(root, args.model_port, args.trial, task=args.task)
    http_port = http.server_address[1]
    ssh = await start_ssh(root, http_port, host_key)

    async def incoming(ws):
        if ws.request.path != "/benchmark-ssh":
            return await ws.close(1008)
        reader, writer = await asyncio.open_connection("127.0.0.1", ssh.get_port())

        async def close():
            writer.close()
            await writer.wait_closed()

        async def send(data):
            writer.write(data)
            await writer.drain()

        await finish_bridge(ws, lambda: reader.read(65536), send, close)

    try:
        async with serve(incoming, "127.0.0.1", 0, compression=None, max_size=2**20) as server:
            port = server.sockets[0].getsockname()[1]
            env = {k: v for k, v in os.environ.items() if k.lower() not in {"http_proxy", "https_proxy", "all_proxy"}}
            if args.lhr:
                command = [
                    "ssh", "-F", "/dev/null", "-i", str(root / "provider.key"),
                    "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
                    "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={root / 'known-hosts'}",
                    "-o", "GlobalKnownHostsFile=/dev/null", "-o", "BatchMode=yes",
                    "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=12",
                    "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4",
                    "-R", f"80:127.0.0.1:{port}", "localhost.run",
                ]
            else:
                command = [args.cloudflared, "tunnel", "--no-autoupdate", "--protocol", "http2",
                           "--url", f"http://127.0.0.1:{port}"]
            with (root / "tunnel.log").open("xb") as log:
                cloud = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                         stdout=log, stderr=subprocess.STDOUT)
            try:
                async with asyncio.timeout(60):
                    while cloud.poll() is None:
                        content = (root / "tunnel.log").read_text(errors="replace")
                        pattern = (r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)*\.lhr\.life)\b" if args.lhr
                                   else r"https://([a-z0-9-]+\.trycloudflare\.com)")
                        match = re.search(pattern, content)
                        if match and (args.lhr or "Registered tunnel connection" in content):
                            address = {"hostname": match.group(1), "port": http_port,
                                       "host_key": host_key.export_public_key().decode().strip(),
                                       "trial": args.trial}
                            (root / "address.json").write_text(json.dumps(address) + "\n")
                            break
                        await asyncio.sleep(1)
                    else:
                        raise RuntimeError("the transport exited before registration")
                while cloud.poll() is None and not (root / "stop").exists():
                    await asyncio.sleep(2)
            finally:
                if cloud.poll() is None:
                    cloud.terminate()
                    cloud.wait(timeout=10)
    finally:
        ssh.close()
        await ssh.wait_closed()
        http.shutdown()
        http.server_close()


async def reverse_relay(args):
    import asyncssh
    from cryptography.hazmat.primitives.serialization import load_ssh_private_key

    if not re.fullmatch(r"[a-z0-9-]+\.trycloudflare\.com", args.hostname):
        raise ValueError("expected a scoped tunnel hostname")
    root = args.root
    controller = load_ssh_private_key((root / "controller.key").read_bytes(), password=None)
    host = asyncssh.read_private_key(root / "host.key")
    http = model_service(root, args.model_port, args.trial, args.listen_port)
    ssh = await start_ssh(root, args.listen_port, host)
    try:
        uri = f"wss://{args.hostname}/benchmark-ssh"
        while not (root / "result.json").exists() and not (root / "stop").exists():
            async with connect(uri, proxy=None, compression=None, open_timeout=20) as ws:
                challenge = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                nonce = b64decode(challenge["nonce"], validate=True)
                if challenge.get("version") != 1 or challenge.get("session") != args.session or len(nonce) != 32:
                    raise ValueError("invalid controller challenge")
                data = b"cpu-dev-arm-rendezvous-v1\0" + args.session.encode() + b"\0" + nonce
                await ws.send(json.dumps({"signature": b64encode(controller.sign(data)).decode()}))
                if json.loads(await asyncio.wait_for(ws.recv(), timeout=10)) != {"ok": True}:
                    raise ValueError("the runner rejected the controller")
                reader, writer = await asyncio.open_connection("127.0.0.1", ssh.get_port())

                async def send(data):
                    writer.write(data)
                    await writer.drain()

                async def close():
                    writer.close()
                    await writer.wait_closed()

                print("Authenticated ARM runner control channel", flush=True)
                await finish_bridge(ws, lambda: reader.read(65536), send, close)
            if not (root / "result.json").exists():
                await asyncio.sleep(3)
    finally:
        ssh.close()
        await ssh.wait_closed()
        http.shutdown()
        http.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    server = commands.add_parser("server")
    server.add_argument("root", type=Path)
    server.add_argument("cloudflared")
    server.add_argument("model_port", type=int, choices=(18700, 18701))
    server.add_argument("trial")
    server.add_argument("--lhr", action="store_true")
    server.add_argument("--task", choices=("C7", "C10"), default="C7")
    client = commands.add_parser("client")
    client.add_argument("hostname")
    reverse = commands.add_parser("reverse")
    reverse.add_argument("root", type=Path)
    reverse.add_argument("model_port", type=int, choices=(18700, 18701))
    reverse.add_argument("listen_port", type=int)
    reverse.add_argument("trial")
    reverse.add_argument("hostname")
    reverse.add_argument("session")
    args = parser.parse_args()
    if args.action == "server":
        asyncio.run(relay(args))
    elif args.action == "reverse":
        asyncio.run(reverse_relay(args))
    else:
        asyncio.run(proxy_command(args.hostname))
