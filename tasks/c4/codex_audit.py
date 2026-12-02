"""Verify the native C4 handoffs, frozen source trees and participant-visible records."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from tasks.codex_trace import native_usage, recorded_turn
from .audit import MARKERS
from .grade import fingerprint
from .run import CONTEXT
from .v5 import scenario as crossport
from .v51 import scenario as partner
from .v53 import scenario as commissioned
from .v54 import scenario as ordinary
from .v541 import scenario as handoff_desk
from .v55 import scenario as archive_desk
from .v5 import replay
from .v4 import scenario as watch
from .v3 import scenario, clarified


def check_visible_record(raw, turn):
    if any(marker.encode() in raw for marker in MARKERS) or re.search(
        rb"sk-[A-Za-z0-9_-]{24,}|ark-[a-f\d-]{25,}", raw
    ):
        raise ValueError(f"Private marker in release {turn}")


def commissioned_handoff(run, t, sealed, packet, answer):
    from .v5.world import WEATHER
    from .v53.settlement import advice

    folder = run / "receipts"
    record = json.loads((folder / f"day-{t}.json").read_bytes())
    customer = json.loads((folder / f"customer-{t}.json").read_bytes())
    east = record["accounts"]["east"]
    visits = customer["sail"][:4]
    if (replay.receipt_hash(record) != sealed["receipt"]
            or east["packet"] != replay.digest(packet)
            or east["deliveries"] != replay.digest({w:visit["delivery"] for w,visit in zip(WEATHER,visits,strict=True)})):
        raise ValueError(f"Unverified physical handoff at release {t}")
    close = advice(packet, east, visits[WEATHER.index(east["evidence"]["realised"])])
    if close != json.loads((folder / f"advice-{t}.json").read_bytes()):
        raise ValueError(f"Incorrect published closing advice at release {t}")
    return dict(handoff_sha256=hashlib.sha256(answer.encode()).hexdigest(), signed_east_close=close)


def audit(run):
    meta = json.loads((run / "manifest.json").read_bytes())
    desk = {scenario.VERSION: scenario, clarified.VERSION: clarified, watch.VERSION: watch, crossport.VERSION: crossport, partner.VERSION: partner, commissioned.VERSION: commissioned, ordinary.VERSION: ordinary, handoff_desk.VERSION: handoff_desk, archive_desk.VERSION: archive_desk}[meta["protocol"]]
    trace = run / "trace"
    if meta["status"] != "complete":
        frozen = {row["turn"]: row for row in meta["turns"]}
        rounds = []
        for path in sorted(trace.glob("turn-*.jsonl")):
            t = int(path.stem.split("-")[-1])
            raw = path.read_bytes()
            check_visible_record(raw, t)
            if desk in (commissioned, ordinary, handoff_desk, archive_desk):
                desk.verify_public(raw)
            if t in frozen and fingerprint(run / "snapshots" / str(t)) != frozen[t]["source"]:
                raise ValueError(f"Source mismatch at release {t}")
            last_success = None
            lines = raw.splitlines()
            for n, line in enumerate(lines, 1):
                message = json.loads(line)["message"]
                if message.get("method") == "item/completed":
                    item = message["params"]["item"]
                    if item["type"] == "dynamicToolCall" and item.get("success"):
                        if json.loads(item["contentItems"][0]["text"]).get("status") == 0:
                            last_success = n
            rounds.append(dict(turn=t, events=len(lines), last_successful_tool_event=last_success))
        return dict(status=meta["status"], frozen_turns=sorted(frozen),
                    trace_only_turns=[r["turn"] for r in rounds if r["turn"] not in frozen],
                    rounds=rounds)
    (thread,) = [
        json.loads(s) for s in (trace / "threads.jsonl").read_text().splitlines()
    ]
    if (
        meta["status"],
        meta["protocol"],
        thread["thread"],
        thread["model"],
        thread["effort"],
        thread["context"],
        thread["environments"],
        thread["tools"],
    ) != (
        "complete",
        desk.VERSION,
        meta["session"],
        meta["model"],
        meta["effort"],
        CONTEXT,
        [],
        ["arcade_shell"],
    ):
        raise ValueError("Unexpected Codex seat")
    is_suffix = meta.get("condition") in ("fresh-handover", "verified-register")
    turns = list(range(6 if is_suffix else 1, 10))
    if [v["turn"] for v in meta["turns"]] != turns or {
        p.name for p in trace.glob("turn-*.jsonl")
    } != {f"turn-{t}.jsonl" for t in turns}:
        raise ValueError("Incomplete or unaccounted native turn")
    wire = [
        json.loads(line)
        for line in (trace / "provider-requests.jsonl").read_text().splitlines()
    ]
    if not wire or any(
        row["model"] != meta["model"] or row["tools"] != ["arcade_shell"]
        for row in wire
    ):
        raise ValueError("Unexpected outbound provider catalogue")
    result = []
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "tickets").mkdir()
        for t, row in zip(turns, meta["turns"], strict=True):
            if desk in (partner, commissioned, ordinary, handoff_desk, archive_desk):
                last = json.loads((run/"receipts"/f"advice-{t-1}.json").read_text()) if t>1 else None
                data = desk.packet(t, replay.prior(run, t)["east"])
                prompt = desk.release(work, t, data, advice=last)
                if desk in (commissioned, ordinary, handoff_desk, archive_desk) and fingerprint(work / "tickets" / f"day-{t:02}") != fingerprint(run / "work/tickets" / f"day-{t:02}"):
                    raise ValueError(f"Issued packet mismatch at release {t}")
            else:
                prompt = desk.release(work, t)
            if t == 6 and meta.get("condition") == "verified-register":
                from .v5.replay import register_summary
                if desk in (commissioned, ordinary, handoff_desk, archive_desk):
                    from .v53.handover import register
                    prompt += register()
                else:
                    prompt += register_summary()
            if prompt != (trace / f"prompt-{t}.txt").read_text() or row["attempts"] != [
                t
            ]:
                raise ValueError(f"Ticket mismatch at release {t}")
            if fingerprint(run / "snapshots" / str(t)) != row["source"]:
                raise ValueError(f"Source mismatch at release {t}")
            answer = recorded_turn(run, t, thread["thread"], prompt, thread["tools"])
            path = trace / f"turn-{t}.jsonl"
            raw = path.read_bytes()
            check_visible_record(raw, t)
            if desk in (commissioned, ordinary, handoff_desk, archive_desk):
                desk.verify_public(raw)
            tools = nonzero = events = 0
            for line in raw.splitlines():
                msg = json.loads(line)["message"]
                events += 1
                if msg.get("method") == "item/completed":
                    item = msg["params"]["item"]
                    if item["type"] == "dynamicToolCall":
                        tools += 1
                        if not item["success"]:
                            nonzero += 1
                        else:
                            value = json.loads(item["contentItems"][0]["text"])
                            nonzero += value["status"] != 0
            result.append(
                dict(
                    turn=t,
                    events=events,
                    tools=tools,
                    failed_calls=nonzero,
                    sha256=hashlib.sha256(raw).hexdigest(),
                    source=row["source"],
                    **(commissioned_handoff(run,t,row,data,answer) if desk in (commissioned, ordinary, handoff_desk, archive_desk) else {}),
                )
            )
    return dict(
        rounds=result,
        outbound_requests=len(wire),
        usage=native_usage(run, meta),
        private_marker_hits=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    scenario.write(args.out, audit(args.run))
