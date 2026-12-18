"""A fixed-model host gateway. Only the model API is reachable via a per-turn socket."""

from pathlib import Path
from http.server import BaseHTTPRequestHandler
import gzip
import json
import os
import shutil
import socketserver
import subprocess
import threading
import time
import urllib.error
from ..common import digest, encode, utc, write_atomic
from .tree import require
from .desk import fork

DEFAULT_MODEL = "deepseek-v4-1-flash-1214-261214"
MODEL = os.environ.get("MEDTRACE_MODEL", DEFAULT_MODEL)
require(MODEL in {DEFAULT_MODEL, "deepseek-v4-1-flash-261017"}, "unapproved deployment")
IMAGE = os.getenv("MEDTRACE_CC_IMAGE", "longworkmem-claude:qwen4-20261211t020150")
ENV = dict(
    ANTHROPIC_BASE_URL="http://127.0.0.1:7878",
    ANTHROPIC_AUTH_TOKEN="local",
    ANTHROPIC_MODEL=MODEL,
    ANTHROPIC_DEFAULT_HAIKU_MODEL=MODEL,
    ANTHROPIC_DEFAULT_SONNET_MODEL=MODEL,
    ANTHROPIC_DEFAULT_OPUS_MODEL=MODEL,
    CLAUDE_CODE_AUTO_COMPACT_WINDOW="340000",
    CLAUDE_AUTOCOMPACT_PCT_OVERRIDE="85",
    CLAUDE_CODE_MAX_OUTPUT_TOKENS="32000",
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
    DISABLE_AUTOUPDATER="1",
    API_TIMEOUT_MS="1800000",
    ENABLE_TOOL_SEARCH="false",
    HOME="/home/node",
)


def sandbox(home, desk):
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--user",
        "1000:1000",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,exec,size=1g",
        "-i",
        "-w",
        "/home/node",
        "-v",
        f"{home.resolve()}:/home/node:rw",
        "-v",
        f"{desk.resolve()}:/desk:ro",
    ]
    for k, v in ENV.items():
        cmd.extend(["-e", k + "=" + v])
    return cmd


def upstream(payload):
    """Host process receives only the selected service configuration."""
    import urllib.request

    require(payload["model"] == MODEL, "model drift")
    url = "https://ark.cn-beijing.volces.com/api/compatible/v1/messages"
    key = os.environ["DEEPSEEK_API_KEY"]
    req = urllib.request.Request(
        url,
        data=encode(payload),
        headers={
            "x-api-key": key,
            "Authorization": "Bearer " + key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
    )
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPRedirectHandler()
    ).open(req, timeout=1500)


def events(body):
    for line in body.splitlines():
        if line.startswith(b"data:") and line[5:].strip() != b"[DONE]":
            yield json.loads(line[5:])


def turn(
    home,
    desk,
    out,
    prompt,
    resume=False,
    snapshot=False,
    replay=None,
    transport=upstream,
    exact_replay=False,
    scratch=None,
    no_tools=False,
):
    out.mkdir(parents=True)
    gate = out / "socket"
    gate.mkdir()
    gate.chmod(0o755)
    endpoint = gate / "cc.sock"
    audit = []
    failures = []
    prefix = None
    offset = None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            nonlocal prefix, offset
            try:
                payload = json.loads(
                    self.rfile.read(int(self.headers["Content-Length"]))
                )
                require(
                    payload["model"] == MODEL and payload["stream"],
                    "unexpected model or protocol",
                )
                if no_tools:
                    require(not payload.get("tools"), "unexpected tool schema")
                if replay:
                    if scratch is not None:
                        # Retain hashes and counts only, never local credentials.
                        with (out / "client.jsonl").open("ab") as log:
                            log.write(
                                encode(
                                    dict(
                                        id=len(audit),
                                        messages=len(payload["messages"]),
                                        sha256=digest(encode(payload["messages"])),
                                        summary="This session is being continued"
                                        in str(payload["messages"]),
                                    )
                                )
                            )
                    if prefix is None:
                        prefix = json.loads(encode(replay))
                        if not exact_replay:
                            prefix["messages"].append(
                                {"role": "user", "content": prompt}
                            )
                        offset = len(payload["messages"])
                    payload = {
                        **prefix,
                        "messages": prefix["messages"] + payload["messages"][offset:],
                    }
                seq = len(audit)
                name = f"{seq:04}"
                if snapshot:
                    tmp = out / "pending"
                    if tmp.exists():
                        shutil.rmtree(tmp)
                    fork(home, tmp)
                raw = encode(payload)
                (out / (name + ".json.gz")).write_bytes(gzip.compress(raw, 1))
                started = utc()
                stream = bytearray()
                for attempt in range(60):
                    try:
                        response = transport(payload)
                        break
                    except urllib.error.HTTPError as exc:
                        if exc.code not in (429, 500, 502, 503, 504) or attempt == 59:
                            raise
                        with (out / "retries.log").open("a") as f:
                            print(utc(), name, exc.code, file=f)
                        exc.close()
                        time.sleep(min(45, 5 * (attempt + 1)))
                with response:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    for line in response:
                        self.wfile.write(line)
                        stream.extend(line)
                parts = list(events(stream))
                message = next(
                    x["message"] for x in parts if x["type"] == "message_start"
                )
                require(
                    message["model"] == MODEL
                    and any(x["type"] == "message_stop" for x in parts),
                    "invalid upstream response",
                )
                meta = dict(
                    id=name,
                    started=started,
                    sha256=digest(raw),
                    model=message["model"],
                    usage={
                        **message["usage"],
                        **{
                            k: v
                            for event in parts
                            if event["type"] == "message_delta"
                            for k, v in event.get("usage", {}).items()
                            if k == "output_tokens"
                        },
                    },
                    response_id=message["id"],
                    tools=[
                        x["content_block"]["name"]
                        for x in parts
                        if x["type"] == "content_block_start"
                        and x["content_block"]["type"] == "tool_use"
                    ],
                )
                (out / (name + ".sse.gz")).write_bytes(gzip.compress(stream, 1))
                audit.append(meta)
                write_atomic(out / "audit.json", encode(audit))
            except Exception as e:
                # Do not retry a forbidden request. Preserve the rejection and
                # require a subsequent successful receipt and a completed turn.
                if isinstance(e, urllib.error.HTTPError) and e.code == 403:
                    with (out / "retries.log").open("a") as f:
                        print(utc(), name, e.code, file=f)
                    e.close()
                    self.send_error(400)
                    return
                failures.append(type(e).__name__ + str(getattr(e, "code", "")))
                if hasattr(e, "read"):
                    try:
                        body = e.read()
                        err = json.loads(body).get("error", {})
                        failures.append(str(err.get("type", "")))
                    except Exception:
                        pass
                self.send_error(400)

    cmd = sandbox(home, desk)
    if scratch is not None:
        # Per-branch, private and disposable. Snapshot it with HOME at each decision.
        pos = cmd.index("--tmpfs")
        cmd[pos : pos + 2] = ["-v", f"{scratch.resolve()}:/tmp:rw"]
    cmd += [
        "-v",
        f"{gate.resolve()}:/gate:ro",
        "-v",
        f"{Path(__file__).with_name('relay.py').resolve()}:/relay.py:ro",
        "--entrypoint",
        "python3",
        IMAGE,
        "/relay.py",
    ]
    if no_tools:
        cmd += ["--tools", "", "--disable-slash-commands"]
    if resume:
        cmd += ["--continue"]
    (out / "prompt.txt").write_text(prompt)
    with socketserver.UnixStreamServer(str(endpoint), Handler) as server:
        endpoint.chmod(0o666)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with (
                (out / "trace").open("wb") as trace,
                (out / "stderr").open("wb") as log,
            ):
                run = subprocess.run(
                    cmd, input=prompt.encode(), stdout=trace, stderr=log
                )
        finally:
            server.shutdown()
            endpoint.unlink()
    gate.rmdir()
    require(
        not failures and not run.returncode and audit, (out, failures, run.returncode)
    )
    trace = [json.loads(s) for s in (out / "trace").read_text().splitlines()]
    last = trace[-1]
    require(
        last["type"] == "result" and not last["is_error"] and last.get("result"),
        "CLI did not finish",
    )
    compact = [
        x["compact_metadata"] for x in trace if x.get("subtype") == "compact_boundary"
    ]
    write_atomic(out / "compact.json", encode(compact))
    return last["result"], audit, compact
