"""Run one native Codex thread through the frozen OCI seat. The provider key stays outside both roots."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from tasks.codex_client import Client
from tasks.codex_provider import restricted_endpoint
from tasks.s4.records import write
from tasks.protocol import S9_CONDITION, S9_MATERIAL, S9_SCORING
from .audit import inspect, public_check
from .live import LiveDesk, accepted_images
from .campaign import COMPACT_AT, INSTRUCTIONS, MODEL, opening_prompt, retry_prompt
from .oci import Arena
from .public import BRIEF, TOOLS


def run(dest, images, runtime, acceptance):
    roots, material = accepted_images(images, acceptance)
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
        material=material,
        codex=subprocess.check_output(["codex", "--version"], text=True).strip(),
        image_digests=roots,
        native_compact_at=COMPACT_AT,
        provider_cost_usd=None,
    )
    write(dest / "manifest.json", meta)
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

            desk = LiveDesk(seat, tracefile, returns)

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
                    prompt = opening_prompt(w, desk.open(w))
                    while not desk.sealed:
                        idx += 1
                        (trace / f"prompt-{idx}.txt").write_text(prompt)
                        meta["turns"].append(dict(index=idx, window=w, thread=thread))
                        write(dest / "manifest.json", meta)
                        answer, _ = client.turn(idx, prompt, desk.dispatch)
                        if not desk.sealed:
                            if any(
                                s in answer.casefold()
                                for s in ("i resign", "i withdraw", "end my run")
                            ):
                                raise RuntimeError(
                                    "Participant ended the run before sealing"
                                )
                            prompt = retry_prompt(w)
                    print(f"window {w} sealed; {desk.seq} seat calls", flush=True)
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
