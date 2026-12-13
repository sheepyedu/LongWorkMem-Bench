"""Optional loopback request-body journal for the native Codex Responses client.

Fixed destination, no redirects, no header logging, no client credentials stored.
Supports Responses over HTTP and WebSocket. Never run in the offline desk.
"""

import asyncio
import json
import os
import queue
import secrets
import threading
import time
from contextlib import contextmanager

import aiohttp
import zstandard
from aiohttp import WSMsgType, web

ORIGIN = "https://chatgpt.com/backend-api/codex"
HOP = {
    "connection",
    "upgrade",
    "proxy-connection",
    "keep-alive",
    "transfer-encoding",
    "te",
    "trailer",
    "host",
    "proxy-authorization",
    "proxy-authenticate",
    "content-length",
}


def forward(headers):
    return {
        k: v
        for k, v in headers.items()
        if k.lower() not in HOP and not k.lower().startswith("sec-websocket-")
    }


class Recorder:
    def __init__(self, run):
        self.trace = run / "trace"
        self.route = "/" + secrets.token_hex(20) + "/backend-api/codex"
        self.index = 0
        self.seq = 0

    def record(self, body, path, protocol, encoding=""):
        if encoding == "zstd":
            with zstandard.ZstdDecompressor().stream_reader(body) as stream:
                body = stream.read(128 * 1024 * 1024)
        if encoding == "gzip":
            import gzip

            body = gzip.decompress(body)
        request = json.loads(body)
        if not isinstance(request, dict):
            raise ValueError("Expected request object")
        self.seq += 1
        record = dict(
            seq=self.seq,
            window=self.index,
            protocol=protocol,
            path=path,
            at=time.time(),
            request=request,
        )
        with (self.trace / "codex-bodies.jsonl").open("a") as f:
            f.write(
                json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            )

    async def handle(self, req):
        path = req.path[len(self.route) :]
        if path not in (
            "/responses",
            "/responses/compact",
            "/compact",
            "/models",
            "/responses/input_tokens",
            "/responses/compact/v2",
        ):
            return web.Response(status=404)
        if req.method not in ("GET", "POST"):
            return web.Response(status=405)
        headers = forward(req.headers)
        url = ORIGIN + path
        params = req.query
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
        try:
            if req.headers.get("Upgrade", "").lower() == "websocket":
                async with self.session.ws_connect(
                    url.replace("https://", "wss://"),
                    params=params,
                    headers=headers,
                    proxy=proxy,
                    max_msg_size=128 * 1024 * 1024,
                    autoping=True,
                ) as upstream:
                    ws = web.WebSocketResponse(
                        max_msg_size=128 * 1024 * 1024, autoping=True
                    )
                    for k, v in forward(upstream._response.headers).items():
                        if k.lower().startswith(("x-", "openai-", "codex-")):
                            ws.headers[k] = v
                    await ws.prepare(req)

                    async def pump(src, dst, record):
                        async for message in src:
                            if message.type not in (WSMsgType.TEXT, WSMsgType.BINARY):
                                break
                            if record:
                                self.record(message.data, path, "ws")
                            if message.type == WSMsgType.TEXT:
                                await dst.send_str(message.data)
                            else:
                                await dst.send_bytes(message.data)

                    pipes = [
                        asyncio.create_task(pump(ws, upstream, True)),
                        asyncio.create_task(pump(upstream, ws, False)),
                    ]
                    await asyncio.wait(pipes, return_when=asyncio.FIRST_COMPLETED)
                    for task in pipes:
                        task.cancel()
                    await asyncio.gather(*pipes, return_exceptions=True)
                    await ws.close()
                    return ws
            body = await req.read()
            if body:
                self.record(body, path, "http", req.headers.get("Content-Encoding", ""))
            async with self.session.request(
                req.method,
                url,
                params=params,
                data=body or None,
                headers=headers,
                proxy=proxy,
                allow_redirects=False,
            ) as resp:
                result = web.StreamResponse(
                    status=resp.status, headers=forward(resp.headers)
                )
                await result.prepare(req)
                async for chunk in resp.content.iter_any():
                    await result.write(chunk)
                return result
        except Exception as exc:
            with (self.trace / "journal-errors.txt").open("a") as f:
                f.write(type(exc).__name__ + "\n")
            return web.Response(status=502)

    async def run(self, ready):
        app = web.Application(
            client_max_size=128 * 1024 * 1024, handler_args={"auto_decompress": False}
        )
        app.router.add_route("*", self.route + "/{tail:.*}", self.handle)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=4)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        async with aiohttp.ClientSession(
            auto_decompress=False,
            cookie_jar=aiohttp.DummyCookieJar(),
            timeout=aiohttp.ClientTimeout(total=None, sock_connect=45, sock_read=900),
        ) as self.session:
            await site.start()
            stop = asyncio.Event()
            ready.put(
                (
                    asyncio.get_running_loop(),
                    stop,
                    f"http://127.0.0.1:{runner.addresses[0][1]}" + self.route,
                )
            )
            await stop.wait()
            await runner.cleanup()


@contextmanager
def journal(run):
    recorder = Recorder(run)
    ready = queue.Queue()
    thread = threading.Thread(
        target=lambda: asyncio.run(recorder.run(ready)), daemon=True
    )
    thread.start()
    loop, stop, url = ready.get(timeout=10)
    try:
        yield recorder, url
    finally:
        loop.call_soon_threadsafe(stop.set)
        thread.join(timeout=10)
