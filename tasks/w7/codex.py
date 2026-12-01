"""Run the Meridian office in one native Codex thread, with three isolated business tools."""

import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

from tasks.codex_client import Client
from tasks.codex_provider import restricted_endpoint
from tasks.codex_trace import native_usage, recorded_turn
from tasks.w1.office import IMAGE

from .flow import DAYS, advance, save, seal, start
from .materials import PROMPTS
from .office import TOOLS, dispatch
from .mounts import verify


def live(run, provider_url, effort):
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    cli = subprocess.check_output(["codex", "--version"], text=True).strip()
    model = "gpt-6.1-terra"
    start(run)
    env = dict(
        model=model, harness="codex-app-server", cli=cli, effort=effort, image=image
    )
    save(run / "environment.json", env)
    journal = {"turns": []}
    context = "Operate Meridian Plant A. Read input/Operating charter.md. Use the office tools and carry actual receipts forward."
    specs = [{**tool, "name": "meridian_" + tool["name"]} for tool in TOOLS]
    trace = run / "trace"
    requests = trace / "provider-bodies"
    requests.mkdir()

    def retain(body):
        from .transcript import PRIVATE_MARKERS

        if any(marker.encode() in body for marker in PRIVATE_MARKERS):
            raise ValueError("Private scoring material in request")
        digest = hashlib.sha256(body).hexdigest()
        (requests / (digest + ".json.gz")).write_bytes(
            gzip.compress(body, compresslevel=1, mtime=0)
        )

    try:
        with (
            restricted_endpoint(
                provider_url, trace, model, specs, inspect_body=retain
            ) as endpoint,
            Client(
                run, model, effort, provider_url=endpoint, single_agent=True
            ) as client,
        ):
            session = client.start(context, specs, language="en")
            save(run / "environment.json", {**env, "session": session})
            for day in DAYS:
                advance(run, day)
                verify(run, day, image)
                prompt = f"Shift {day}. " + PROMPTS[day - 1]
                (run / "trace" / f"prompt-{day}.txt").write_text(prompt)

                def call(name, args):
                    return dispatch(
                        run, day, name.removeprefix("meridian_"), args, image=image
                    )

                journal["turns"].append({"attempts": [day]})
                answer, _ = client.turn(day, prompt, call)
                if recorded_turn(run, day, session, prompt, client.specs) != answer:
                    raise RuntimeError(f"Native turn mismatch at shift {day}")
                verify(run, day, image, delivery=True)
                seal(run, day, calls=None)
    except BaseException:
        meta = json.loads((run / "manifest.json").read_text())
        meta["status"] = "interrupted"
        save(run / "manifest.json", meta)
        raise
    finally:
        journal["turns"] = [
            r
            for r in journal["turns"]
            if (run / "trace" / f"turn-{r['attempts'][0]}.jsonl").exists()
        ]
        save(run / "usage.json", native_usage(run, journal))
    from .grade import grade

    save(run / "grade.json", grade(run))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--provider-url", required=True)
    parser.add_argument("--effort", choices=("low", "medium", "high"), default="medium")
    args = parser.parse_args()
    live(args.run.resolve(), args.provider_url, args.effort)
