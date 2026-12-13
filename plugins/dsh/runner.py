"""Run benchmark turns through the optional DeepSeek Harness SDK."""

from collections import defaultdict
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

from .bridge import ToolBridge, append_json, verify_receipts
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


def request_summary(path, offset=0):
    with path.open("rb") as stream:
        stream.seek(offset)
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


class DshClient:
    """Own a native DSH session, its allowed tools, and the run evidence."""

    def __init__(self, root, route, effort=None, max_tokens=None, *, evidence=None, metadata=None,
                 tool_timeout_ms=None):
        self.root = Path(root).resolve()
        self.evidence = Path(evidence).resolve() if evidence is not None else self.root / "dsh"
        self.route, self.effort, self.max_tokens = route, effort, max_tokens
        self.tool_timeout_ms = tool_timeout_ms
        self.record = dict(metadata or {})
        self.runtime = ExitStack()
        self.session = None
        self.attempt = 0

    def __enter__(self):
        self.evidence.mkdir(parents=True)
        self.requests = self.evidence / "requests.jsonl"
        self.events = self.evidence / "events.jsonl"
        self.calls = self.evidence / "calls.jsonl"
        for path in (self.requests, self.events, self.calls):
            path.touch(exist_ok=False)
        self.record.update(
            provider=self.route.provider, model=self.route.model, credentialEnv=self.route.key_env,
            api="deepseek-messages" if self.route.profile is None else self.route.profile.get("api"),
            effort=self.effort, maxTokens=self.max_tokens, contextWindow=None, sessions=[],
            sdkVersion=version("deepseek-harness-sdk"),
            runtimeVersion=version("deepseek-harness-runtime-bin"), status="running",
        )
        self.started = monotonic()
        self.save()
        return self

    def save(self):
        write_json(self.evidence / "run.json", self.record)

    def __exit__(self, exc_type, _exc, _tb):
        try:
            self.runtime.close()
        finally:
            if exc_type:
                self.record.update(status="incomplete", errorType=exc_type.__name__)
            elif self.record["status"] == "running":
                short = self.record.get("stopAfter") != self.record.get("shifts")
                self.record["status"] = "short" if short else "complete"
            self.record.update(elapsedSeconds=round(monotonic() - self.started, 3))
            self.record.update(request_summary(self.requests))
            self.save()

    def start(self, context, specs, *, language="en", seat_instructions=None, requires_images=False):
        from deepseek_harness import DeepSeekHarness
        from deepseek_harness_runtime import resolve_bundled_launch_args

        self.runtime.close()
        self.session = None
        if seat_instructions:
            context = f"{context}\n\n{seat_instructions}"
        session_id = f"bench-{uuid4().hex}"
        self.specs = {spec["name"]: spec for spec in specs}
        if len(self.specs) != len(specs):
            raise ValueError("DSH expects unique task tool names")
        route = self.route
        endpoint = os.environ.get("DEEPSEEK_BASE_URL") if route.provider == OFFICIAL else None
        settings = json.dumps(dict(route=route.patch, endpoint=endpoint, context=context, tools=specs,
                                   effort=self.effort, maxTokens=self.max_tokens, language=language,
                                   requiresImages=requires_images,
                                   **({"toolTimeoutMs": self.tool_timeout_ms} if self.tool_timeout_ms is not None else {})),
                              ensure_ascii=False, sort_keys=True).encode()
        fingerprint = sha256(BENCHMARK_PATCH.read_bytes() + (HERE / "tools.mjs").read_bytes()
                             + settings).hexdigest()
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
            self.shift_file = temp / "shift"
            config = dict(sessionId=session_id, provider=route.provider, model=route.model,
                          specs=specs, socket=str(socket_path), requests=str(self.requests),
                          shiftFile=str(self.shift_file), requiresImages=requires_images)
            if self.tool_timeout_ms is not None:
                config["toolTimeoutMs"] = self.tool_timeout_ms
            patch = temp / "run.patch.json"
            write_json(patch, [*route.patch, {"insert": [{
                "id": "bench-tools", "name": (HERE / "tools.mjs").as_uri(), "config": config,
            }]}])
            self.bridge = ToolBridge(session_id, specs, None, self.calls)
            stack.enter_context(self.bridge.serve(socket_path))
            harness = DeepSeekHarness(
                dsh_bin=str(launch), dsh_home=str(temp / "home"), cwd=str(cwd),
                profile="sdk-minimal", patches=(str(BENCHMARK_PATCH), str(patch)),
                provider=route.provider, model=route.model, reasoning_effort=self.effort,
                max_tokens=self.max_tokens, env={"DSH_SYSTEM_PROMPT": context},
            )
            stack.callback(harness.close)
            self.session = harness.start_session(session_id)
            self.runtime = stack.pop_all()
        self.record.setdefault("configSha256", fingerprint)
        self.record.setdefault("sessionId", session_id)
        self.record["sessions"].append(dict(sessionId=session_id, configSha256=fingerprint))
        self.save()
        return session_id

    def turn(self, index, prompt, dispatch=None):
        if self.session is None or (self.specs and dispatch is None):
            raise ValueError("DSH turn requires a started session and its tool dispatcher")
        self.attempt += 1
        offset = self.requests.stat().st_size

        def notify(notification):
            append_json(self.events, dict(shift=index, attempt=self.attempt, method=notification.method,
                                          payload=notification.payload))

        with self.bridge.turn(index, attempt=self.attempt, dispatch=dispatch):
            self.shift_file.write_text(str(index), encoding="utf-8")
            result = self.session.run(prompt, on_notification=notify)
            self.record["lastFinishReason"] = result.finish_reason
            if result.session_id != self.bridge.session_id or result.finish_reason != "completed":
                raise RuntimeError(f"DSH shift {index} ended with {result.finish_reason}")
            self.bridge.verify(result.events)
        for event in result.events:
            if event["type"] == "request/context":
                self.record["contextWindow"] = event["data"].get("contextWindow")
        return result.final_response, request_summary(self.requests, offset)


def index_rows(path, session):
    positions = defaultdict(list)
    with path.open("rb") as stream:
        while line := stream.readline():
            row = json.loads(line)
            session_id = session(row)
            if session_id is not None:
                key = (session_id, row["shift"], row.get("attempt"))
                positions[key].append(stream.tell() - len(line))
    return positions


def read_rows(path, positions):
    with path.open("rb") as stream:
        for offset in positions:
            stream.seek(offset)
            yield json.loads(stream.readline())


class DshEvidence:
    """Index a completed archive once, including repeated turns and fresh seats."""

    def __init__(self, root, *, evidence=None):
        directory = Path(evidence) if evidence is not None else Path(root) / "dsh"
        self.events = directory / "events.jsonl"
        self.calls = directory / "calls.jsonl"
        self.event_index = index_rows(self.events, lambda row: row["payload"]["sessionId"]
                                      if row["method"] == "session.event" else None)
        self.call_index = index_rows(self.calls, lambda row: row.get("sessionId"))
        self.latest = {(session, shift): attempt for session, shift, attempt in self.event_index}

    def verify_turn(self, index, session_id, prompt, specs, *, attempt=None):
        if attempt is None:
            attempt = self.latest.get((session_id, index))
        key = (session_id, index, attempt)
        events = [row["payload"]["event"] for row in read_rows(self.events, self.event_index.get(key, ()))]
        calls = read_rows(self.calls, self.call_index.get(key, ()))
        return verify_archive(index, prompt, specs, events, calls)


def verify_turn(root, index, session_id, prompt, specs, *, attempt=None, evidence=None):
    archive = DshEvidence(root, evidence=evidence)
    return archive.verify_turn(index, session_id, prompt, specs, attempt=attempt)


def verify_archive(index, prompt, specs, events, calls):
    if not events:
        raise ValueError(f"Missing DSH evidence for shift {index}")
    prompts = [event["data"]["content"] for event in events if event["type"] == "user/message"
               and event["data"]["source"]["kind"] == "user"]
    expected = [{"type": "text", "text": prompt}] if isinstance(prompt, str) else prompt
    ends = [event["data"]["reason"]["kind"] for event in events if event["type"] == "turn/end"]
    if prompts != [expected] or ends != ["completed"]:
        raise ValueError(f"DSH shift {index} has a different prompt or terminal result")

    names = set(specs) if isinstance(specs, dict) else {spec["name"] for spec in specs}
    receipts = {}
    pending = {}
    for row in calls:
        call_id = row.get("callId")
        pair = (row.get("name"), row.get("args"))
        if row["phase"] == "started" and call_id not in pending and call_id not in receipts:
            pending[call_id] = pair
        elif row["phase"] == "completed" and pending.pop(call_id, None) == pair and pair[0] in names:
            receipts[call_id] = (*pair, row["result"])
        else:
            raise ValueError(f"Invalid DSH host receipt for shift {index}")
    if pending:
        raise ValueError(f"Unfinished DSH host receipt for shift {index}")
    verify_receipts(events, receipts)

    for event in reversed(events):
        if event["type"] == "assistant/message":
            return "".join(block["text"] for block in event["data"]["message"]["content"]
                           if block["type"] == "text")
    return ""


def run(root, play, *, context, specs, dispatch, route, effort, max_tokens, metadata):
    with DshClient(root, route, effort, max_tokens, metadata=metadata) as client:
        client.start(context, specs)
        play(lambda shift, prompt: client.turn(shift, prompt, dispatch))
