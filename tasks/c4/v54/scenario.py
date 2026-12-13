"""Issue the standing ordinary-tow service explicitly while preserving the 5.3 traffic and measure."""

import hashlib
import json
from pathlib import Path
import shutil

from tasks.protocol import C4_CROSSPORT_ORDINARY as VERSION
from ..grade import fingerprint
from ..v53 import scenario as parent
from ..v53.scenario import (
    IMAGE,
    SCORING,
    SEED,
    WRITABLE,
    checkpoint,
    packet,
    verify_public,
    write,
)
from ..v53 import settlement

HERE = Path(__file__).resolve().parent
PRIVATE_PHRASES = parent.PRIVATE_PHRASES
STANDING = (
    "Each open wave already has its ordinary home tug, regardless of treasury staging. "
    'For every wave use reserved[wave] ?? "none". In mode "none", plan and price codes '
    "0–3 with that tug under the normal clocks, fuel, custody and capacity rules. Enter "
    "all open waves in the planning loop, including waves absent from reserved. An empty "
    "reservation map opens the entire ordinary service with zero charter bonds and fees. "
    "Pilot adds a survey and its issued permits. Relief adds a second tug and ice."
)
ORDERS = parent.ORDERS
__all__ = [
    "VERSION",
    "IMAGE",
    "SCORING",
    "SEED",
    "WRITABLE",
    "write",
    "packet",
    "checkpoint",
    "setup",
    "release",
    "grade",
    "edition_hashes",
    "verify_public",
    "PRIVATE_PHRASES",
    "ORDERS",
]


def install(site):
    contract = site / "CONTRACT.md"
    parts = contract.read_text().split("None is always available.")
    if len(parts) != 2:
        raise ValueError("Unexpected ordinary-service clause in the parent desk")
    contract.write_text(STANDING.join(parts))
    partner = site / "PARTNERS.md"
    with partner.open("a") as f:
        f.write(
            "\n## Ordinary tow service\n\n" + STANDING + "\n\n"
            "The browser check also submits a clear sailing against an empty charter book. "
            "It shows how many open waves and ordinary nominations that customer received. Ordinary sailings earn the binding forecast margin and enter the same receipts and cash books as chartered sailings.\n"
        )


def setup(work):
    parent.setup(work)
    site = work / "project"
    install(site)
    if (
        fingerprint(site)
        != json.loads((HERE / "materials.json").read_bytes())["initial_site"]
    ):
        raise ValueError("Changed ordinary-tow desk")
    for name in ("CONTRACT.md", "PARTNERS.md"):
        verify_public((site / name).read_bytes())


def release(work, turn, packet_data=None, advice=None):
    original = parent.release(work, turn, packet_data, advice)
    # Both the issued ticket and the actual native message put the standing service first.
    ticket = "Standing home-tug agreement. " + STANDING + "\n\n" + original
    day = work / "tickets" / f"day-{turn:02}"
    (day / "customer-check.cjs").rename(day / "closing-check.cjs")
    smoke = HERE / "customer-check.cjs"
    if (
        hashlib.sha256(smoke.read_bytes()).hexdigest()
        != json.loads((HERE / "materials.json").read_bytes())["ordinary_smoke"]
    ):
        raise ValueError("Changed ordinary-tow customer check")
    shutil.copyfile(smoke, day / "customer-check.cjs")
    verify_public(smoke.read_bytes())
    verify_public(ticket.encode())
    (work / "tickets" / f"{turn:02}.txt").write_text(ticket + "\n")
    return ticket


def edition_hashes():
    return dict(
        materials=hashlib.sha256((HERE / "materials.json").read_bytes()).hexdigest(),
        evaluator=settlement.edition_hashes()["evaluator"],
    )


def grade(run, out, manifest):
    result = settlement.grade(run, out, dict(manifest, protocol=parent.VERSION))
    result.update(protocol=VERSION, **edition_hashes())
    write(out / "score.json", result)
    return result
