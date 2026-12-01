"""Play the fixed Seventh Dawn case in one continuous native thread."""

import argparse
from pathlib import Path
import json
import shutil
import subprocess

from tasks.codex_client import Client
from tasks.s10.run import engine, digest, write, packed, stamp
from .world import SEED
from .registry import EDITION, MAX_DAYS, INTERFACE
from .seat import TOOLS, BRIEF

IMAGE = "longworkmem-grayhaven:5.1"
MODEL = "gpt-6.1-terra"
NATIVE_COMPACT_AT = 128_000
PROTOCOL = "grayhaven-contested-single"


class CampaignClient(Client):
    def preserve_session(self):
        """Keep the isolated native history when its transient client home is cleaned."""
        target = self.run / "native-session.jsonl"
        sessions = Path(self.desk).parent / "client" / "sessions"
        found = list(sessions.glob("*/*/*/*-" + self.thread + ".jsonl"))
        if len(found) == 1:
            if target.exists():
                if not target.samefile(found[0]):
                    shutil.copyfile(found[0], target)
            else:
                try:
                    target.hardlink_to(found[0])
                except OSError:
                    shutil.copyfile(found[0], target)

    def rpc(self, method, params):
        if method == "thread/start":
            params = {**params, "ephemeral": False}
        return super().rpc(method, params)


def message(panel):
    intro = (
        "Closing register. Inspect your evidence and file your final_deduction now."
        if panel["phase"] == "register"
        else f"Grayhaven, cycle {panel['loop']}/6, day {panel['day']}/7, {panel['phase']} (service day {panel['service_day']}). Settle this window. End your reply after the settlement."
    )
    return intro + "\n" + packed(panel)


def init(rpc, notes):
    if rpc("init", SEED, notes, EDITION, INTERFACE) != {
        "initialized": True,
        "edition": EDITION,
    }:
        raise ValueError("Wrong scenario")


def play_windows(dest, client, rpc, meta, log):
    seq = 0
    trace = dest / "trace"
    for i in range(1, MAX_DAYS * 2 + 2):
        b = rpc("start", i)
        msg = message(b)
        (trace / f"prompt-{i}.txt").write_text(msg)

        def dispatch(name, args):
            nonlocal seq
            result = rpc("tool", name, args)
            seq += 1
            print(
                packed(dict(seq=seq, window=i, tool=name, args=args, result=result)),
                file=log,
                flush=True,
            )
            return result

        answer, usage = client.turn(i, msg, dispatch)
        client.preserve_session()
        close = rpc("close")
        w = dict(
            index=i,
            loop=b.get("loop"),
            day=b.get("day"),
            phase=b["phase"],
            panel=digest(b),
            reply=answer,
            usage=usage,
            last_seq=seq,
            closure=digest(close),
            outcome=close.get("outcome", "filed"),
        )
        meta["windows"].append(w)
        write(dest / "manifest.json", meta)
        print(f"Window {i}: {w['loop']}/{w['day']} {w['outcome']}", flush=True)
        if b["phase"] == "register":
            return
    raise ValueError("Campaign exceeded 84 operating windows and one register")


def run(dest):
    dest = dest.resolve()
    dest.mkdir(mode=0o700, parents=True)
    (dest / "trace").mkdir()
    image = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
    ).strip()
    meta = dict(
        edition=EDITION,
        interface_revision=INTERFACE,
        seed=SEED,
        protocol=PROTOCOL,
        notes=False,
        model=MODEL,
        effort="medium",
        native_compact_at=NATIVE_COMPACT_AT,
        harness="codex-app-server",
        image=image,
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        codex=subprocess.check_output(["codex", "--version"], text=True).strip(),
        windows=[],
        start=stamp(),
        status="running",
        first_native_window=1,
    )
    write(dest / "manifest.json", meta)
    with CampaignClient(
        dest,
        MODEL,
        "medium",
        single_agent=True,
        allow_empty_resource_listing=True,
        compact_at=NATIVE_COMPACT_AT,
    ) as client:
        specs = [t for t in TOOLS if t["name"] != "notes"]
        try:
            meta["thread"] = client.start(BRIEF, specs, language="en")
            with (
                engine(image) as rpc,
                (dest / "trace/actions.jsonl").open("x", buffering=1) as log,
            ):
                init(rpc, meta["notes"])
                play_windows(dest, client, rpc, meta, log)
            meta.update(status="complete", end=stamp())
        except BaseException as exc:
            meta.update(status="error", error=str(exc), end=stamp())
            raise
        finally:
            write(dest / "manifest.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    run(p.parse_args().dest)
