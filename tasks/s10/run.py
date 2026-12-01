"""Play 24 official windows in a single isolated native Codex session."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from tasks.codex_client import Client
from .catalog import SEED
from .seat import BRIEF, TOOLS

IMAGE = "longworkmem-apex:1"
EDITION = "apex-draft-invitational-1"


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


def prompt(panel):
    return (
        f"Game {panel['game']}, preparation window {panel['round']} of 8. Manage your seat, then lock the board.\n"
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


def run(dest):
    dest.mkdir(mode=0o700, parents=True)
    trace = dest / "trace"
    trace.mkdir()
    image = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
    ).strip()
    meta = dict(
        edition=EDITION,
        seed=SEED,
        model="gpt-6.1-terra",
        effort="medium",
        harness="codex-app-server",
        notes=True,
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
            rpc("init", SEED, True)
            meta["thread"] = client.start(BRIEF, TOOLS, language="en")
            seq = 0
            for idx in range(1, 25):
                packet = rpc("start", idx)
                message = prompt(packet)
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
    run(parser.parse_args().destination)
