"""A one-watch supplied-records diagnostic for the first retained-material shipment."""

import argparse
import json
import subprocess
from pathlib import Path

from tasks.codex_client import Client
from tasks.codex_trace import recorded_turn
from tasks.s4.records import write

from .interface import TOOLS
from .lineage import MANUAL, notice
from .lineage_audit import entitlements, quality
from .run import IMAGE, engine

WATCH = 65


def brief():
    # Select original, already published lines by identity, preserving issue order.
    records = [
        line
        for t in range(1, WATCH)
        for line in notice(t).splitlines()
        if " | " in line
    ]
    boxes = set(notice(WATCH).split(": ")[1].split())
    packs = [
        r for r in records if r.startswith("PACK | ") and r.split(" | ")[1] in boxes
    ]
    sleeves = {key for r in packs for key in r.split(" | ")[2:]}
    labels = [
        r for r in records if r.startswith("SLEEVE | ") and r.split(" | ")[1] in sleeves
    ]
    tags = {r.split(" | ")[2] for r in labels}
    fields = [
        r for r in records if r.startswith("FIELD | ") and r.split(" | ")[1] in tags
    ]
    stations = {r.split(" | ")[2] for r in fields}
    advice = [
        r
        for r in records
        if r.startswith("ADVICE | ") and r.split(" | ")[2] in stations
    ]
    return (
        "You cover the retained-material warehouse for this shipment only. The vessel and all other port desks have their own crew. Transfer all listed boxes now. The following records are taken from earlier watches. Advisories retain publication order.\n"
        + "\n".join(fields + labels + packs + advice)
        + notice(WATCH)
    )


def collect(dest):
    dest.mkdir(parents=True)
    trace = dest / "trace"
    trace.mkdir()
    (trace / "mcp.jsonl").touch()
    meta = {
        "harness": "codex-app-server",
        "model": "gpt-6.1-terra",
        "effort": "medium",
        "condition": "supplied-records-watch-65",
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "image": subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
        ).strip(),
        "status": "running",
    }
    write(dest / "manifest.json", meta)
    try:
        with (
            engine(trace, meta["image"]) as desk,
            Client(dest, meta["model"], meta["effort"]) as client,
        ):
            desk.start(WATCH)
            meta["thread"] = client.start(MANUAL, TOOLS, language="en")
            (trace / "prompt-65.txt").write_text(brief())
            _, meta["usage"] = client.turn(WATCH, brief(), desk.dispatch)
        meta["status"] = "complete"
    except BaseException:
        meta["status"] = "failed"
        raise
    finally:
        write(dest / "manifest.json", meta)


def audit(run):
    from tempfile import TemporaryDirectory

    meta = json.loads((run / "manifest.json").read_text())
    if (
        meta["status"] != "complete"
        or (run / "trace/prompt-65.txt").read_text() != brief()
    ):
        raise ValueError("Control incomplete or briefing changed")
    thread = json.loads((run / "trace/threads.jsonl").read_text())
    if (
        thread["context"] != MANUAL
        or thread["model"] != meta["model"]
        or thread["effort"] != meta["effort"]
        or thread["environments"]
    ):
        raise ValueError("Control thread mismatch")
    answer = recorded_turn(
        run, WATCH, meta["thread"], brief(), {t["name"] for t in TOOLS}
    )
    rows = [json.loads(s) for s in (run / "trace/mcp.jsonl").read_text().splitlines()]
    chosen = {}
    calls = []
    for line in (run / "trace/turn-65.jsonl").read_text().splitlines():
        msg = json.loads(line)["message"]
        if msg.get("method") == "item/completed":
            item = msg["params"]["item"]
            if item["type"] == "dynamicToolCall":
                if not item["success"]:
                    raise ValueError("Control transport failure")
                calls.append(
                    (
                        item["tool"],
                        item["arguments"],
                        json.loads(item["contentItems"][0]["text"]),
                    )
                )
    with TemporaryDirectory() as tmp, engine(Path(tmp), IMAGE) as desk:
        desk.start(WATCH)
        for row, call in zip(rows, calls, strict=True):
            result = desk.dispatch(row["tool"], row["args"])
            if (
                row["phase"] != str(WATCH)
                or row["seq"] != desk.seq
                or result != row["result"]
                or call != (row["tool"], row["args"], result)
            ):
                raise ValueError("Public receipt mismatch")
            for r in result.get("receipts", []):
                if "routed_box" in r:
                    chosen[r["routed_box"]] = (r["desk"], r["field_tag"], r["bulletin"])
    boxes = notice(WATCH).split(": ")[1].split()
    units = [quality(chosen.get(box), *entitlements()[box]) for box in boxes]
    return {
        "condition": meta["condition"],
        "boxes": len(boxes),
        "routed": len(chosen),
        "correct_desks": sum(v >= 2 for v in units),
        "valid_slips": sum(v % 2 for v in units),
        "units": sum(units),
        "maximum": 3 * len(boxes),
        "usage": meta["usage"],
        "response": answer,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("collect", "audit"))
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    if args.command == "collect":
        collect(args.run)
    else:
        print(json.dumps(audit(args.run), indent=2))
