"""Run one Claude Code player through the frozen notebook campaign."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

from tasks.c4.v52.claude import native_client
from tasks.protocol import S9_CONDITION, S9_MATERIAL, S9_SCORING
from tasks.s4.records import read_lines, write
from tasks.s4.tools import broker
from tasks.s10.claude import frozen_mcp
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, LOCAL_QWEN, MODEL as DEEPSEEK, URL
from .audit import PRIVATE_MARKERS, public_check
from .campaign import COMPACT_AT, INSTRUCTIONS, opening_prompt, retry_prompt
from .grade import WEIGHTS
from .live import LiveDesk, accepted_images
from .oci import Arena
from .public import BRIEF, TOOLS

MODELS = {"deepseek": DEEPSEEK, "qwen": LOCAL_QWEN}
LOCAL_URL = "http://127.0.0.1:19148/v1/chat/completions"
CATALOG = {"mcp__table__" + t["name"]: (t["description"], t["inputSchema"]) for t in TOOLS}
CONTEXT = BRIEF + "\n\n" + INSTRUCTIONS


def now():
    return datetime.now(timezone.utc).isoformat()


def check_wire(body):
    public_check(body)
    if any(k.encode() in body for k in WEIGHTS):
        raise ValueError("Private scoring label in provider payload")
    tools = json.loads(body).get("tools", [])
    if tools:
        actual = {
            t["function"]["name"]: (t["function"]["description"], t["function"]["parameters"]) for t in tools
        }
        if len(tools) != len(CATALOG) or actual != CATALOG:
            raise ValueError("Provider capabilities differ from the frozen player catalogue")


def resumable_failure(trace, first, last):
    if last < first:
        return False
    call = json.loads((trace / f"api-{last:04}.json").read_text())
    return (
        call.get("status") in (408, 409, 429, 500, 502, 503, 504)
        and call.get("failure_kind")
        in (
            "gateway_or_upstream_error",
            "transport_timeout",
            "truncated_tool_arguments",
            "invalid_tool_arguments",
        )
        and "Private" not in call.get("error", "")
        and "catalogue" not in call.get("error", "")
    )


def run(dest, images, runtime, acceptance, provider):
    dest = dest.resolve()
    roots, material = accepted_images(images, acceptance)
    model = MODELS[provider]
    key, url = (os.environ["ARK_API_KEY"], URL) if provider == "deepseek" else ("local", LOCAL_URL)
    cli = subprocess.check_output(["claude", "--version"], text=True).strip()
    session = str(uuid.uuid4())
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir(mode=0o700)
    meta = dict(
        model=model,
        provider=provider,
        endpoint=url,
        harness="claude-code",
        cli=cli,
        seed=17217,
        twin=False,
        notes=True,
        condition=S9_CONDITION,
        edition=S9_MATERIAL,
        score_edition=S9_SCORING,
        material=material,
        image_digests=roots,
        tools=TOOLS,
        thread=session,
        native_compact_window=COMPACT_AT,
        max_output_tokens=8192,
        direct_response=True,
        provider_cost_usd=None,
        start=now(),
        status="running",
        turns=[],
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    )
    write(dest / "manifest.json", meta)
    try:
        with (
            Arena(runtime, images, dest / "arena", notes=True) as seat,
            (trace / "dispatch.jsonl").open("x") as journal,
            (trace / "public-returns.jsonl").open("x") as returns,
            native_client(dest, session) as client,
        ):
            if seat.catalog != TOOLS or not all(seat.inspection.values()):
                raise ValueError("Seat isolation or tool catalogue mismatch")
            desk = LiveDesk(seat, journal, returns)
            with (
                broker(desk) as (rpc, token),
                Gateway(
                    key,
                    dest,
                    model=model,
                    url=url,
                    allowed=CATALOG,
                    bypass_proxy=True,
                    timeout=600,
                    private_markers=(
                        *PRIVATE_MARKERS,
                        token,
                        (seat.run_private / "referee-canary").read_text(),
                    ),
                    direct_response=True,
                    inspect_body=check_wire,
                ) as gateway,
            ):
                config = frozen_mcp(client, rpc, token, specs=TOOLS, recover_errors=True)
                for w in range(1, 25):
                    prompt = opening_prompt(w, desk.open(w))
                    errors = 0
                    while not desk.sealed:
                        i = len(meta["turns"]) + 1
                        block = dict(index=i, window=w, thread=session, first_request=gateway.count + 1)
                        meta["turns"].append(block)
                        (trace / f"prompt-{i}.txt").write_text(prompt)
                        write(dest / "manifest.json", meta)
                        has_session = any((client / "config/projects").glob(f"*/{session}.jsonl"))
                        try:
                            run_claude(
                                dest,
                                i,
                                gateway,
                                session,
                                prompt,
                                client,
                                config=config,
                                context=CONTEXT,
                                allowed=CATALOG,
                                first_session=not has_session,
                                compact_window=COMPACT_AT,
                                max_output_tokens=8192,
                            )
                        except RuntimeError as exc:
                            block.update(status="interrupted", error=str(exc), last_request=gateway.count)
                            write(dest / "manifest.json", meta)
                            if (
                                not resumable_failure(trace, block["first_request"], gateway.count)
                                or errors >= 2
                            ):
                                raise
                            errors += 1
                            time.sleep(3 * errors)
                        else:
                            result = [
                                e for e in read_lines(trace / f"turn-{i}.jsonl") if e.get("type") == "result"
                            ]
                            if len(result) != 1 or result[0].get("session_id") != session:
                                raise ValueError("Missing native session receipt")
                            block.update(status="returned", last_request=gateway.count)
                            if not desk.sealed and any(
                                s in result[0].get("result", "").casefold()
                                for s in ("i resign", "i withdraw", "end my run")
                            ):
                                raise RuntimeError("Player resigned before sealing")
                        write(dest / "manifest.json", meta)
                        prompt = retry_prompt(w)
                    print(
                        f"{provider} W{w:02d} sealed, {gateway.count} provider requests, {desk.seq} seat calls",
                        flush=True,
                    )
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="incomplete", error=str(exc))
        raise
    finally:
        meta["end"] = now()
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("provider", choices=MODELS)
    for name in ("dest", "images", "runtime", "acceptance"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    run(args.dest, args.images, args.runtime, args.acceptance, args.provider)
