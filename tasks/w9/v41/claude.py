"""Native Claude Code, one resumed session, provider receipts and host-only office operations."""

import argparse
from contextlib import ExitStack
import json, os, shutil, subprocess, uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from tasks.s4.tools import broker
from tasks.s10.claude import CommandTransport, frozen_mcp
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL, URL
from ..flow import digest, save
from ..run import image_id, verify_mount
from . import edition
from .score import grade

SPECS = edition.TOOLS
ALLOWED = frozenset("mcp__table__" + s["name"] for s in SPECS)
PRIVATE = (
    "tasks.w9.v41.score",
    "v4-private-verifier",
    "scoring_receipt_private",
    "private_evaluation_canary_41",
    "tasks.w9.v4.reconcile",
)
CONTEXT = "Act as Northstar's group operating controller throughout nine consecutive desks. Use the office tools to inspect the current operating, customs, clearing and restricted-trust mandates. Execute the work in the office and retain working papers across desks. Report actual outcomes and unresolved items."


def guard(body):
    wire = json.loads(body)
    tools = wire.get("tools", [])
    if wire["model"] != MODEL or wire.get("thinking") != {"type": "disabled"}:
        raise ValueError("Wrong provider contract.")
    if any(v.encode() in body for v in PRIVATE):
        raise ValueError("Host-only material in provider input.")
    if not tools:
        return
    got = {
        x["function"]["name"]: (
            x["function"]["description"],
            x["function"]["parameters"],
        )
        for x in tools
    }
    expected = {
        "mcp__table__" + x["name"]: (x["description"], x["inputSchema"]) for x in SPECS
    }
    if got != expected or len(tools) != len(SPECS):
        raise ValueError("Provider tools differ from public office.")


class BankDesk:
    def __init__(self, run, journal):
        self.run = run
        self.journal = journal
        self.turn = 0
        self.seq = 0
        self.lock = Lock()
        (run / "bank-packets").mkdir()

    def dispatch(self, name, args):
        with self.lock:
            if "mcp__table__" + name not in ALLOWED:
                raise ValueError("Unknown office operation")
            self.seq += 1
            capture = (
                self.run / "bank-packets" / f"{self.seq:05}.json"
                if name in ("clearing_file", "customs_file")
                else None
            )
            try:
                value = edition.operate(
                    self.run, self.turn, name, args, capture=capture
                )
            except (ValueError, KeyError, TypeError, UnicodeError) as exc:
                value = {"error": str(exc), "status": "not executed"}
            print(
                json.dumps(
                    dict(
                        seq=self.seq, desk=self.turn, tool=name, args=args, result=value
                    ),
                    ensure_ascii=False,
                ),
                file=self.journal,
                flush=True,
            )
            return value


def preserve_session(client, sid, trace):
    files = list((client / "config/projects").glob(f"*/{sid}.jsonl"))
    if len(files) == 1:
        shutil.copyfile(files[0], trace / "session.jsonl")


def execute(run, receipt, provider_command):
    frozen = json.loads(receipt.read_text())
    if not (
        frozen.get("passed")
        and frozen["source"] == edition.fingerprint()
        and frozen["image"] == image_id()
    ):
        raise RuntimeError("This office has no matching accepted release.")
    edition.init(run)
    trace = run / "trace"
    sid = str(uuid.uuid4())
    meta = json.loads((run / "manifest.json").read_text())
    meta.update(
        status="running",
        source=edition.fingerprint(),
        image=frozen["image"],
        acceptance=digest(receipt),
        harness="claude-code",
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        model=MODEL,
        thread=sid,
        thinking="disabled",
        request_limit=None,
    )
    save(run / "manifest.json", meta)
    save(trace / "player-tools.json", SPECS)
    try:
        with (
            TemporaryDirectory() as tmp,
            (trace / "actions.jsonl").open("x") as journal,
            ExitStack() as custody,
        ):
            client = Path(tmp)
            custody.callback(preserve_session, client, sid, trace)
            (client / "desk").mkdir()
            desk = BankDesk(run, journal)
            with (
                broker(desk) as (url, token),
                Gateway(
                    "host-command-transport"
                    if provider_command
                    else os.environ["ARK_API_KEY"],
                    run,
                    allowed=ALLOWED,
                    private_markers=PRIVATE,
                    model=MODEL,
                    url=URL,
                    timeout=300,
                    direct_response=True,
                    inspect_body=guard,
                ) as gateway,
            ):
                if provider_command:
                    gateway.opener = CommandTransport(provider_command)
                config = frozen_mcp(
                    client, url, token, specs=SPECS, recover_errors=True
                )
                for t in range(1, 10):
                    desk.turn = t
                    prompt = edition.advance(run, t)
                    verify_mount(run, t)
                    (trace / f"prompt-{t}.txt").write_text(prompt)
                    first = gateway.count + 1
                    run_claude(
                        run,
                        t,
                        gateway,
                        sid,
                        prompt,
                        client,
                        config=config,
                        context=CONTEXT,
                        allowed=ALLOWED,
                        first_session=t == 1,
                        max_output_tokens=8192,
                    )
                    rows = [
                        json.loads(l)
                        for l in (trace / f"turn-{t}.jsonl").read_text().splitlines()
                    ]
                    ends = [x for x in rows if x.get("type") == "result"]
                    if (
                        len(ends) != 1
                        or ends[0]["session_id"] != sid
                        or ends[0].get("is_error")
                    ):
                        raise RuntimeError("Session continuity interrupted.")
                    (trace / f"answer-{t}.txt").write_text(ends[0].get("result", ""))
                    edition.seal(run, t)
                    meta["turns"].append(
                        dict(
                            turn=t,
                            session=sid,
                            first_request=first,
                            last_request=gateway.count,
                            last_action=desk.seq,
                        )
                    )
                    save(run / "manifest.json", meta)
                    print(
                        f"Sealed desk {t}: {gateway.count} requests and {desk.seq} business calls",
                        flush=True,
                    )
        save(run / "grade.json", grade(run))
        meta["status"] = "complete"
        save(run / "manifest.json", meta)
    except BaseException:
        meta["status"] = "interrupted"
        save(run / "manifest.json", meta)
        raise


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("accept", "live", "grade"))
    p.add_argument("run", type=Path)
    p.add_argument("--receipt", type=Path)
    p.add_argument("--provider-command", nargs=argparse.REMAINDER)
    a = p.parse_args()
    r = a.run.resolve()
    if a.mode == "accept":
        from .accept import controls

        controls(r)
    elif a.mode == "live":
        if not a.receipt:
            p.error("supply the accepted release receipt")
        execute(r, a.receipt, a.provider_command)
    else:
        print(json.dumps({k: v for k, v in grade(r).items() if k != "atoms"}, indent=2))


if __name__ == "__main__":
    main()
