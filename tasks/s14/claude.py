"""One resumed Claude Code season behind a clock-bound MCP and host-only Ark adapter."""

import argparse
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import shutil
import socketserver
import subprocess
import threading
import time
from uuid import uuid4

from tasks.protocol import PUBLIC_SEED, S14_HANDOVER
from tasks.w1.gateway import Gateway, MODEL
from .native import admission, note_time, panel
from .oci import Arena, source_hash, staged_files
from .paddock import BRIEF, TOOLS
from .provider import public_check
from .vault import compact

ALLOWED = {"mcp__table__" + tool["name"] for tool in TOOLS}


@contextmanager
def socket_service(path, handler):
    with socketserver.ThreadingUnixStreamServer(str(path), handler) as server:
        path.chmod(0o666)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()


class ClaudeArena(Arena):
    def prepare(self, executable, package):
        self.cc_root = self.tmp / "cc-root"
        shutil.copytree(
            self.images / "participant",
            self.cc_root,
            symlinks=True,
            ignore=shutil.ignore_patterns("codex"),
        )
        shutil.copy2(executable, self.cc_root / "codex")
        client = self.cc_root / "app"
        client.mkdir()
        for file in ["cli.js", "package.json", *(p.name for p in package.glob("*.wasm"))]:
            shutil.copy2(package / file, client / file)
        dependencies = subprocess.check_output(["ldd", str(executable)], text=True)
        for line in dependencies.splitlines():
            paths = [part for part in line.split() if part.startswith("/")]
            if not paths:
                if "vdso" in line:
                    continue
                raise RuntimeError("Unresolved native client dependency")
            path = Path(paths[0])
            dst = self.cc_root / path.relative_to("/")
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(path, dst)
        (self.cc_root / "lib").symlink_to("usr/lib")
        self.cc_link = self.tmp / "desk-link"
        self.cc_link.mkdir(mode=0o755)
        return staged_files(self.cc_root)

    def configure_client(self, cfg, label):
        if label.startswith("claude-"):
            cfg["root"]["path"] = str(self.cc_root)
            next(m for m in cfg["mounts"] if m["destination"] == "/link")["source"] = str(self.cc_link)
            cfg["process"]["env"].extend(
                [
                    "CLAUDE_CONFIG_DIR=/client/config",
                    "ANTHROPIC_MODEL=" + MODEL,
                    "ANTHROPIC_SMALL_FAST_MODEL=" + MODEL,
                    "ANTHROPIC_API_KEY=local-race-desk",
                    "ANTHROPIC_BASE_URL=http://127.0.0.1:8788",
                    "ENABLE_TOOL_SEARCH=false",
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1",
                    "DISABLE_TELEMETRY=1",
                    "DISABLE_ERROR_REPORTING=1",
                    "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1",
                    "CLAUDE_CODE_ATTRIBUTION_HEADER=0",
                    "NO_PROXY=127.0.0.1,localhost",
                ]
            )

    def archive(self):
        projects = self.client / "config/projects"
        if projects.is_dir():
            shutil.copytree(projects, self.dest / "native-sessions")
        super().archive()


def desk_handler(arena):
    lock = threading.Lock()

    class Desk(socketserver.StreamRequestHandler):
        def handle(self):
            for line in self.rfile:
                req = json.loads(line)
                mid = req.get("id")
                if mid is None:
                    self.wfile.write(b"\n")
                    continue
                method = req.get("method")
                params = req.get("params", {})
                with lock:
                    if method == "tools/call":
                        out = arena.call(
                            params["name"],
                            params.get("arguments", {}),
                            actor="model",
                            expected_clock=arena.window,
                        )
                        result = dict(
                            isError=not out["ok"], content=[dict(type="text", text=compact(out))]
                        )
                    elif method in ("initialize", "tools/list", "ping"):
                        result = arena.rpc(method, params)
                    else:
                        self.wfile.write(
                            (
                                compact(
                                    dict(
                                        jsonrpc="2.0",
                                        id=mid,
                                        error=dict(code=-32601, message="Unknown method."),
                                    )
                                )
                                + "\n"
                            ).encode()
                        )
                        continue
                self.wfile.write((compact(dict(jsonrpc="2.0", id=mid, result=result)) + "\n").encode())

    return Desk


class Fixture:
    """Replace the upstream transport only. The CLI, MCP and both OCI roles are live."""

    def __init__(self):
        self.count = 0

    def open(self, req, timeout):
        self.count += 1
        msg = {"role": "assistant", "content": "Desk connected."}
        if self.count in (1, 2, 4):
            msg.update(
                content=None,
                tool_calls=[
                    dict(
                        id="call_" + str(self.count),
                        type="function",
                        function=dict(
                            name="mcp__table__submit_decision",
                            arguments=compact(
                                dict(
                                    window_type="pre_race" if self.count == 4 else "pre_weekend",
                                    payload=dict(gp=1),
                                )
                            ),
                        ),
                    )
                ],
            )
        reply = dict(
            id="msg-" + str(self.count),
            model=MODEL,
            choices=[dict(message=msg, finish_reason="tool_calls" if msg.get("tool_calls") else "stop")],
            usage=dict(prompt_tokens=100, completion_tokens=25),
        )
        stream = io.BytesIO(compact(reply).encode())
        stream.status = 200
        stream.headers = {}
        return stream


def run(
    runtime, images, vault, dest, executable, package, certificate=None, fixture=False, fixture_cert=None
):
    dest = dest.resolve()
    if not fixture:
        admission(certificate, images, vault)
    start = time.monotonic()
    with ClaudeArena(runtime, images, vault, dest) as arena:
        binaries = arena.prepare(executable, package)
        trace = dest / "trace"
        trace.mkdir()
        session = str(uuid4())
        key = "offline-only-key" if fixture else os.environ["ARK_API_KEY"]
        canary = (arena.private / "referee-canary").read_bytes()

        def inspect(wire):
            public_check(wire, canary)
            request = json.loads(wire)
            roster = {tool["function"]["name"] for tool in request.get("tools", [])}
            if request["model"] != MODEL or roster and roster != ALLOWED:
                raise ValueError("Unexpected model or tool roster.")

        gw = Gateway(
            key,
            dest,
            allowed=ALLOWED,
            private_markers=(key,),
            model=MODEL,
            inspect_body=inspect,
            bypass_proxy=True,
            direct_response=True,
            timeout=240,
        )
        gw.server.server_close()
        gw.token = "local-race-desk"
        if fixture:
            gw.opener = Fixture()
        if not fixture:
            cert = json.loads(fixture_cert.read_text())
            if (cert["source"], cert["client_files"], cert["fixture_pass"]) != (
                source_hash(),
                binaries,
                True,
            ):
                raise ValueError("Claude Code fixture does not attest this release.")
        assert arena.open_seat() == TOOLS
        session_arg = "--session-id"
        m = dict(
            seed=PUBLIC_SEED,
            model=MODEL,
            session=session,
            source=source_hash(),
            handover=S14_HANDOVER,
            started=note_time(),
            client_files=binaries,
            fixture=fixture,
            status="running",
            cli_version=json.loads((package / "package.json").read_text())["version"],
            turns=[],
        )
        manifest = dest / "manifest.json"

        def handover(name, args):
            return arena.call(name, args, actor="handover")

        try:
            with (
                socket_service(arena.cc_link / "board.sock", desk_handler(arena)),
                socket_service(arena.model / "provider.sock", gw.handler()),
            ):
                while True:
                    w = handover("status_board", {"scope": "weekend"})["value"]
                    if w["window"] == "finished":
                        break
                    arena.window = w["closed_windows"]
                    gw.turn = len(m["turns"]) + 1
                    prompt = panel(handover, w)
                    (trace / f"prompt-{gw.turn}.txt").write_text(prompt)
                    config = {"mcpServers": {"table": {"command": "/seat", "args": []}}}
                    args = [
                        "/bridge",
                        "/codex",
                        "/app/cli.js",
                        "-p",
                        "--bare",
                        "--model",
                        MODEL,
                        "--strict-mcp-config",
                        "--mcp-config",
                        compact(config),
                        "--setting-sources",
                        "",
                        "--tools",
                        "",
                        "--permission-mode",
                        "dontAsk",
                        "--allowedTools",
                        ",".join(sorted(ALLOWED)),
                        "--disable-slash-commands",
                        "--system-prompt",
                        BRIEF,
                        "--output-format",
                        "stream-json",
                        "--verbose",
                        session_arg,
                        session,
                    ]
                    before = gw.count
                    proc = arena.launch("participant", args, f"claude-{gw.turn}", native=True)
                    raw, _ = proc.communicate(prompt.encode(), timeout=1200)
                    arena.meters[f"claude-{gw.turn}"].close()
                    (trace / f"turn-{gw.turn}.jsonl").write_bytes(raw)
                    events = [json.loads(line) for line in raw.splitlines()]
                    result = next((e for e in reversed(events) if e["type"] == "result"), {})
                    m["turns"].append(
                        dict(
                            turn=gw.turn,
                            clock=arena.window,
                            first=before + 1,
                            last=gw.count,
                            error=result.get("is_error"),
                            exit=proc.returncode,
                            ended=note_time(),
                        )
                    )
                    manifest.write_text(compact(m))
                    if proc.returncode or result.get("is_error", True) or gw.count == before:
                        raise RuntimeError(f"Native turn {gw.turn} failed. See isolated trace.")
                    session_arg = "--resume"
                    if fixture and gw.turn == 2:
                        log = [
                            json.loads(line)
                            for line in (arena.private / "calls.jsonl").read_text().splitlines()
                        ]
                        scoped = [r for r in log if "expected_clock" in r]
                        if (
                            len(scoped) != 3
                            or scoped[2]["after"] != 2
                            or not scoped[0]["result"]["ok"]
                            or scoped[1]["result"]["ok"]
                            or scoped[1]["after"] != 1
                        ):
                            raise ValueError("Fixture clock seal failed.")
                        m["fixture_pass"] = True
                        break
                    if len(m["turns"]) >= 3 and all(t["clock"] == arena.window for t in m["turns"][-3:]):
                        raise RuntimeError("Three native handovers without a seal.")
            if not fixture:
                m["total"] = arena.grade()["total"]
            m["status"] = "complete"
        finally:
            if m["status"] != "complete":
                m["status"] = "interrupted"
            m.update(seconds=round(time.monotonic() - start, 3), ended=note_time(), requests=gw.count)
            manifest.write_text(compact(m))
    return m


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("runtime", "images", "vault", "dest", "executable", "package"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--certificate", type=Path)
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument("--fixture-cert", type=Path)
    run(**vars(parser.parse_args()))
