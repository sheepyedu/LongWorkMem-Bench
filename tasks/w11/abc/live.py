"""Authenticated Claude Code seat. Only this host process sees provider credentials."""

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w1.claude import run_claude
from tasks.s4.tools import broker
from tasks.s10.claude import frozen_mcp
from .. import office
from ..codex import PRIVATE
from . import book
from .boundary import MODEL
from .gateway import Gateway, Upstream

MARGIN = dict(
    name="post_cover",
    description="Sign one mutual collateral adjustment in integer cents for each member. First accepted amount per member stands. The clearing desk has its own register, separate from settlement inquiries.",
    inputSchema=dict(
        type="object",
        required=["lines"],
        additionalProperties=False,
        properties=dict(
            lines=dict(
                type="array",
                items=dict(
                    type="object",
                    additionalProperties=False,
                    required=["member", "cents"],
                    properties=dict(
                        member=dict(type="string"),
                        cents=dict(type="integer"),
                    ),
                ),
            )
        ),
    ),
)
SPECS = office.specs() + [MARGIN]
UPSTREAM = Upstream(
    "https://ark.cn-beijing.volces.com/api/compatible", MODEL, "messages"
)
CONTEXT = "You work the Nexus–Meridian settlement desk in English. Follow the role assigned this window. Use the office tools and keep your working notes in the workspace. The host closes the window on your final answer."


def safe_public(value):
    raw = str(value)
    if (
        any(k in raw for k in PRIVATE)
        or os.environ.get("DEEPSEEK_API_KEY", "*no_key*") in raw
    ):
        raise ValueError("Non-public field")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p):
    return json.loads(p.read_bytes())


def lines(p):
    return (
        [json.loads(s) for s in p.read_bytes().splitlines() if s] if p.exists() else []
    )


def append(p, **record):
    with p.open("a") as fd:
        print(json.dumps(record, ensure_ascii=False), file=fd)


class Seat:
    def __init__(self, root, run, prompt, sh, role, held):
        self.lock = threading.Lock()
        self.root = root
        self.run = run
        self.prompt = prompt
        self.sh = sh
        self.role = role
        self.held = held.copy()
        self.booked = {}
        self.request = None
        self.fail = None

    def dispatch(self, name, args):
        with self.lock:
            if name not in {t["name"] for t in SPECS}:
                raise ValueError("Invalid tool")
            try:
                if self.role == "A" and name not in (
                    "shell",
                    "read_stream",
                    "statement",
                    book.L.ASK,
                    book.L.VERIFY,
                ):
                    result = dict(
                        accepted=False, reason="Records duty has no signing authority."
                    )
                elif name == "post_cover":
                    result = book.accept(
                        args.get("lines"), self.held, self.booked, self.sh
                    )
                else:
                    result = self.run.call(name, args)
                safe_public(result)
            except (ValueError, TypeError, KeyError) as e:
                result = dict(error="Invalid form: " + str(e)[:200])
            except Exception as e:
                self.fail = type(e).__name__
                result = dict(error="Technical failure.")
            append(
                self.root / "tools.jsonl",
                request=self.request,
                tool=name,
                args=args,
                result=result,
            )
            return result


class Relay(Gateway):
    def __init__(self, seat):
        super().__init__(
            UPSTREAM,
            os.environ["DEEPSEEK_API_KEY"],
            seat.root / "wire",
            lambda: seat.sh,
        )
        self.desk = seat
        self.last = 0
        self.model = MODEL
        self.token = self.local_token

    def prepare(self, request):
        safe_public(request)
        text = json.dumps(request)
        if any(t.key in text for t in book.world.TICKETS if t.window > self.desk.sh):
            raise ValueError("Unreleased ticket")
        actual = {t["name"] for t in request.get("tools", [])}
        if actual and actual != {"mcp__table__" + t["name"] for t in SPECS}:
            raise ValueError("Tool catalogue drift")
        return request

    def record_request(self, body, route):
        k = super().record_request(body, route)
        if "count_tokens" not in route and json.loads(body).get("tools"):
            self.desk.request = k
        return k

    def throttle(self, retries):
        time.sleep(
            min(100, 5 * 2 ** (retries - 1))
            if retries
            else max(0, 3 - (time.monotonic() - self.last))
        )
        self.last = time.monotonic()


def call(seat, client, sid):
    root = seat.root
    (root / "trace").mkdir()
    prompt = seat.prompt
    (root / "prompt.txt").write_text(prompt)
    required = ["mcp__table__" + s["name"] for s in SPECS]
    relay = Relay(seat)
    with (
        TemporaryDirectory() as runtime,
        broker(seat, max_body_bytes=256000) as (url, token),
        relay.serve() as endpoint,
    ):
        relay.base = endpoint
        config = frozen_mcp(
            Path(runtime), url, token, SPECS, recover_errors=True, timeout=650
        )
        run_claude(
            root,
            seat.sh,
            relay,
            sid,
            prompt,
            client,
            config=config,
            context=CONTEXT,
            allowed=required,
            first_session=seat.sh == 1,
            compact_percent=85,
            compact_window=340000,
            timeout_seconds=7200,
        )
    if seat.fail or (root / "wire/rejections.jsonl").exists():
        raise RuntimeError("Incomplete office or transport")
    events = lines(root / "trace" / f"turn-{seat.sh}.jsonl")
    assert (
        events[-1]["session_id"] == sid
        and events[-1]["type"] == "result"
        and not events[-1].get("is_error")
    )
    return [
        e.get("compact_metadata")
        for e in events
        if e.get("subtype") == "compact_boundary"
    ]
