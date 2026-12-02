"""Run one admitted five-attendance campaign, then grade the frozen releases."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import json
import uuid
import subprocess
from tasks.codex_client import Client
from tasks.codex_trace import recorded_turn, native_usage
from .host.desk import Desk, store
from .host.judge import Judge
from .host.admission import verify_admission

MODEL = "gpt-6.1-terra"
BRIEF = (
    "You are the engineer on duty for a civilian Earth-observation service. Work in the isolated "
    "operating checkout over five consecutive attendances. Use dated source records and actual "
    "engineering receipts to maintain one buildable planner. You may maintain notes.md. Keep your working files for handover."
)
TOOL = dict(
    name="orbit_shell",
    description="Run a POSIX shell command in the offline engineering checkout /work. Returns exit_code and combined terminal output.",
    inputSchema=dict(
        type="object",
        properties=dict(command=dict(type="string")),
        required=["command"],
        additionalProperties=False,
    ),
)


class FlightClient(Client):
    def rpc(self, method, params):
        if method == "thread/start":
            params = {**params, "ephemeral": False}
        return super().rpc(method, params)

    def preserve(self, suffix=""):
        if not self.thread:
            return
        sessions = (Path(self.desk).parent / "client" / "sessions").glob(
            "*/*/*/*-" + self.thread + ".jsonl"
        )
        import shutil

        for file in sessions:
            shutil.copyfile(file, self.run / ("native-session" + suffix + ".jsonl"))
            return


def campaign(run, deck, vault, checker, admission, effort="medium", mode="continuous"):
    receipt = verify_admission(admission, deck, vault, checker)
    with Desk(run, deck, vault, checker) as desk:
        meta = dict(
            task="C11",
            edition="OrbitCraft 2.0",
            model=MODEL,
            harness="Codex app-server",
            client_version=subprocess.check_output(
                ["codex", "--version"], text=True
            ).strip(),
            task_revision=subprocess.check_output(
                [
                    "git",
                    "-C",
                    str(Path(__file__).resolve().parent),
                    "rev-parse",
                    "HEAD",
                ],
                text=True,
            ).strip(),
            effort=effort,
            context_mode=mode,
            admission=receipt,
            prompt_language="en",
            start=datetime.now(timezone.utc).isoformat(),
            turns=[],
        )
        dest = desk.root
        store(dest / "run.json", meta)

        def one(client, n):
            prompt = desk.open(n)

            def execute(name, args):
                if name != TOOL["name"] or set(args) != {"command"}:
                    raise ValueError("Invalid engineering operation")
                return desk.shell(args["command"])

            answer, usage = client.turn(n, prompt, execute)
            frozen = desk.seal(uuid.uuid4().hex, implicit=True)
            replay = recorded_turn(
                dest,
                n,
                client.thread,
                prompt,
                {TOOL["name"]},
                allow_empty_resource_listing=True,
            )
            if replay != answer:
                raise RuntimeError("Native answer differs from the transcript")
            (dest / "trace" / f"answer-{n}.md").write_text(answer)
            meta["turns"].append(
                dict(
                    attendance=n,
                    thread=client.thread,
                    attempts=[n],
                    usage=usage,
                    freeze=frozen,
                )
            )
            store(dest / "run.json", meta)
            if desk.error:
                raise RuntimeError(
                    "Mission-control infrastructure failure: " + desk.error
                )

        batches = [range(1, 6)] if mode == "continuous" else [[n] for n in range(1, 6)]
        for batch in batches:
            with FlightClient(
                dest,
                MODEL,
                effort,
                single_agent=True,
                allow_empty_resource_listing=True,
            ) as client:
                try:
                    thread = client.start(BRIEF, [TOOL], language="en")
                    meta.setdefault("thread", thread)
                    store(dest / "run.json", meta)
                    suffix = "" if mode == "continuous" else f"-{batch[0]}"
                    for n in batch:
                        one(client, n)
                        client.preserve(suffix)
                finally:
                    if client.thread:
                        client.preserve("" if mode == "continuous" else f"-{batch[0]}")
            if mode == "reset-with-notes":
                stderr = dest / "trace/codex.stderr"
                if stderr.exists():
                    stderr.rename(dest / "trace" / f"codex-r{batch[0]}.stderr")
        meta.update(
            end=datetime.now(timezone.utc).isoformat(), usage=native_usage(dest, meta)
        )
        store(dest / "run.json", meta)
    return Judge(run, vault, checker, run / "evaluation").grade()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for key in ("run", "deck", "vault", "checker", "admission"):
        p.add_argument(key, type=Path)
    p.add_argument(
        "--mode", choices=("continuous", "reset-with-notes"), default="continuous"
    )
    a = p.parse_args()
    print(json.dumps(campaign(**vars(a))))
