"""Native Claude Code plus the fixed Ark DeepSeek Flash endpoint. All grading stays on the host."""

import json, os, shutil, subprocess, uuid
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from tasks.s4.tools import broker
from tasks.s10.claude import CommandTransport, frozen_mcp
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL, URL
from .office import save, init, seal, release, dispatch, TOOLS
from .runtime import image_id, deck_hash, now, fingerprint
from .validation import PRIVATE_MARKERS, safe_public, mount, digest_file
from .edition import INTERFACE, MATERIAL, SCORING, CONTEXT
from .grade import score
from .release_pack import identity
from .checks import replay

ALLOWED = frozenset("mcp__table__" + t["name"] for t in TOOLS)


def wire_check(body, specs=TOOLS):
    safe_public(body)
    q = json.loads(body)
    sent = q.get("tools", [])
    if not sent:
        return
    observed = {
        x["function"]["name"]: (
            x["function"]["description"],
            x["function"]["parameters"],
        )
        for x in sent
    }
    expected = {
        "mcp__table__" + x["name"]: (x["description"], x["inputSchema"]) for x in specs
    }
    if observed != expected or len(sent) != len(expected):
        raise ValueError(
            "Provider tool catalogue differs from the frozen business forms"
        )


class Desk:
    def __init__(self, run, deck, image, journal, dispatcher=dispatch):
        self.dispatcher = dispatcher
        self.run, self.deck, self.image, self.journal = run, deck, image, journal
        self.lock = Lock()
        self.shift = 0
        self.seq = 0

    def dispatch(self, name, args):
        with self.lock:
            if "mcp__table__" + name not in ALLOWED:
                raise ValueError("Unknown desk action")
            result = self.dispatcher(
                self.run, self.deck, self.shift, name, args, self.image
            )
            safe_public(result)
            self.seq += 1
            print(
                json.dumps(
                    dict(
                        seq=self.seq,
                        shift=self.shift,
                        tool=name,
                        args=args,
                        result=result,
                    ),
                    ensure_ascii=False,
                ),
                file=self.journal,
                flush=True,
            )
            return result


def preserve_session(client, trace, sid):
    matches = list((client / "config/projects").glob("*/" + sid + ".jsonl"))
    if len(matches) > 1:
        raise ValueError("Ambiguous native session file")
    if matches:
        shutil.copyfile(matches[0], trace / "native-session.jsonl")


def trial(deck, run, acceptance, image, provider_cmd):
    iid = image_id(image)
    gate = json.loads(acceptance.read_bytes())
    if not (
        gate["status"] == "passed"
        and gate["image"] == iid
        and gate["task_sha256"] == fingerprint()
        and gate["deck_sha256"] == identity()["deck_sha256"] == deck_hash(deck)
        and gate["material"] == MATERIAL
        and gate["scoring"] == SCORING
        and gate["positive_negative"]
        and gate["active_amendments"] == 292
    ):
        raise ValueError("Frozen office or acceptance differs")
    init(run)
    trace = run / "trace"
    sid = str(uuid.uuid4())
    info = dict(
        harness="claude-code",
        model=MODEL,
        thread=sid,
        material=MATERIAL,
        scoring=SCORING,
        image=iid,
        release_sha256=gate["deck_sha256"],
        task_sha256=gate["task_sha256"],
        acceptance_sha256=digest_file(acceptance),
        started=now(),
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        native_compaction="default",
        interface=INTERFACE,
        request_limit=None,
        provider="Volcengine Ark / Chat Completions",
        thinking="disabled",
        windows=[],
    )
    save(run / "environment.json", info)
    save(trace / "player-tools.json", TOOLS)
    try:
        with (
            TemporaryDirectory() as td,
            ExitStack() as cleanup,
            (trace / "actions.jsonl").open("x") as journal,
        ):
            client = Path(td)
            cleanup.callback(preserve_session, client, trace, sid)
            (client / "desk").mkdir()
            desk = Desk(run, deck, iid, journal, dispatch)
            with (
                broker(desk) as (url, token),
                Gateway(
                    "host-command-transport"
                    if provider_cmd
                    else os.environ["ARK_API_KEY"],
                    run,
                    allowed=ALLOWED,
                    private_markers=PRIVATE_MARKERS,
                    model=MODEL,
                    url=URL,
                    timeout=300,
                    direct_response=True,
                    inspect_body=lambda body: wire_check(body, TOOLS),
                ) as gw,
            ):
                if provider_cmd:
                    gw.opener = CommandTransport(provider_cmd)
                config = frozen_mcp(
                    client, url, token, specs=TOOLS, recover_errors=True
                )
                for sh in range(1, 15):
                    desk.shift = sh
                    prompt = release(run, deck, sh)
                    mount(run, deck, sh, iid)
                    safe_public(prompt)
                    (trace / f"prompt-{sh}.txt").write_text(prompt)
                    first = gw.count + 1
                    run_claude(
                        run,
                        sh,
                        gw,
                        sid,
                        prompt,
                        client,
                        config=config,
                        context=CONTEXT,
                        allowed=ALLOWED,
                        first_session=sh == 1,
                        max_output_tokens=8192,
                    )
                    native = [
                        json.loads(l)
                        for l in (trace / f"turn-{sh}.jsonl").read_text().splitlines()
                    ]
                    end = [e for e in native if e.get("type") == "result"]
                    if (
                        len(end) != 1
                        or end[0]["session_id"] != sid
                        or end[0].get("is_error")
                    ):
                        raise ValueError("Invalid native result")
                    seal(run, sh)
                    info["windows"].append(
                        dict(
                            shift=sh,
                            first_request=first,
                            last_request=gw.count,
                            last_action=desk.seq,
                        )
                    )
                    save(run / "environment.json", info)
                    print(
                        f"{now()} sealed shift {sh}, {gw.count} requests, {desk.seq} tools",
                        flush=True,
                    )
        if not (trace / "native-session.jsonl").is_file():
            raise ValueError(
                "Complete native persistence file missing from the closed session"
            )
        replay(run)
        g = score(run, {}, iid)
        save(run / "grade.json", g)
        return g["total"]
    except BaseException:
        m = json.loads((run / "manifest.json").read_text())
        m["status"] = "interrupted"
        save(run / "manifest.json", m)
        raise
    finally:
        info["stopped"] = now()
        save(run / "environment.json", info)
