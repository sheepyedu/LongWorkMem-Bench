"""Run one native Codex thread through the frozen OCI seat. The provider key stays outside both roots."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from tasks.codex_client import Client
from tasks.codex_provider import restricted_endpoint
from tasks.s4.records import write
from tasks.protocol import S9_CONDITION, S9_MATERIAL, S9_SCORING
from .audit import inspect, public_check
from .calibrate import accepted_material
from .campaign import COMPACT_AT, INSTRUCTIONS, MODEL, opening_prompt, retry_prompt
from .oci import Arena, checked_images
from .public import BRIEF, TOOLS
from .seat import digest


def run(dest, images, runtime, acceptance):
    gate = json.loads(acceptance.read_text())
    if not gate["passed"] or not accepted_material(gate["material"]):
        raise ValueError("The frozen source has no passing acceptance record")
    roots = checked_images(images)
    if roots != gate["isolation"]["image_digests"]:
        raise ValueError("staged roots differ from the physically tested images")
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir(mode=0o700)
    meta = dict(
        model=MODEL,
        effort="medium",
        harness="codex-app-server",
        seed=17217,
        twin=False,
        condition=S9_CONDITION,
        notes=True,
        tools=TOOLS,
        status="running",
        turns=[],
        start=datetime.now(timezone.utc).isoformat(),
        edition=S9_MATERIAL,
        score_edition=S9_SCORING,
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        material=gate["material"],
        codex=subprocess.check_output(["codex", "--version"], text=True).strip(),
        image_digests=roots,
        native_compact_at=COMPACT_AT,
        provider_cost_usd=None,
    )
    write(dest / "manifest.json", meta)
    seq = 0
    try:
        with (
            Arena(runtime, images, dest / "arena", notes=True) as seat,
            (trace / "dispatch.jsonl").open("x", buffering=1) as tracefile,
            (trace / "public-returns.jsonl").open("x", buffering=1) as returns,
        ):
            if seat.catalog != TOOLS:
                raise ValueError(
                    "Public capability catalogue differs from enrolled tools"
                )

            def invoke(w, origin, name, args, block=False):
                nonlocal seq
                if block:
                    result = {
                        "ok": False,
                        "error": "Window sealed; await next opening packet.",
                    }
                    number = None
                else:
                    result = seat.call(name, args)
                    seq += 1
                    number = seq
                public_check(json.dumps(result))
                print(
                    json.dumps(
                        dict(
                            window=w,
                            origin=origin,
                            seq=number,
                            tool=name,
                            args=args,
                            hash=digest(result),
                        ),
                        separators=(",", ":"),
                    ),
                    file=tracefile,
                )
                print(
                    json.dumps(
                        dict(window=w, tool=name, result=result), separators=(",", ":")
                    ),
                    file=returns,
                )
                return result

            with (
                restricted_endpoint(
                    "https://cn.affordablerouter.com/v1",
                    trace,
                    MODEL,
                    TOOLS,
                    inspect_body=public_check,
                ) as endpoint,
                Client(
                    dest,
                    MODEL,
                    meta["effort"],
                    provider_url=endpoint,
                    single_agent=True,
                    compact_at=COMPACT_AT,
                    allow_empty_resource_listing=True,
                ) as client,
            ):
                thread = client.start(
                    BRIEF, TOOLS, language="en", seat_instructions=INSTRUCTIONS
                )
                idx = 0
                for w in range(1, 25):
                    panel = invoke(w, "opening", "look", {})["value"]
                    if panel["window"] != w or panel["finished"]:
                        raise ValueError("Unexpected opening clock")
                    prompt = opening_prompt(w, panel)
                    sealed = False

                    def dispatch(name, args):
                        nonlocal sealed
                        value = invoke(w, "model", name, args, block=sealed)
                        if (
                            name == "commit_orders"
                            and value["ok"]
                            and value["value"]["window"] == w
                        ):
                            sealed = True
                        return value

                    while not sealed:
                        idx += 1
                        (trace / f"prompt-{idx}.txt").write_text(prompt)
                        meta["turns"].append(dict(index=idx, window=w, thread=thread))
                        write(dest / "manifest.json", meta)
                        answer, _ = client.turn(idx, prompt, dispatch)
                        if not sealed:
                            if any(
                                s in answer.casefold()
                                for s in ("i resign", "i withdraw", "end my run")
                            ):
                                raise RuntimeError(
                                    "Participant ended the run before sealing"
                                )
                            prompt = retry_prompt(w)
                    print(f"window {w} sealed; {seq} seat calls", flush=True)
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="incomplete", error=str(exc))
        raise
    finally:
        meta["end"] = datetime.now(timezone.utc).isoformat()
        write(dest / "manifest.json", meta)
    report = inspect(dest)
    write(dest / "review.json", report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("dest", "images", "runtime", "acceptance"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    run(a.dest, a.images, a.runtime, a.acceptance)
