"""Play the admitted W11 desk in one native Claude Code session through the Ark API."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from threading import Lock
import time
from uuid import uuid4

from tasks.c8.claude import native_client, mcp_config
from tasks.s4.tools import broker
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL
from .codex import BRIEFS, CONTEXT, PRIVATE, save, window_prompt
from .flow import Trial
from .office import specs
from .release import validate_freeze
from .world import TICKETS


def live(run, freeze, materials, runtime, images):
    validate_freeze(freeze, materials, runtime, images)
    started = time.monotonic()
    session = str(uuid4())
    meta = dict(
        model=MODEL,
        harness="claude-code",
        session=session,
        automatic_compaction="native default",
        freeze=sha256(freeze.read_bytes()).hexdigest(),
        status="started",
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
    )
    catalogue = specs()
    names = {t["name"] for t in catalogue}
    allowed = {"mcp__station__" + name for name in names}
    key = os.environ["ARK_API_KEY"]
    with Trial(run, runtime, images, materials) as trial:

        class Station:
            lock = Lock()

            def dispatch(self, name, args):
                if name not in names:
                    raise ValueError("Unknown office service")
                with self.lock:
                    return trial.call(name, args)

        def inspect(data):
            request = json.loads(data)
            if any(
                t["function"]["name"] not in allowed for t in request.get("tools", [])
            ):
                raise ValueError("Unexpected model-visible service")
            if any(t.key.encode() in data for t in TICKETS if t.window > trial.window):
                raise ValueError("Future docket in provider request")

        save(run / "environment.json", meta)
        try:
            with (
                broker(Station(), max_body_bytes=2**31) as (url, token),
                Gateway(
                    key,
                    run,
                    model=MODEL,
                    allowed=allowed,
                    private_markers=(key, token, *PRIVATE),
                    inspect_body=inspect,
                    timeout=600,
                    bypass_proxy=True,
                    stream_upstream=True,
                ) as gw,
                native_client(run, session) as client,
            ):
                config = mcp_config(client, url, token)
                save(client / "catalog.json", catalogue)
                for w, brief in enumerate(BRIEFS, 1):
                    prompt = window_prompt(trial, w, brief)
                    (trial.trace / f"prompt-{w}.txt").write_text(prompt)
                    run_claude(
                        run,
                        w,
                        gw,
                        session,
                        prompt,
                        client,
                        config=config,
                        context=CONTEXT,
                        allowed=allowed,
                        first_session=w == 1,
                    )
                    trial.close()
            meta["status"] = "completed"
        except BaseException:
            meta["status"] = "interrupted"
            raise
        finally:
            meta["elapsed_seconds"] = time.monotonic() - started
            save(run / "environment.json", meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    for name in ("freeze", "materials", "runtime", "images"):
        parser.add_argument("--" + name, required=True, type=Path)
    live(**vars(parser.parse_args()))
