"""Run the fixed English arcade tickets in a single isolated native Codex thread."""

import argparse
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import subprocess

from tasks.c1.runstate import freeze
from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from tasks.w1.office import shell
from .codex_provider import restricted_endpoint
from .grade import fingerprint, grade
from .run import CONTEXT, TOOLS
from .v5 import replay as port_replay
from .v53 import handover as blind_handover
from .v55 import scenario as archive_desk

def run(dest, provider_url, effort, edition="5.5", *, handover=None, summary=False):
    if edition != "5.5":
        raise ValueError("Only Crossport 5.5 may enroll with a private rubric")
    if summary and not handover:
        raise ValueError("A register requires a handover")
    if not provider_url:
        raise ValueError(
            "Set OPENAI_BASE_URL for the tool-restricted native arcade run"
        )
    model = "gpt-6.1-terra"
    desk, scoring = archive_desk, archive_desk.SCORING
    image = subprocess.check_output(
        ["docker", "image", "inspect", desk.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir()
    work = dest / "work"
    inherited = None
    if handover:
        inherited = blind_handover.restore(handover.resolve(), dest, desk)
    else:
        desk.setup(work)
    meta = dict(
        protocol=desk.VERSION,
        scoring=scoring,
        status="running",
        image=image,
        seed=desk.SEED,
        model=model,
        effort=effort,
        harness="codex-app-server",
        cli=subprocess.check_output(["codex", "--version"], text=True).strip(),
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=desk.HERE, text=True
        ).strip(),
        start=datetime.now(timezone.utc).isoformat(),
        limit=None,
        turns=[],
    )
    if handover:
        meta["suffix_evaluator"] = blind_handover.verifier_hash()
    meta.update(condition=("verified-register" if summary else "fresh-handover") if handover else "continuous",
                inherited=inherited, billed_cost=None, budget_status="open", **desk.edition_hashes())
    desk.write(dest / "manifest.json", meta)

    def dispatch(name, args):
        if name != "arcade_shell" or set(args) != {"command"}:
            raise ValueError("Unexpected arcade call")
        try:
            return shell(
                work,
                args["command"],
                "docker",
                writable=desk.WRITABLE,
                image=image,
                mount="/workspace",
                timeout=90,
                check_runtime=True,
            )
        except RuntimeError as exc:
            if not str(exc).startswith("Docker could not start the sandbox:"):
                raise
            # No container ID was issued and no participant command ran.
            return {"status": 125, "output": "Arcade sandbox failed to start. Retry the command."}
        except subprocess.TimeoutExpired as exc:
            # A timed-out shell may have run. Never replay that command automatically.
            if not isinstance(exc.cmd, list) or exc.cmd[:3] != ["docker", "rm", "-f"]:
                raise
            container = exc.cmd[-1]
            result = subprocess.run(["docker", "rm", "-f", container], capture_output=True,
                                    text=True, timeout=60)
            if result.returncode and "No such container" not in result.stderr:
                raise RuntimeError("Could not confirm the timed-out arcade shell stopped") from exc
            return {"status": 124, "output": "Arcade shell timed out. Inspect your work before retrying."}


    try:
        endpoint = restricted_endpoint(provider_url, trace, model,
                                       inspect_body=desk.verify_public)
        with endpoint as url, Client(
            dest, model, effort, provider_url=url, single_agent=True
        ) as client:
            meta["session"] = client.start(
                CONTEXT,
                [dict(TOOLS[0], name="arcade_shell")],
                language="en",
                seat_instructions="Work independently in this single thread. Use only arcade_shell for the offline work in /workspace. Complete the release yourself.",
            )
            for t in range(6 if handover else 1, 10):
                states = port_replay.prior(dest, t)
                data = desk.packet(t, states["east"])
                last = json.loads((dest/"receipts"/f"advice-{t-1}.json").read_text()) if t>1 else None
                prompt = desk.release(work, t, data, last)
                if t == 6 and summary:
                    prompt += blind_handover.register()
                (trace / f"prompt-{t}.txt").write_text(prompt)
                answer, usage = client.turn(t, prompt, dispatch)
                if (
                    recorded_turn(dest, t, client.thread, prompt, client.specs)
                    != answer
                ):
                    raise ValueError("Native handoff mismatch")
                tree = dest / "snapshots" / str(t)
                omitted = freeze(work / "project", tree)
                receipt = {}
                evidence = dest / "receipts"
                evidence.mkdir(exist_ok=True)
                record = desk.checkpoint(dest, t, image, states, evidence)
                receipt["receipt"] = port_replay.receipt_hash(record)
                if t == 5:
                    freeze(work, dest / "handover-5")
                    receipt["workspace"] = fingerprint(dest / "handover-5")
                meta["turns"].append(
                    dict(
                        turn=t,
                        **receipt,
                        attempts=[t],
                        source=fingerprint(tree),
                        omitted=omitted,
                        session_usage_total=usage,
                    )
                )
                desk.write(dest / "manifest.json", meta)
                print(f"Frozen release {t}/9", flush=True)
        meta["status"] = "complete"
        meta["budget_status"] = "completed without request cap"
    except BaseException:
        meta["status"] = "error"
        meta["budget_status"] = "interrupted"
        raise
    finally:
        meta["end"] = datetime.now(timezone.utc).isoformat()
        desk.write(dest / "manifest.json", meta)
    desk.write(dest / "usage.json", native_usage(dest, meta))
    return grade(dest, dest / "evaluation", scoring)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--edition", choices=["5.5"], default="5.5")
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="medium")
    parser.add_argument("--handover-from", type=Path)
    parser.add_argument("--with-register", action="store_true")
    args = parser.parse_args()
    url = os.getenv("OPENAI_BASE_URL")
    if url and not os.getenv("OPENAI_API_KEY"):
        os.environ["OPENAI_API_KEY"] = getpass.getpass("Provider key: ")
    print(run(args.dest.resolve(), url, args.effort, args.edition, handover=args.handover_from, summary=args.with_register)["points"])
