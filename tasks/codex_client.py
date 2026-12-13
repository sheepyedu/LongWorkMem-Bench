"""Native Codex app-server transport with an isolated client home and task-only tools."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from threading import Lock, Timer


from .codex_trace import empty_resource_listing

MODEL = "gpt-6.1-sol"


class Client:
    def __init__(self, run, model=MODEL, effort="low", *, provider_url=None, single_agent=False, compact_at=None, allow_empty_resource_listing=False, mcp_command=None,
                 extra_disabled_features=(), strict_direct_tools=False):
        self.mcp_command = mcp_command
        self.run = run
        self.model = model
        self.effort = effort
        self.allow_empty_resource_listing = allow_empty_resource_listing
        self.single_agent = single_agent
        self.extra_disabled_features = tuple(extra_disabled_features)
        self.strict_direct_tools = strict_direct_tools
        self.provider_url = provider_url
        self.request_journal_url = None
        if compact_at is not None and (type(compact_at) is not int or compact_at <= 0):
            raise ValueError("Expected a positive native compaction threshold")
        self.compact_at = compact_at
        self.sequence = 0
        self.thread = None

    def __enter__(self):
        self.stack = ExitStack()
        try:
            root = Path(
                self.stack.enter_context(tempfile.TemporaryDirectory())
            ).resolve()
            home = root / "client"
            home.mkdir()
            desk = root / "desk"
            desk.mkdir()
            self.desk = str(desk)
            source = Path(os.getenv("CODEX_HOME", Path.home() / ".codex"))
            # Only the CLI's login is shared. Never load the operator's hooks,
            # projects, instructions, plugins, or previously recorded conversations.
            if not self.provider_url and (source / "auth.json").is_file():
                (home / "auth.json").symlink_to(source / "auth.json")
            env = {
                k: v
                for k, v in os.environ.items()
                if k
                in (
                    "PATH",
                    "LANG",
                    "TMPDIR",
                    "HTTPS_PROXY",
                    "HTTP_PROXY",
                    "ALL_PROXY",
                    "NO_PROXY",
                    "https_proxy",
                    "http_proxy",
                    "all_proxy",
                    "no_proxy",
                    "SSL_CERT_FILE",
                )
            }
            env.update(CODEX_HOME=str(home), HOME=str(root))
            argv = [shutil.which("codex") or "codex", "app-server", "--stdio"]
            if self.request_journal_url is not None:
                if not self.request_journal_url.startswith("http://127.0.0.1:") or self.provider_url:
                    raise ValueError("Expected a local native request journal")
                env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
                argv.extend(["-c", "openai_base_url=" + json.dumps(self.request_journal_url)])
            if self.mcp_command:
                repo = str(Path(__file__).resolve().parent.parent)
                # Only the isolated client reads this local configuration.
                (home/"config.toml").write_text(
                    "[mcp_servers.creation]\ncommand = "+json.dumps(self.mcp_command[0])+
                    "\nargs = "+json.dumps(self.mcp_command[1:])+
                    "\ntool_timeout_sec = 240\ndefault_tools_approval_mode = \"approve\"\nrequired = true\n[mcp_servers.creation.env]\n"+
                    "PYTHONPATH = "+json.dumps(repo)+"\nPATH = "+json.dumps(env["PATH"])+
                    "\nTMPDIR = "+json.dumps(str(root))+"\n")

            if self.strict_direct_tools:
                cache_path = source / "models_cache.json"
                cards = json.loads(cache_path.read_text()).get("models", []) if cache_path.is_file() else []
                card = next((c for c in cards if c.get("slug") == self.model), None)
                if card is None:
                    # Standalone fallback: no other task's instructions or catalog.
                    card = dict(slug=self.model, display_name=self.model, description="",
                        default_reasoning_level="medium", supported_reasoning_levels=[],
                        shell_type="shell_command", visibility="list", supported_in_api=True,
                        priority=0, base_instructions=None,
                        model_messages=dict(instructions_template=""),
                        support_verbosity=False, truncation_policy=dict(mode="tokens", limit=10000),
                        input_modalities=["text"])
                # Model capabilities can override disabled CLI features. Keep
                # native helpers out and expose tools in standard Responses JSON.
                card = {**card, "tool_mode": "direct", "node_repl_disabled": True,
                        "supports_search_tool": False, "use_responses_lite": False,
                        "apply_patch_tool_type": None, "experimental_supported_tools": [],
                        "multi_agent_version": None}
                catalog_path = home / "direct_model_catalog.json"
                catalog_path.write_text(json.dumps({"models": [card]}))
                argv.extend(["-c", f"model_catalog_json={json.dumps(str(catalog_path))}"])
                argv.extend(["-c", "tools.experimental_request_user_input.enabled=false"])
            if self.extra_disabled_features:
                listing = subprocess.check_output([argv[0], "features", "list"], env=env, text=True)
                known = {line.split()[0] for line in listing.splitlines()
                         if len(line.split()) >= 3 and line.split()[1] != "removed"}
                for feature in self.extra_disabled_features:
                    if feature in known:
                        argv.extend(["--disable", feature])
            if self.compact_at is not None:
                argv.extend(["-c", f"model_auto_compact_token_limit={self.compact_at}"])
            if self.single_agent:
                argv.extend(["--disable", "multi_agent_v2", "-c", "agents.max_threads=1",
                             "-c", "agents.max_depth=0"])
            if self.provider_url:
                env["OPENAI_API_KEY"] = os.environ["OPENAI_API_KEY"]
                argv.extend(
                    [
                        "-c",
                        'model_provider="experiment"',
                        "-c",
                        'model_providers.experiment.name="Experiment endpoint"',
                        "-c",
                        "model_providers.experiment.base_url="
                        + json.dumps(self.provider_url),
                        "-c",
                        'model_providers.experiment.env_key="OPENAI_API_KEY"',
                        "-c",
                        'model_providers.experiment.wire_api="responses"',
                    ]
                )
            for feature in (
                "apps",
                "plugins",
                "hooks",
                "shell_tool",
                "multi_agent",
                "memories",
                "computer_use",
                "browser_use",
                "in_app_browser",
                "image_generation",
                "skill_search",
                "sleep_tool",
                "tool_suggest",
            ):
                argv.extend(["--disable", feature])
            argv.extend(
                [
                    "--enable",
                    "skip_host_skill_discovery",
                    "-c",
                    'web_search="disabled"',
                    "-c",
                    "project_doc_max_bytes=0",
                ]
            )
            err = self.stack.enter_context(
                (self.run / "trace" / "codex.stderr").open("x")
            )
            self.launch = argv, err, env
            self.stack.callback(self.stop)
            self._start_server()
            return self
        except BaseException:
            self.stack.close()
            raise

    def _start_server(self):
        argv, err, env = self.launch
        self.p = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err,
            text=True,
            encoding="utf8",
            cwd=self.desk,
            env=env,
        )
        self.rpc(
            "initialize",
            {
                "clientInfo": {"name": "longworkmem", "version": "1"},
                "capabilities": {"experimentalApi": True},
            },
        )
        self.send({"method": "initialized"})

    def stop(self):
        if getattr(self, "p", None) is None or self.p.stdout.closed:
            return
        self.p.stdin.close()
        try:
            self.p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.p.terminate()
            try:
                self.p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        self.p.stdout.close()

    def __exit__(self, *exc):
        self.stack.close()

    def send(self, value):
        self.p.stdin.write(json.dumps(value, ensure_ascii=False) + "\n")
        self.p.stdin.flush()

    def read(self):
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("Codex app-server closed its event stream")
        return json.loads(line)

    def rpc(self, method, params):
        self.sequence += 1
        self.send(dict(id=self.sequence, method=method, params=params))
        while True:
            msg = self.read()
            if msg.get("id") == self.sequence and "method" not in msg:
                if "error" in msg:
                    raise RuntimeError(str(msg["error"]))
                return msg["result"]
            if "id" in msg:
                raise RuntimeError(
                    f"Unexpected server request during {method}: {msg.get('method')}"
                )

    def start(self, context, specs, *, language="zh", seat_instructions=None):
        self.specs = {s["name"]: s for s in specs}
        sandbox = "workspace-write" if specs else "read-only"
        config = dict(
            model=self.model,
            allowProviderModelFallback=False,
            cwd=self.desk,
            environments=[],
            runtimeWorkspaceRoots=[],
            selectedCapabilityRoots=[],
            approvalPolicy="never",
            sandbox=sandbox,
            ephemeral=not self.mcp_command,
            baseInstructions=context,
            config={"model_reasoning_effort": self.effort} if self.effort is not None else {},
            dynamicTools=[
                {"type": "function", **s, "deferLoading": False} for s in specs if not self.mcp_command
            ],
        )
        if specs:
            instructions = (
                "The task tools connect to a separate Docker workspace. Their documented permissions apply throughout the shift and after handover. "
                "Read and write through those tools. The Codex client directory is separate from the business workspace."
                if language == "en"
                else "业务工位由题目工具连接至独立 Docker。工具描述中的目录权限在本轮和换班后均有效；"
                "请通过该工具读取和写入工位。Codex 本地客户端目录与业务工位分别管理。"
            )
            config["developerInstructions"] = seat_instructions or instructions
        result = self.rpc("thread/start", config)
        if result["model"] != self.model or result["instructionSources"]:
            raise RuntimeError("Unexpected model or inherited project instructions")
        self.thread = result["thread"]["id"]
        with (self.run / "trace" / "threads.jsonl").open("a") as f:
            print(
                json.dumps(
                    dict(
                        thread=self.thread,
                        model=result["model"],
                        effort=result["reasoningEffort"],
                        tools=list(self.specs),
                        context=context,
                        sandbox=sandbox,
                        developer_instructions=config.get("developerInstructions"),
                        environments=config["environments"],
                    ),
                    ensure_ascii=False,
                ),
                file=f,
            )
        return self.thread

    def sync_mcp(self, specs):
        required = {s["name"]: s for s in specs}
        if required != self.specs:
            # Code Mode caches the MCP inventory per process. Resume the exact same
            # native thread in its isolated home to refresh it at a tool handoff.
            self.stop()
            self._start_server()
            result = self.rpc("thread/resume", {"threadId": self.thread,
                "cwd": self.desk, "approvalPolicy": "never", "sandbox": "workspace-write"})
            if result["thread"]["id"]!=self.thread or result["model"]!=self.model:
                raise RuntimeError("Native thread changed at MCP handoff")
            with (self.run/"trace"/"resumes.jsonl").open("a") as f:
                print(json.dumps(dict(thread=self.thread, turns=[t["id"] for t in result["thread"]["turns"]],
                                      tools=list(required))),file=f)
        for _ in range(30):
            servers = self.rpc("mcpServerStatus/list", {"threadId": self.thread})["data"]
            if len(servers)==1 and servers[0]["name"]=="creation" and set(servers[0]["tools"])==set(required):
                self.specs = required
                return
            time.sleep(.2)
        raise RuntimeError("Native MCP tool inventory differs from the current order")

    def turn(self, idx, prompt, tool=None, *, image_results=False, deadline=None):
        trace = self.run / "trace" / f"turn-{idx}.jsonl"
        params = dict(
            threadId=self.thread,
            input=[dict(type="text", text=prompt)],
            effort=self.effort,
            environments=[],
        )
        answer = None
        usage = None
        with trace.open("x", buffering=1) as log, ExitStack() as cleanup:
            lock = Lock()
            interrupted_id = None
            timer = None
            interrupt_ack = False

            def record(direction, value):
                with lock:
                    row = {"direction": direction, "message": value}
                    log.write(json.dumps(row, ensure_ascii=False) + "\n")
                    if direction == "send":
                        self.send(value)

            def interrupt(turn_id):
                nonlocal interrupted_id
                interrupted_id = turn_id
                record("send", dict(
                    id=interrupt_rpc, method="turn/interrupt",
                    params=dict(threadId=self.thread, turnId=turn_id),
                ))

            self.sequence += 1
            request = dict(id=self.sequence, method="turn/start", params=params)
            interrupt_rpc = f"deadline-{self.sequence}"
            record("send", request)
            while True:
                msg = self.read()
                record("recv", msg)
                if msg.get("id") == interrupt_rpc and "method" not in msg:
                    interrupt_ack = True
                    continue
                if deadline is not None and msg.get("id") == request["id"] and "result" in msg:
                    turn_id = msg["result"]["turn"]["id"]
                    timer = Timer(max(0, deadline - time.monotonic()), interrupt, args=(turn_id,))
                    timer.start()
                    cleanup.callback(timer.join)
                    cleanup.callback(timer.cancel)
                method = msg.get("method")
                p = msg.get("params", {})
                if "error" in msg and not method:
                    raise RuntimeError(str(msg["error"]))
                if p.get("threadId", self.thread) != self.thread:
                    continue
                if method == "item/tool/call":
                    name = p["tool"]
                    if self.strict_direct_tools and (str(p.get("callId", "")).startswith("exec-") or name not in self.specs):
                        record("send", dict(id=msg["id"], result=dict(success=False,
                            contentItems=[dict(type="inputText", text="Direct tool calls only")])))
                        continue
                    if tool is None or name not in self.specs:
                        raise RuntimeError("Unexpected tool " + name)
                    try:
                        value = tool(name, p["arguments"])
                        output, success = json.dumps(value, ensure_ascii=False), True
                    except (ValueError, KeyError, TypeError, OSError) as exc:
                        output, success = str(exc), False
                    content = [{"type": "inputText", "text": output}]
                    if success and image_results and isinstance(value, dict) and value.get("type") == "image":
                        content = [{"type": "inputImage", "imageUrl": "data:" + value["mimeType"] + ";base64," + value["data"]}]
                    result = dict(
                        id=msg["id"],
                        result=dict(
                            success=success,
                            contentItems=content,
                        ),
                    )
                    record("send", result)
                elif "id" in msg and method:
                    raise RuntimeError(f"Unexpected Codex server request: {method}")
                elif method == "item/completed":
                    item = p["item"]
                    if item["type"] == "agentMessage":
                        answer = item["text"]
                    elif self.mcp_command and item["type"] == "mcpToolCall":
                        if item["server"]!="creation" or item["tool"] not in self.specs:
                            raise RuntimeError("Unexpected MCP action")
                    elif self.allow_empty_resource_listing and empty_resource_listing(item):
                        pass
                    elif item["type"] not in (
                        "userMessage",
                        "reasoning",
                        "dynamicToolCall",
                        "contextCompaction",
                        "plan",
                        "modelReroute",
                    ):
                        raise RuntimeError("Unexpected Codex item " + item["type"])
                    if item["type"] == "modelReroute":
                        raise RuntimeError("Model rerouted")
                elif method == "thread/tokenUsage/updated":
                    usage = p["tokenUsage"]["total"]
                elif method == "turn/completed":
                    turn = p["turn"]
                    if timer is not None:
                        timer.cancel()
                        timer.join()
                    # A natural completion can cross an interrupt in flight. Consume
                    # the matching RPC response before reusing this thread.
                    if interrupted_id is not None and not interrupt_ack:
                        while True:
                            pending = self.read()
                            record("recv", pending)
                            if pending.get("id") == interrupt_rpc and "method" not in pending:
                                break
                    if turn["status"] == "interrupted" and interrupted_id == turn["id"]:
                        return None, usage
                    if turn["status"] != "completed" or answer is None:
                        raise RuntimeError(f"Codex turn failed: {turn.get('error')}")
                    return answer, usage
