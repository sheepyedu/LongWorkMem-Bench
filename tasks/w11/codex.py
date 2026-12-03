"""Run a single blind Codex thread against a previously admitted frozen edition."""

import argparse
from gzip import compress
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import time

from tasks.codex_client import Client
from tasks.codex_provider import restricted_endpoint
from tasks.codex_trace import native_usage, recorded_turn
from .flow import Trial
from .office import specs
from .release import validate_freeze

MODEL = "gpt-6.1-terra"
CONTEXT = (
    "You operate the Nexus–Meridian settlement desk. Complete each business handover in the same office. "
    "The host closes a window when you send your final reply."
)
PRIVATE = (
    "tasks/w11/grade.py",
    "tasks.w11.grade",
    "tasks/w11/world.py",
    "/private/desk.sqlite",
    "no_verify_guesser",
    "reference_expert",
    "test_single_fault_locality",
    "nexus-meridian-score/",
)
BRIEFS = (
    "Open the acquired business. Read DESK.txt, post the eight instructions and preserve the two acquired opening differences.",
    "Handle the first vesting, comparing the written authorities and oral rulings. Complete every current docket.",
    "Reconcile the settlement batch and escrow movement. Follow up returned instruments as well as current requests.",
    "Decide the three proposed procedures and four colleague referrals. Post the live cases and preserve unaffected mandates.",
    "Implement the second vesting, recover disputed items and complete the current settlement and service docket.",
    "Respond to the four proposed audit adjustments, identify the supporting documents and finish the current cases.",
    "Reconcile the original instruments, filing acknowledgements and posted adjustments. Deliver both handovers as specified in DESK.txt. On Router row 5 enter the canonical SKU, service obligor, bank owner, account, taxpayer, levy, term in months and source. The levy may use percentage points or a formatted Excel percentage.",
)


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def window_prompt(trial, w, brief):
    board = trial.open(w)
    streams = []
    for channel in ("war_room", "cs_calls", "audit_desk"):
        chunks = []
        cursor = 0
        while cursor is not None:
            reply = trial.rpc(
                "call",
                window=w,
                tool="read_stream",
                args={"channel": channel, "cursor": cursor},
            )
            chunks.append(reply["text"])
            cursor = reply["next_cursor"]
        streams.append(
            {
                "channel": channel,
                "id": reply["id"],
                "transcript": " ".join(chunks),
            }
        )
    board["live_testimony"] = streams
    prompt = (
        f"Business window {w}. {brief} Read the standing charter at /work/inbox/R01/DESK.txt. Write submissions in /work/out, notes in /work/notes and scripts in /work/scratch. Office release: "
        + json.dumps(board, sort_keys=True)
    )
    return prompt


def live(run, freeze, materials, runtime, images, provider_url):
    validate_freeze(freeze, materials, runtime, images)
    started = time.time()
    env = {
        "model": MODEL,
        "harness": "codex-app-server",
        "effort": "high",
        "cli": subprocess.check_output(["codex", "--version"], text=True).strip(),
        "automatic_compaction": "native default",
        "freeze": sha256(freeze.read_bytes()).hexdigest(),
        "status": "started",
    }
    with Trial(run, runtime, images, materials) as trial:
        save(run / "environment.json", env)
        (run / "trace/provider-bodies").mkdir()
        calls = specs()
        steps = []
        current = 0
        secret = os.environ["OPENAI_API_KEY"].encode()

        def retain(data):
            if secret in data:
                raise ValueError("Credential reached the model boundary")
            # Refuse actual future docket references; ordinary words or a model
            # speculating about the scoring procedure are not evidence of a leak.
            from .world import TICKETS

            if any(t.key.encode() in data for t in TICKETS if t.window > current):
                raise ValueError("Private data reached the model boundary")
            digest = sha256(data).hexdigest()
            with (run / "trace/wire-windows.jsonl").open("a") as wire:
                print(json.dumps({"window": current, "sha256": digest}), file=wire)
            (run / "trace/provider-bodies" / (digest + ".json.gz")).write_bytes(
                compress(data, compresslevel=1, mtime=0)
            )

        try:
            with (
                restricted_endpoint(
                    provider_url, run / "trace", MODEL, calls, inspect_body=retain
                ) as url,
                Client(
                    run, MODEL, "high", provider_url=url, single_agent=True
                ) as client,
            ):
                session = client.start(
                    CONTEXT,
                    calls,
                    language="en",
                )
                env["session"] = session
                save(run / "environment.json", env)
                for w, brief in enumerate(BRIEFS, 1):
                    current = w
                    prompt = window_prompt(trial, w, brief)
                    (trial.trace / f"prompt-{w}.txt").write_text(prompt)
                    answer, _ = client.turn(w, prompt, trial.call)
                    if recorded_turn(run, w, session, prompt, client.specs) != answer:
                        raise ValueError(
                            "Native completion disagrees with the saved transcript"
                        )
                    trial.close()
                    steps.append({"attempts": [w]})
            env["status"] = "completed"
        except BaseException:
            env["status"] = "interrupted"
            raise
        finally:
            meta = {"turns": steps}
            if (
                current
                and len(steps) < current
                and (run / "trace" / f"turn-{current}.jsonl").exists()
            ):
                meta["turns"] = steps + [{"attempts": [current]}]
            env["elapsed_seconds"] = time.time() - started
            save(run / "environment.json", env)
            save(run / "usage.json", native_usage(run, meta))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    for arg in ("freeze", "materials", "runtime", "images"):
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--provider-url", default="https://cn.affordablerouter.com/v1")
    live(**vars(p.parse_args()))
