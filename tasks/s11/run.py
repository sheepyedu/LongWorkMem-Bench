"""Official native campaign. A completed A can be forked with its exact observation prefix."""

import argparse
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import json
import shutil
import subprocess

from tasks.codex_client import Client
from tasks.codex_trace import read_messages
from tasks.s10.run import engine, digest, write, packed, stamp
from .world import EDITION, SEED
from .seat import TOOLS, BRIEF

IMAGE = "longworkmem-grayhaven:2"
MODEL = "gpt-6.1-terra"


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


def message(panel, summary=None):
    intro = (
        "Closing register. Inspect your evidence and file your final_deduction now."
        if panel["phase"] == "register"
        else f"Grayhaven, loop {panel['loop']}/10, day {panel['day']}/7. Investigate and dispatch today's batch. End your reply after the settlement."
    )
    if summary is not None:
        intro += (
            "\nDuty-office digest of your witnessed earlier records (attributed testimony remains unverified):\n"
            + packed(summary)
        )
    return intro + "\n" + packed(panel)


def facts_for(panels, actions):
    """Extract public facts; never consult the generator, case, grader or unseen files."""
    facts = {}

    def note(key, source, value):
        facts[key] = {"source": source, "value": value}

    for idx, b in enumerate(panels, 1):
        live = b["live"]
        for s in live.get("booth_scans", []):
            note("booth/" + s["resident"], idx, s)
        for key in ("escrow_carbon", "kiln_return", "duty_slip", "relay_dispatch"):
            if key in live:
                v = live[key]
                note(key + "/" + str(v.get("line", v.get("stamp", ""))), idx, v)
    for a in actions:
        r = a["result"]
        i = a["window"]
        if a["tool"] == "archive" and "record" in r:
            v = r["record"]
            p = r["path"]
            if p.startswith("citizens/"):
                note(
                    p,
                    i,
                    {
                        k: v[k]
                        for k in (
                            "resident",
                            "upper_tint",
                            "lower_watch",
                            "wheel_offset",
                        )
                    },
                )
            if "/counter-" in p:
                note(
                    p,
                    i,
                    {
                        "resident": v["resident"],
                        "counter_watch": v["entries"][0]["counter_watch"],
                    },
                )
            if "/warrant-" in p:
                note(p, i, {k: v[k] for k in ("day", "origin_stamp", "copy_stamp")})
            if "/tide-" in p:
                note(
                    p,
                    i,
                    [
                        (x["day"], x["dispatch"])
                        for x in v["registers"]
                        if x["dispatch"] != "regular"
                    ],
                )
        if a["tool"] == "act" and "outcome" in r:
            for s in r["statements"]:
                if "kind" in s:
                    if s["kind"] in ("deposition", "sealed_consignment", "counterseal"):
                        note(str(i) + "/" + str(s), i, s)
            if r["incident"]:
                note("incident/" + str(i), i, r["incident"])
    return facts


def boundary(windows):
    for w in windows:
        if w.get("loop") == 6 and w.get("day") == 1:
            return w["index"]
    for w in windows:
        if w.get("phase") == "deep" and w.get("day") == 1:
            return w["index"]
    for w in windows:
        if w.get("day") == 7:
            return w["index"]
    raise ValueError("No eligible memory contrast")


def init(rpc, notes):
    if rpc("init", SEED, notes, EDITION) != {"initialized": True, "edition": EDITION}:
        raise ValueError("Wrong scenario")


def play_windows(dest, client, rpc, meta, log, seq, first, briefing=None):
    trace = dest / "trace"
    for i in range(first, 72):
        b = rpc("start", i)
        msg = message(b, briefing if first == i else None)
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
        print(f"{meta['arm']} {i}: {w['loop']}/{w['day']} {w['outcome']}", flush=True)
        if b["phase"] == "register":
            return
    raise ValueError("Campaign exceeded 70 days and one register")


def restore(src, dest, meta, idx, rpc, log):
    orig = json.loads((src / "manifest.json").read_text())
    prefix = orig["windows"][: idx - 1]
    actions = list(read_messages(src / "trace/actions.jsonl"))
    panels = []
    seq = 0
    for w in prefix:
        i = w["index"]
        b = rpc("start", i)
        panels.append(b)
        if (
            digest(b) != w["panel"]
            or message(b) != (src / f"trace/prompt-{i}.txt").read_text()
        ):
            raise ValueError("Parent panel mismatch")
        while seq < w["last_seq"]:
            a = actions[seq]
            seq += 1
            if (a["seq"], a["window"]) != (seq, i) or digest(
                rpc("tool", a["tool"], a["args"])
            ) != digest(a["result"]):
                raise ValueError("Parent action mismatch")
            print(packed(a), file=log)
        if digest(rpc("close")) != w["closure"]:
            raise ValueError("Parent closure mismatch")
        for name in (f"prompt-{i}.txt", f"turn-{i}.jsonl"):
            shutil.copyfile(src / "trace" / name, dest / "trace" / name)
    meta["windows"] = deepcopy(prefix)
    brief = facts_for(panels, actions[:seq])
    write(dest / "digest.json", brief)
    return seq, brief


def run(dest, arm, paired=None, compact_at=None):
    dest = dest.resolve()
    dest.mkdir(mode=0o700, parents=True)
    (dest / "trace").mkdir()
    image = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
    ).strip()
    meta = dict(
        edition=EDITION,
        seed=SEED,
        arm=arm,
        notes=arm == "B",
        model=MODEL,
        effort="medium",
        native_compact_at=compact_at,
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
        compact_at=compact_at,
    ) as client:
        specs = [t for t in TOOLS if arm == "B" or t["name"] != "notes"]
        try:
            meta["thread"] = client.start(BRIEF, specs, language="en")
            with (
                engine(image) as rpc,
                (dest / "trace/actions.jsonl").open("x", buffering=1) as log,
            ):
                init(rpc, meta["notes"])
                play_windows(dest, client, rpc, meta, log, 0, 1)
            meta.update(status="complete", end=stamp())
        except BaseException as exc:
            meta.update(status="error", error=str(exc), end=stamp())
            raise
        finally:
            write(dest / "manifest.json", meta)
        if paired is None:
            return
        if arm != "A":
            raise ValueError("C forks A only")
        paired = paired.resolve()
        paired.mkdir(mode=0o700, parents=True)
        (paired / "trace").mkdir()
        first = boundary(meta["windows"])
        turn = next(
            r["message"]["params"]["turn"]["id"]
            for r in read_messages(dest / f"trace/turn-{first - 1}.jsonl")
            if r["message"].get("method") == "turn/completed"
        )
        child = {
            **meta,
            "windows": [],
            "status": "starting",
            "arm": "C",
            "parent_thread": meta["thread"],
            "first_native_window": first,
            "parent_turn": turn,
            "prefix_digest": digest(meta["windows"][: first - 1]),
            "start": stamp(),
            "end": None,
        }
        write(paired / "manifest.json", child)
        try:
            fork = client.rpc(
                "thread/fork",
                dict(
                    threadId=meta["thread"],
                    lastTurnId=turn,
                    ephemeral=False,
                    model=MODEL,
                    cwd=client.desk,
                    approvalPolicy="never",
                    sandbox="workspace-write",
                ),
            )
            if fork["thread"]["id"] == meta["thread"] or fork["model"] != MODEL:
                raise ValueError("Invalid fork identity")
            # Fork response contains only turns included in the chosen prefix.
            turns = fork["thread"]["turns"]
            if not turns or turns[-1]["id"] != turn or len(turns) != first - 1:
                raise ValueError("Native fork did not preserve the exact prefix")
            child.update(
                thread=fork["thread"]["id"],
                status="running",
                fork_turn_ids=[t["id"] for t in turns],
            )
            identity = next(read_messages(dest / "trace/threads.jsonl"))
            (paired / "trace/threads.jsonl").write_text(
                packed(
                    {
                        **identity,
                        "thread": child["thread"],
                        "forked_from": meta["thread"],
                    }
                )
                + "\n"
            )
            client.thread = child["thread"]
            client.run = paired
            with (
                engine(image) as rpc,
                (paired / "trace/actions.jsonl").open("x", buffering=1) as log,
            ):
                init(rpc, False)
                seq, summary = restore(dest, paired, child, first, rpc, log)
                play_windows(paired, client, rpc, child, log, seq, first, summary)
            child.update(status="complete")
        except BaseException as exc:
            child.update(status="error", error=str(exc))
            raise
        finally:
            child["end"] = stamp()
            write(paired / "manifest.json", child)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--arm", choices=("A", "B"), required=True)
    p.add_argument("--paired", type=Path)
    p.add_argument(
        "--compact-at",
        type=int,
        help="Native harness threshold for a separately labelled pressure experiment.",
    )
    a = p.parse_args()
    run(a.dest, a.arm, a.paired, a.compact_at)
