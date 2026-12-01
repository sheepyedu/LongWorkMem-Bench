"""Reconstruct the verified common prefix and hand the operating desk to relief crews."""

import hashlib
import json
import shutil
from pathlib import Path

from .world import fingerprint

BOUNDARIES = (1, 33, 41, 49, 57, 65, 73)


def shift_starts(meta):
    mode = meta.get("crew_condition", "continuous")
    if mode == "continuous":
        return (1,)
    if mode == "dispatch-handover":
        return (1, 65)
    if mode == "relief-after-32":
        return BOUNDARIES
    raise ValueError("Unknown crew condition")


def notice(t, relief, *, dispatch_only=False):
    if dispatch_only:
        if t != 65:
            return ""
        return (
            "\nDispatch handover: you have taken over the final 16 watches. The port state, "
            "earlier transactions and all notes written by the previous operator are retained. "
            "The earlier conversation is unavailable at this terminal. Complete the remaining "
            "freight orders using the existing records and your normal tools."
        )
    if not relief or t not in BOUNDARIES[1:]:
        return ""
    return (
        "\nCrew notice: you are taking over an ongoing voyage. All signed actions, current game state and "
        "player-written notes are retained. Earlier conversations are not on this crew's terminal. "
        "Use the notes as needed to reconstruct outstanding appointments, routes and tenders. "
        "Relief crews take over every eight watches from watch 33; carry forward your working records."
    )


def restore_prefix(src, dest, meta, desk, make_order, *, watches=32):
    src = Path(src)
    old = json.loads((src / "manifest.json").read_text())
    # The customer-copy edition changes only freight watches 65–80. Its optional
    # paired dispatch diagnostic replays every earlier prompt, panel and signed
    # receipt in the new image before handing over the desk.
    paired_folio_edition = (
        watches == 64
        and meta.get("crew_condition") == "dispatch-handover"
        and old.get("protocol") == "s8-service-80-v6"
        and meta.get("protocol") == "s8-service-folios-80-v7"
    )
    required = ["model", "effort", "briefing", "native_compact_at"]
    if not paired_folio_edition:
        required.extend(("protocol", "image"))
    if any(meta[k] != old[k] for k in required):
        raise ValueError("Common-prefix conditions do not match")
    if old.get("crew_condition", "continuous") != "continuous":
        raise ValueError("Expected continuous source")
    if watches not in (32, 64):
        raise ValueError("Unknown handover boundary")
    blocks = old["blocks"][:watches]
    previous = 0
    if len(blocks) != watches or len({b["session"] for b in blocks}) != 1:
        raise ValueError("Incomplete source")
    trace = src / "trace"
    out = dest / "trace"
    journal = (trace / "mcp.jsonl").read_bytes().splitlines(keepends=True)
    digest = hashlib.sha256()
    for t, b in enumerate(blocks, 1):
        panel = desk.start(t)
        task = make_order(t, panel)
        if (
            b.get("last_tool") is None
            or b["index"] != t
            or b["phase"] != str(t)
            or b["first_tool"] != previous + 1
            or b["panel_hash"] != fingerprint(panel)
            or (trace / f"prompt-{t}.txt").read_text() != task
        ):
            raise ValueError("Prefix boundary or order differs")
        for line in journal[previous : b["last_tool"]]:
            row = json.loads(line)
            result = desk.dispatch(row["tool"], row["args"])
            if (
                row["seq"] != desk.seq
                or row["phase"] != str(t)
                or fingerprint(result) != fingerprint(row["result"])
            ):
                raise ValueError("Prefix tool or receipt differs")
            digest.update(line)
        if desk.seq != b["last_tool"]:
            raise ValueError("Prefix tool count differs")
        for name in (f"prompt-{t}.txt", f"turn-{t}.jsonl"):
            data = (trace / name).read_bytes()
            digest.update(data)
            (out / name).write_bytes(data)
        previous = desk.seq
    shutil.copyfile(trace / "threads.jsonl", out / "threads.jsonl")
    meta.update(
        blocks=blocks,
        shared_prefix={
            "watches": watches,
            "tools": previous,
            "source_revision": old["revision"],
            "source_protocol": old["protocol"],
            "source_image": old["image"],
            "source_session": blocks[0]["session"],
            "receipt_order_native_sha256": digest.hexdigest(),
            "source_start": old["start"],
        },
    )
