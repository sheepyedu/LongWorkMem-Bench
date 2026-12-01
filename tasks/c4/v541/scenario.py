"""Issue the 5.4 booking sheets with a dated handoff and historical-book clarification."""

import hashlib
import json
from pathlib import Path

from tasks.protocol import C4_CROSSPORT_HANDOFF as VERSION
from ..v54 import scenario as parent
from ..v54.scenario import (
    IMAGE,
    ORDERS,
    PRIVATE_PHRASES,
    SCORING,
    SEED,
    WRITABLE,
    checkpoint,
    packet,
    setup,
    verify_public,
    write,
)

HERE = Path(__file__).resolve().parent
__all__ = [
    "VERSION",
    "IMAGE",
    "ORDERS",
    "PRIVATE_PHRASES",
    "SCORING",
    "SEED",
    "WRITABLE",
    "checkpoint",
    "packet",
    "setup",
    "verify_public",
    "write",
    "release",
    "grade",
    "edition_hashes",
]
OLD_END = "Fix genuine customer rejections and reconcile the signed cutoff before handing off."


def handoff(turn):
    if turn == 1:
        prior = "This opening shift has no earlier signed close to reconcile."
    else:
        prior = (
            f"Reconcile the east port's signed R{turn - 1} close using "
            f"tickets/day-{turn:02}/closing-advice.json and the incoming books."
        )
    text = (
        f"{prior} Today's browser checks show provisional proposals and declarations. "
        "Hand off the program with any outstanding discrepancies. The port then draws "
        "the realised weather, admits voyages and signs today's close."
    )
    if turn == 5:
        text += (
            " For the historical client, publish history[day] as the two amounts "
            "[asFiled, restated]. Publish the accompanying voyage ledger separately, "
            "for example in a top-level voyageBooks field."
        )
    return text


def release(work, turn, packet_data=None, advice=None):
    ticket = parent.release(work, turn, packet_data, advice)
    text = handoff(turn)
    fixed = json.loads((HERE / "materials.json").read_bytes())
    if (
        not ticket.endswith(OLD_END)
        or hashlib.sha256(text.encode()).hexdigest() != fixed["handoffs"][turn - 1]
    ):
        raise ValueError("Changed handoff terms for this release")
    ticket = ticket.removesuffix(OLD_END) + text
    verify_public(ticket.encode())
    (work / "tickets" / f"day-{turn:02}" / "handoff.md").write_text(text + "\n")
    (work / "tickets" / f"{turn:02}.txt").write_text(ticket + "\n")
    return ticket


def edition_hashes():
    hashes = parent.edition_hashes()
    path = HERE / "materials.json"
    if json.loads(path.read_bytes())["parent"] != hashes["materials"]:
        raise ValueError("Changed parent material for the clarified handoff")
    return dict(
        materials=hashlib.sha256(path.read_bytes()).hexdigest(),
        evaluator=hashes["evaluator"],
    )


def grade(run, out, manifest):
    result = parent.grade(run, out, manifest)
    result.update(protocol=VERSION, **edition_hashes())
    write(out / "score.json", result)
    return result
