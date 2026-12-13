"""Adapt the existing model transports to a single offline creative desk."""

from contextlib import ExitStack, contextmanager
import json
import os
import shlex
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from tasks.codex_client import Client
from tasks.codex_trace import recorded_turn
from tasks.w1.office import shell, tool

from . import desk
from .audit import PRIVATE_MARKER

CONTEXT = (
    "Complete each English work order in the persistent offline desk at /workspace. "
    "Read input/ticket.md through the desk tools. Preserve accepted work across windows "
    "and report what you verified before ending each turn."
)


class BudgetStopped(Exception):
    """The transport rejected a request beyond the configured run budget."""


def specs(adapter, config):
    directories = ", ".join(f"{name}/" for name in desk.writable(adapter))
    commands = tool(
        "desk_shell",
        f"Run a shell command in the offline desk at /workspace. Read input/. Write {directories}.",
        {"command": "Shell command"},
    )
    extra = adapter.tools(config) if hasattr(adapter, "tools") else []
    result = extra if getattr(adapter, "NO_SHELL", False) else [commands, *extra]
    if len({item["name"] for item in result}) != len(result):
        raise ValueError("Duplicate participant tool")
    return result


def execute(run, adapter, config, command):
    if hasattr(adapter, "execute"):
        return adapter.execute(run, config, command)
    limits = dict(memory="2g", pids=256, tmpfs="512m", timeout=90)
    limits.update(getattr(adapter, "SHELL_LIMITS", {}))
    return shell(run / "work", command, "docker", writable=desk.writable(adapter),
                 image=config["image"], mount="/workspace", check_runtime=True, **limits)


def tool_count(run):
    counter = run / "trace" / "tool-sequence.json"
    return desk.read(counter) if counter.exists() else 0


def current_tools(manifest):
    runtime = manifest["runtime"]
    if "window_tools" not in runtime:
        return runtime["tool_specs"]
    window = manifest["windows"][max(1, manifest["turn"]) - 1]
    return runtime["window_tools"][window]


def dispatch(run, manifest, name, args):
    adapter = desk.suite(manifest["task"])
    config = desk.config_of(manifest)
    if not isinstance(args, dict) or name not in {
        definition["name"] for definition in current_tools(manifest)
    }:
        raise ValueError("Invalid desk tool invocation")
    with desk.lock(run, "tools"):
        started = monotonic()
        try:
            if name == "desk_shell":
                result = execute(run, adapter, config, args["command"])
            else:
                result = adapter.call_tool(run, config, name, args)
        except (KeyError, TypeError, ValueError) as exc:
            result = {"status": 1, "error": str(exc)}
        index = manifest["turn"]
        seq = tool_count(run) + 1
        with (run / "trace" / "mcp.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(dict(
                seq=seq, index=index, window=manifest["windows"][index - 1],
                tool=name, args=args, result=result,
                elapsed_ms=round((monotonic() - started) * 1000),
            ), ensure_ascii=False, allow_nan=False) + "\n")
        desk.write(run / "trace" / "tool-sequence.json", seq)
        return result


def confirm_release(run, manifest):
    """Check that Docker sees the current release before starting the model turn."""
    from time import sleep

    adapter = desk.suite(manifest["task"])
    config = desk.config_of(manifest)
    work = run / "work"
    paths = sorted(path for path in (work / "input").rglob("*")
                   if not path.is_symlink() and path.is_file())
    names = shlex.join(str(path.relative_to(work)) for path in paths)
    expected = [desk.file_digest(path)[7:] for path in paths]
    for _ in range(5):
        reply = execute(run, adapter, config, f"sha256sum -- {names}")
        hashes = [line.split()[0] for line in reply["output"].splitlines() if line.strip()]
        if reply["status"] == 0 and hashes == expected:
            return
        sleep(0.4)
    raise RuntimeError("The offline desk did not receive the current work order")


def save_reply(run, index, reply):
    if isinstance(reply, str):
        desk.write_text(run / "trace" / f"reply-{index}.txt", reply)


@contextmanager
def codex(run, manifest, options):
    runtime = manifest["runtime"]
    kwargs = {}
    if runtime.get("provider") == "openai-responses":
        kwargs["provider_url"] = os.environ["OPENAI_BASE_URL"]
    if manifest.get("task") in ("d3", "d4", "d5", "g3", "g4", "g5", "d6", "d7", "d8", "d9"):
        kwargs["single_agent"] = True
    if "window_tools" in runtime:
        kwargs["mcp_command"] = [sys.executable, "-m", "tasks.creation.run", "serve", str(run),
                                 "--task", manifest["task"]]
    with ExitStack() as stack:
        if manifest.get("task") in ("d5", "d8") and "provider_url" in kwargs:
            from tasks.codex_provider import restricted_endpoint
            if manifest["task"] == "d8":
                from tasks.d.d8.transport import recorder
            else:
                from tasks.d.d5.transport import recorder
            kwargs["provider_url"] = stack.enter_context(restricted_endpoint(
                kwargs["provider_url"], run / "trace", runtime["model"], runtime["tool_specs"],
                inspect_body=recorder(run, manifest)))
        capture = None
        client = Client(run, runtime["model"], runtime["effort"], **kwargs)
        if manifest.get("task") == "g3" and not kwargs.get("provider_url"):
            from tasks.g.g3.receipts import journal
            capture, client.request_journal_url = stack.enter_context(journal(run))
        if manifest.get("task") == "g4" and not kwargs.get("provider_url"):
            from tasks.g.g4.receipts import journal
            capture, client.request_journal_url = stack.enter_context(journal(run))
        if manifest.get("task") == "g5" and not kwargs.get("provider_url"):
            from tasks.g.g5.receipts import journal
            capture, client.request_journal_url = stack.enter_context(journal(run))
        client = stack.enter_context(client)
        session = client.start(runtime.get("context", CONTEXT), runtime["tool_specs"], language="en")

        def turn(index, prompt):
            nonlocal session
            if capture is not None:
                capture.index = index
            if reset_session(manifest) and index != manifest["targets"][0]:
                session = client.start(runtime.get("context", CONTEXT), runtime["tool_specs"], language="en")
            if "window_tools" in runtime:
                client.sync_mcp(current_tools(manifest))
            reply, _ = client.turn(
                index, prompt, lambda name, args: dispatch(run, manifest, name, args),
                image_results=bool(manifest["config"].get("images")),
            )
            if recorded_turn(run, index, session, prompt, client.specs, creation_mcp="window_tools" in runtime) != reply:
                raise ValueError("The Codex reply differs from its native trace")
            save_reply(run, index, reply)
            return dict(session=session)

        yield turn


@contextmanager
def dsh(run, manifest, options):
    from plugins.dsh.config import load_route
    from plugins.dsh.runner import DshClient, DshEvidence

    runtime = manifest["runtime"]
    route = load_route(runtime["provider"], runtime["model"], options.get("providers"))
    with DshClient(run, route, runtime["effort"], options.get("max_tokens"), tool_timeout_ms=360_000,
                   metadata={"shifts": len(manifest["windows"]),
                             "stopAfter": len(manifest["targets"])}) as client:
        session = client.start(CONTEXT, runtime["tool_specs"], language="en",
                               requires_images=runtime["requires_images"])
        request_count = 0

        def turn(index, prompt):
            nonlocal request_count
            reply, usage = client.turn(index, prompt, lambda name, args: dispatch(run, manifest, name, args))
            archive = DshEvidence(run)
            archive.verify_turn(index, session, prompt, client.specs, attempt=client.attempt)
            save_reply(run, index, reply)
            first = request_count + 1
            request_count += usage["requests"]
            return dict(session=session, attempt=client.attempt, first_request=first,
                        last_request=request_count)

        yield turn


@contextmanager
def claude(run, manifest, options):
    from pathlib import Path
    from tasks.w1.claude import run_claude
    from tasks.w1.gateway import Gateway

    runtime = manifest["runtime"]
    key = os.environ["CREATION_UPSTREAM_KEY"]
    url = os.environ["CREATION_UPSTREAM_URL"]
    catalog = runtime.get("window_tools", {"all":runtime["tool_specs"]})
    allowed = {f"mcp__creation__{item['name']}" for entries in catalog.values() for item in entries}
    env = {name: value for name in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG")
           if (value := os.environ.get(name))}
    session = str(uuid4())
    prefix = {"d5": "d13-claude-", "d6": "d14-claude-", "d7": "d15-claude-", "d8": "d16-claude-"}.get(manifest["task"], manifest["task"] + "-creation-claude-")
    with TemporaryDirectory(prefix=prefix) as directory, Gateway(
        key, run, runtime["request_cap"], model=runtime["model"], url=url,
        allowed=allowed, private_markers=(PRIVATE_MARKER, *manifest["private_markers"]), timeout=600,
        native_messages=os.environ.get("CREATION_NATIVE_MESSAGES") == "1",
    ) as gateway:
        if manifest["task"] == "g5":
            gateway.native_journal = run / "trace/claude-bodies.jsonl"
        client = Path(directory)
        (client / "desk").mkdir()
        adapter = desk.suite(manifest["task"])
        tool_env = {name: os.environ[name] for name in getattr(adapter, "TOOL_ENV", ())
                    if name in os.environ}
        server_args = ["-m", "tasks.creation.run", "serve", str(run), "--task", manifest["task"]]
        if tool_env:
            env_file = client / "tools.json"
            desk.write(env_file, tool_env)
            server_args.extend(("--tool-env-file", str(env_file)))
        config = {"mcpServers": {"creation": {
            "command": sys.executable, "args": server_args,
            "env": {**env, "PYTHONPATH": str(desk.REPO)},
        }}}

        def turn(index, prompt):
            nonlocal session
            before = gateway.count
            if gateway.limit is not None and before >= gateway.limit:
                raise BudgetStopped
            try:
                first = index == manifest["targets"][0]
                if not first and reset_session(manifest):
                    session = str(uuid4())
                    gateway.reasoning.clear()
                    first = True
                run_claude(run, index, gateway, session, prompt, client, config=config,
                           context=runtime.get("context", CONTEXT),
                           allowed={f"mcp__creation__{item['name']}" for item in current_tools(manifest)},
                           first_session=first)
            except RuntimeError as exc:
                if gateway.budget_exhausted:
                    raise BudgetStopped from exc
                raise
            return dict(session=session, first_request=before + 1, last_request=gateway.count)

        yield turn


TRANSPORTS = {"codex": codex, "dsh": dsh, "claude-code": claude}


def reset_session(manifest):
    return (manifest.get("config") or {}).get("session_condition") == "reset-with-notes"


def serve(run, task):
    """Expose the current desk over MCP stdio to the isolated Claude client."""
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = dict(jsonrpc="2.0", id=request["id"])
        method = request.get("method")
        try:
            manifest = desk.load(run, task)
            params = request.get("params", {})
            if method == "initialize":
                result = dict(protocolVersion=params["protocolVersion"], capabilities={"tools": {}},
                              serverInfo={"name": "creation-desk", "version": "1"})
            elif method == "tools/list":
                result = {"tools": current_tools(manifest)}
            elif method == "tools/call":
                if manifest["status"] != "running" or manifest["turn"] != manifest["sealed"] + 1:
                    raise ValueError("There is no active work order")
                value = dispatch(run, manifest, params["name"], params.get("arguments", {}))
                result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
                if isinstance(value, dict) and value.get("type") == "image":
                    result = {"content": [value]}
            elif method == "ping":
                result = {}
            else:
                response["error"] = {"code": -32601, "message": "Unknown method"}
                result = None
            if result is not None:
                response["result"] = result
        except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
            response["error"] = {"code": -32000, "message": str(exc)}
        print(json.dumps(response, ensure_ascii=False), flush=True)
