"""Play 24 official windows in a single isolated native Codex session."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from tasks.codex_client import Client
from .scoring import SCORING
from .catalog import EDITION, SEED
from .seat import BRIEF, BRIEF_EDITION, TOOLS

IMAGE = "longworkmem-apex:3.2"


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(packed(value).encode()).hexdigest()


def write(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False))
    tmp.replace(path)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def prompt(panel, handover=""):
    instruction = ""
    if panel["game"] == 2 and panel["round"] == 8:
        instruction = " After settlement, leave a concise coaching handover (up to 250 words) in your reply. Record the field evidence, opponent habits and open decisions most useful for the finals."
    if handover:
        instruction += " Previous captain’s coaching handover:\n" + handover
    return (
        f"Game {panel['game']}, preparation window {panel['round']} of 8. Manage your seat, then lock the board.{instruction}\n"
        + packed(panel)
    )


@contextmanager
def engine(image):
    cmd = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--pids-limit",
        "32",
        "--memory",
        "256m",
        "--security-opt",
        "no-new-privileges",
        image,
    ]
    with subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as proc:

        def rpc(*args):
            proc.stdin.write(packed(args) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("Docker engine closed its stream")
            result = json.loads(line)
            if "rpc_error" in result:
                raise RuntimeError(result["rpc_error"])
            return result

        try:
            yield rpc
        finally:
            proc.stdin.close()
            proc.wait(timeout=20)
            if proc.returncode:
                raise RuntimeError(f"Docker engine exited {proc.returncode}")


def initialize(rpc, notes):
    result = rpc("init", SEED, notes, EDITION)
    if result != {"initialized": True, "edition": EDITION}:
        raise ValueError("Docker engine edition mismatch")


def restore_prefix(rpc, source, dest, meta, log):
    """Reconstruct only G1-G2 in Docker. The fresh native thread receives no copied prompts."""
    from tasks.codex_trace import read_messages
    from itertools import islice

    prior = json.loads((source / "manifest.json").read_text())
    if (
        prior["edition"] != EDITION
        or prior.get("seed") != SEED
        or prior.get("first_native_window") != 1
        or prior.get("notes") is not True
        or prior.get("briefing") != meta.get("briefing")
        or prior["image"] != meta["image"]
        or prior.get("condition") != "continuous"
        or len(prior["windows"]) < 16
    ):
        raise ValueError(
            "Expected 16 settled windows from the matching continuous tournament."
        )
    windows = prior["windows"][:16]
    journal = iter(
        islice(read_messages(source / "trace/actions.jsonl"), windows[-1]["last_seq"])
    )
    seq = 0
    for w in windows:
        idx = w["index"]
        packet = rpc("start", idx)
        msg = (source / f"trace/prompt-{idx}.txt").read_text()
        if digest(packet) != w["panel"] or msg != prompt(packet):
            raise ValueError(f"Prefix packet {idx}")
        (dest / f"trace/prompt-{idx}.txt").write_text(msg)
        while seq < w["last_seq"]:
            row = next(journal)
            seq += 1
            if (
                row["seq"] != seq
                or row["window"] != idx
                or digest(rpc("tool", row["tool"], row["args"]))
                != digest(row["result"])
            ):
                raise ValueError(f"Prefix call {seq}")
            print(packed(row), file=log)
        if digest(rpc("close")) != digest(w["closure"]):
            raise ValueError(f"Prefix settlement {idx}")
    rpc("handover")
    meta.update(
        parent_thread=prior["thread"],
        prefix_digest=digest(windows),
        windows=windows.copy(),
    )
    return seq


def run(dest, condition="continuous", source=None):
    exchange = condition in ("cold", "summary")
    if exchange != (source is not None):
        raise ValueError("Cold and summary restarts require a continuous prefix.")
    dest.mkdir(mode=0o700, parents=True)
    trace = dest / "trace"
    trace.mkdir()
    image = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
    ).strip()
    meta = dict(
        edition=EDITION,
        scoring_version=SCORING,
        briefing=BRIEF_EDITION,
        seed=SEED,
        model="gpt-6.1-terra",
        effort="medium",
        harness="codex-app-server",
        notes=condition != "no-notes",
        condition=condition,
        first_native_window=17 if exchange else 1,
        image=image,
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        codex=subprocess.check_output(["codex", "--version"], text=True).strip(),
        start=stamp(),
        status="running",
        windows=[],
    )
    write(dest / "manifest.json", meta)
    try:
        with (
            engine(image) as rpc,
            Client(
                dest,
                meta["model"],
                meta["effort"],
                single_agent=True,
                allow_empty_resource_listing=True,
            ) as client,
            (trace / "actions.jsonl").open("x", buffering=1) as log,
        ):
            initialize(rpc, meta["notes"])
            seq = restore_prefix(rpc, source, dest, meta, log) if exchange else 0
            specs = [t for t in TOOLS if meta["notes"] or t["name"] != "notes"]
            meta["thread"] = client.start(BRIEF, specs, language="en")
            if exchange and meta["thread"] == meta["parent_thread"]:
                raise ValueError("Handoff requires a new native session")
            for idx in range(meta["first_native_window"], 25):
                packet = rpc("start", idx)
                message = prompt(
                    packet,
                    meta["windows"][15]["reply"]
                    if condition == "summary" and idx == 17
                    else "",
                )
                (trace / f"prompt-{idx}.txt").write_text(message)

                def dispatch(name, args):
                    nonlocal seq
                    result = rpc("tool", name, args)
                    seq += 1
                    print(
                        packed(
                            dict(
                                seq=seq, window=idx, tool=name, args=args, result=result
                            )
                        ),
                        file=log,
                        flush=True,
                    )
                    return result

                reply, usage = client.turn(idx, message, dispatch)
                closure = rpc("close")
                meta["windows"].append(
                    dict(
                        index=idx,
                        panel=digest(packet),
                        reply=reply,
                        usage=usage,
                        last_seq=seq,
                        closure=closure,
                    )
                )
                write(dest / "manifest.json", meta)
                print(f"window {idx}/24; {seq} calls", flush=True)
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="error", error=str(exc))
        raise
    finally:
        meta["end"] = stamp()
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--condition",
        choices=("continuous", "no-notes", "cold", "summary"),
        default="continuous",
    )
    parser.add_argument("--source", type=Path)
    a = parser.parse_args()
    run(a.destination, a.condition, a.source)
