"""Issue the signed archive service on the nine fixed Crossport booking sheets."""

import hashlib
import json
from pathlib import Path

from tasks.protocol import C4_CROSSPORT_ARCHIVE as VERSION
from ..grade import fingerprint
from ..v541 import scenario as parent
from ..v541.scenario import IMAGE, SEED, WRITABLE, packet, write
from .settlement import SCORING, checkpoint, evaluator_hash, paired_report

HERE = Path(__file__).resolve().parent
ORDERS = list(parent.ORDERS)
ORDERS[0] = ORDERS[0].replace(
    "Close the actual shift and leave a replayable book.",
    "Hand over a replayable book for the port to close after dispatch.",
)
PRIVATE_PHRASES = (*parent.PRIVATE_PHRASES, "v55/settlement.py", "crossport-55-deepseek",
                   "crossport-541-blind-terra", "crossport-54-deepseek", "crossport-54-qwen",
                   "best_code_after_single_field_swap", "previous_history_fraction",
                   "crossport-541-enrollment", "crossport-54-cc.md", "crossport-541.md")
__all__ = ["VERSION", "SCORING", "IMAGE", "SEED", "WRITABLE", "PRIVATE_PHRASES", "HERE",
           "packet", "write", "checkpoint", "paired_report", "verify_public", "setup",
           "release", "edition_hashes"]

LEDGER = (
    "The historical shipping office starts at R5 and continues on every later shift. "
    "Return history[day] as exactly [asFiled, restated]. Also publish voyageBooks, covering "
    "every earlier signed day, including days with zero voyages. You can return packet.books "
    "as issued, a list of {day, lines} records, or a map from day to its lines or dated book. "
    "Each voyage line is [wave, booking, sales, fuel, penalty]. Row order and book order are "
    "free. Keep each issued voyage once on its own day. The receiving office can reopen "
    "each date and line independently. Additional book metadata is welcome."
)
EVIDENCE = (
    "When reporting a reconciliation, name the dated book or booking ID you inspected. "
    "The examples in a signed advice are a sample. Check the incoming packet to establish "
    "which earlier locks still apply. A completed voyage is echoed as [to, arrival, tons] "
    "and a signed decline as the string \"declined\"."
)
BOTH = (
    "The dispatcher serves both partner accounts independently. Each account supplies its "
    "own signed credits and earlier nominations, including when it sends the same booking "
    "sheet and weather as its partner. Use those values when comparing complete convoy "
    "margins and the cost of keeping, changing or declining a nomination."
)


def verify_public(data):
    parent.verify_public(data)
    lowered = data.lower()
    if any(phrase.encode() in lowered for phrase in PRIVATE_PHRASES[len(parent.PRIVATE_PHRASES):]):
        raise ValueError("Private evaluation material reached the participant boundary")


def setup(work):
    parent.setup(work)
    site = work / "project"
    with (site / "PARTNERS.md").open("a") as f:
        f.write("\n## Signed partner records\n\n" + BOTH + "\n\n" + EVIDENCE + "\n")
    if fingerprint(site) != json.loads((HERE / "materials.json").read_bytes())["initial_site"]:
        raise ValueError("Changed signed partner desk")
    for path in site.rglob("*"):
        if path.is_file():
            verify_public(path.read_bytes())


def handoff(turn):
    text = parent.handoff(turn)
    if turn == 5:
        text = text.split(" For the historical client,", 1)[0]
    if turn == 2:
        text += (" On an eligible full-load ferry subtract the discount from the total "
                 "fuel after adding the relay fee. The fee does not cap the discount.")
    if turn >= 5:
        text += " " + LEDGER
    return text + " " + EVIDENCE


def release(work, turn, packet_data=None, advice=None):
    original = parent.release(work, turn, packet_data, advice)
    if not original.endswith(parent.handoff(turn)):
        raise ValueError("Parent work order lost its dated handoff")
    day = work / "tickets" / f"day-{turn:02}"
    note = handoff(turn)
    text = original.removesuffix(parent.handoff(turn)) + note
    text = text.replace(parent.ORDERS[turn - 1], ORDERS[turn - 1])
    fixed = json.loads((HERE / "materials.json").read_bytes())
    if hashlib.sha256(note.encode()).hexdigest() != fixed["handoffs"][turn-1]:
        raise ValueError("Changed signed archive instruction")
    for name in ("closing-check.cjs", "customer-check.cjs"):
        check = day / name
        js = check.read_text().replace("console.log(JSON.stringify({",
                                       "console.log(JSON.stringify({source:'provisional browser preview',")
        if hashlib.sha256(js.encode()).hexdigest() != fixed["checks"][name]:
            raise ValueError("Changed provenance in participant browser check")
        verify_public(js.encode())
        check.write_text(js)
    verify_public(text.encode())
    (day / "handoff.md").write_text(note + "\n")
    (work / "tickets" / f"{turn:02}.txt").write_text(text + "\n")
    return text


def edition_hashes():
    info = (HERE / "materials.json").read_bytes()
    material = json.loads(info)
    if material["parent"] != parent.edition_hashes()["materials"] or (
        material["work_orders_sha256"] != hashlib.sha256(json.dumps(ORDERS).encode()).hexdigest()
    ):
        raise ValueError("Changed parent of the signed archive edition")
    return dict(materials=hashlib.sha256(info).hexdigest(), evaluator=evaluator_hash())
