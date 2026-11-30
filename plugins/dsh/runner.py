"""Run benchmark turns through the optional DeepSeek Harness SDK."""

from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
from shlex import join
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from .bridge import ToolBridge, append_json
from .config import OFFICIAL


HERE = Path(__file__).resolve().parent
BENCHMARK_PATCH = HERE / "benchmark.patch.yml"
SYSTEM_ENV = (
    "PATH", "LANG", "LC_ALL", "SYSTEMROOT", "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY",
    "NO_PROXY", "https_proxy", "http_proxy", "all_proxy", "no_proxy", "SSL_CERT_FILE",
    "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "DSH_HOME", "DSH_SYSTEM_PROMPT",
)
TOKEN_FIELDS = ("inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens",
                "totalTokens", "reasoningTokens")


def write_json(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def request_summary(path):
    with path.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    usage = [row["usage"] or {} for row in rows]
    return dict(
        responseModels=sorted({row["responseModel"] for row in rows if row["responseModel"]}),
        requests=len(rows),
        compactionRequests=sum(row["purpose"] == "compaction" for row in rows),
        requestsMissingUsage=sum(not item for item in usage),
        usage={field: sum(item[field] for item in usage)
               if usage and all(field in item for item in usage) else None
               for field in TOKEN_FIELDS},
    )


def run(root, play, *, context, specs, dispatch, route, effort, max_tokens, metadata):
    from deepseek_harness import DeepSeekHarness
    from deepseek_harness_runtime import resolve_bundled_launch_args

    evidence = root / "dsh"
    evidence.mkdir()
    session_id = f"bench-{uuid4().hex}"
    bridge = ToolBridge(session_id, specs, dispatch, evidence / "calls.jsonl")
    endpoint = os.environ.get("DEEPSEEK_BASE_URL") if route.provider == OFFICIAL else None
    settings = json.dumps(dict(route=route.patch, endpoint=endpoint, context=context, tools=specs,
                               effort=effort, maxTokens=max_tokens),
                          ensure_ascii=False, sort_keys=True).encode()
    fingerprint = sha256(BENCHMARK_PATCH.read_bytes() + (HERE / "tools.mjs").read_bytes()
                         + settings).hexdigest()
    record = dict(metadata, sessionId=session_id, provider=route.provider, model=route.model,
                  api="deepseek-messages" if route.profile is None else route.profile.get("api"),
                  credentialEnv=route.key_env, effort=effort, maxTokens=max_tokens, contextWindow=None,
                  sdkVersion=version("deepseek-harness-sdk"),
                  runtimeVersion=version("deepseek-harness-runtime-bin"),
                  configSha256=fingerprint, status="running")
    run_file = evidence / "run.json"
    requests = evidence / "requests.jsonl"
    events = evidence / "events.jsonl"
    for file in (requests, events, bridge.journal):
        file.touch()
    write_json(run_file, record)
    started = monotonic()
    try:
        with ExitStack() as stack:
            temp = Path(stack.enter_context(TemporaryDirectory(prefix="lwmdsh-", dir="/tmp")))
            socket_path = temp / "tool.sock"
            launch = temp / "dsh-launch"
            names = [*SYSTEM_ENV, route.key_env]
            if route.provider == OFFICIAL:
                names.append("DEEPSEEK_BASE_URL")
            command = [sys.executable, "-I", str(HERE / "launch.py"), json.dumps(names),
                       json.dumps(resolve_bundled_launch_args(mode="exe"))]
            launch.write_text("#!/bin/sh\nexec " + join(command) + ' "$@"\n', encoding="utf-8")
            launch.chmod(0o700)
            cwd = temp / "client"
            cwd.mkdir()
            shift_file = temp / "shift"
            config = dict(sessionId=session_id, provider=route.provider, model=route.model,
                          specs=specs, socket=str(socket_path), requests=str(requests),
                          shiftFile=str(shift_file))
            patch = temp / "run.patch.json"
            write_json(patch, [*route.patch, {"insert": [{
                "id": "bench-tools", "name": (HERE / "tools.mjs").as_uri(), "config": config,
            }]}])
            stack.enter_context(bridge.serve(socket_path))
            harness = DeepSeekHarness(
                dsh_bin=str(launch), dsh_home=str(temp / "home"), cwd=str(cwd),
                profile="sdk-minimal", patches=(str(BENCHMARK_PATCH), str(patch)),
                provider=route.provider, model=route.model, reasoning_effort=effort,
                max_tokens=max_tokens, env={"DSH_SYSTEM_PROMPT": context},
            )
            stack.callback(harness.close)
            session = harness.start_session(session_id)

            def run_turn(shift, prompt):
                def notify(notification):
                    append_json(events, dict(shift=shift, method=notification.method,
                                             payload=notification.payload))

                with bridge.turn(shift):
                    shift_file.write_text(str(shift), encoding="utf-8")
                    result = session.run(prompt, on_notification=notify)
                    record["lastFinishReason"] = result.finish_reason
                    if result.session_id != session_id or result.finish_reason != "completed":
                        raise RuntimeError(f"DSH shift {shift} ended with {result.finish_reason}")
                    bridge.verify(result.events)
                for event in result.events:
                    if event["type"] == "request/context":
                        record["contextWindow"] = event["data"].get("contextWindow")

            play(run_turn)
        record["status"] = "complete" if metadata["stopAfter"] == metadata["shifts"] else "short"
    except BaseException as exc:
        record.update(status="incomplete", errorType=type(exc).__name__)
        raise
    finally:
        record["elapsedSeconds"] = round(monotonic() - started, 3)
        record.update(request_summary(requests))
        write_json(run_file, record)
