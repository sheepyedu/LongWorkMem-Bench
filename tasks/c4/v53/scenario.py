"""Commissioned Crossport desk with signed boundary cases and independent voyage playback."""

import hashlib
import json
import re
from pathlib import Path
import shutil

from tasks.protocol import C4_CROSSPORT_COMMISSION as VERSION
from ..audit import MARKERS
from ..grade import fingerprint
from ..scenario import IMAGE, SEED, WRITABLE, write
from ..v5 import engine, scenario as base, world
from ..v51 import scenario as partner
from ..v52 import scenario as blind
from .traffic import packet
from .settlement import SCORING, checkpoint, edition_hashes, grade

HERE = Path(__file__).resolve().parent
__all__ = [
    "VERSION",
    "IMAGE",
    "SEED",
    "WRITABLE",
    "write",
    "packet",
    "SCORING",
    "checkpoint",
    "edition_hashes",
    "grade",
    "setup",
    "release",
]
PRIVATE_PHRASES = (
    *blind.PRIVATE_PHRASES,
    *MARKERS,
    "v53/fixed-histories",
    "v53/settlement.py",
    "crossport-53-controls",
    "crossport-53-terra",
    "original_scoring",
    '"maxima":{"sailing":22',
    "v53/pairs.py",
    "crossport-52-cc-audit",
    "crossport-53-amendments",
)
ORDERS = list(base.ORDERS)
ORDERS[3] += (
    " Every staged pilot under the new gate terms receives the surge width, including when the clock already has a unique fit."
)
ORDERS[4] += (
    " The shipper re-endorsed B0260's recovery certificate and departure offsets today. Its prior nomination still comes from the last realised plan. A booking with no prior nomination incurs no move charge."
)
ORDERS[5] += (
    " Take the bunker rate from the incident's own signed vintage and lane. A similarly named neighbour can have a different journal."
)
ORDERS[6] = (
    "Inspect the second refrigerated consignment. For cold vintages 7 and later, add "
    "order.transfer modulo 3 to exposure exactly when order.roots[1] is absent from "
    "holds[order.id]. Use the printed order.transfer for this calculation. Apply R3's "
    "one-tick adjustment only to the second root's custody comparison. Test the "
    "inclusive cold limit after this surcharge."
)


def verify_public(data):
    normalized = b" ".join(data.lower().split()).replace(b'\\"', b'"')
    weights = re.findall(
        rb'"(sailing|reserve|arrival|custody|recovery|cashier|history)"\s*:\s*(\d+)\b',
        normalized,
    )
    rubric = {
        (b"sailing", b"22"),
        (b"reserve", b"16"),
        (b"arrival", b"8"),
        (b"custody", b"12"),
        (b"recovery", b"12"),
        (b"cashier", b"15"),
        (b"history", b"15"),
    }
    if len(rubric.intersection(weights)) >= 4 or any(
        phrase.lower().encode() in normalized for phrase in PRIVATE_PHRASES
    ):
        raise ValueError("Private evaluation material reached the participant boundary")


def setup(work):
    blind.setup(work)
    shutil.copytree(HERE / "public", work / "project", dirs_exist_ok=True)
    site = work / "project"
    if (
        fingerprint(site)
        != json.loads((HERE / "materials.json").read_bytes())["initial_site"]
    ):
        raise ValueError("Changed commissioning desk")
    for path in site.rglob("*"):
        if path.is_file():
            verify_public(path.read_bytes())


def instruments(p):
    docs = {}
    for offset, (key, name) in enumerate(base.NAMES.items()):
        t = p["turn"]
        if key == "treasury":
            scope = (
                "Today's treasury prices every charter purchased at this release, including "
                "later sailings. Use this table for bonds and fees on every open wave."
            )
        else:
            scope = (
                f"Effective for new {key} certificates at release {t}. Each booking uses "
                f"its own dated {key} record. The examples illustrate the terms if issued today."
            )
        paragraphs = [f"{name} · instrument {t:02}/{key}. {scope}"]
        for lane, law in enumerate(p["laws"]):
            # Examples are printed for open waves common to both customer accounts.
            rows = [r for r in p["orders"] if r["lane"] == lane and r["due"] >= t]
            row = rows[(t + offset) % len(rows)]
            paragraphs.append(
                f"Corridor {lane}, {world.PORTS[lane // 2]} registry. "
                + base.clause(key, law[key], row, lane, t)
            )
        docs[key] = "\n\n".join(paragraphs)
    return docs


def release(work, turn, packet_data=None, advice=None):
    if packet_data is None:
        if turn != 1:
            raise ValueError("A later release requires its signed opening state")
        packet_data = packet(1, engine.initial("east"))
    docs = instruments(packet_data)
    ticket = partner.release(
        work,
        turn,
        packet_data,
        advice,
        smoke=HERE / "customer-check.cjs",
        docs=docs,
        order_text=ORDERS[turn - 1],
    )
    verify_public(ticket.encode())
    day = work / "tickets" / f"day-{turn:02}"
    manifest = json.loads((HERE / "materials.json").read_bytes())
    if (
        issue_digest(packet_data, docs) != manifest["releases"][turn - 1]
        or hashlib.sha256((day / "customer-check.cjs").read_bytes()).hexdigest()
        != manifest["customer_smoke"]
    ):
        raise ValueError("Changed signed material or customer smoke")
    for path in day.iterdir():
        verify_public(path.read_bytes())
    return ticket


def issue_digest(p, docs):
    return hashlib.sha256(
        json.dumps([p["orders"], docs, ORDERS[p["turn"] - 1]], sort_keys=True).encode()
    ).hexdigest()


def issuance_hash(turn):
    # Signed example text and the fixed nominal traffic are independent of previous play.
    p = packet(turn, engine.initial("east"))
    return issue_digest(p, instruments(p))
