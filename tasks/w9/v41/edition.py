"""Version 4.1: same compartments, additional restricted-cash instruments."""

from pathlib import Path
from hashlib import sha256
import json
from ..flow import save, digest
from ..v4 import office, run as original
from .funding import release

TOOLS = office.TOOLS
operate = office.operate
seal = office.seal


def init(run):
    office.init(run)
    p = run / "manifest.json"
    meta = json.loads(p.read_text())
    meta["edition"] = "northstar-restricted-en-4.1"
    save(p, meta)


def advance(run, t):
    p = office.advance(run, t, supplementary_release=release)
    extra = {
        1: "Read input/Restricted trust and warranty rider.md. Take charge of the six placements and three operating trusts.",
        2: "The signed supplier drafts are available. Treasury cannot transfer money between the designated trusts.",
        5: "The retained invoice annex and its custody advices now support the title review.",
        8: "The two bank bridges under the customs and clearing mandates are the final handover.",
    }
    return p + (" " + extra[t] if t in extra else "")


def fingerprint():
    root = Path(__file__).resolve().parents[2]
    paths = [
        "w9/v41/rider.md",
        "w1/claude.py",
        "w1/gateway.py",
        "s10/claude.py",
        "s4/tools.py",
    ]
    return sha256(
        (original.fingerprint() + "".join(digest(root / p) for p in paths)).encode()
    ).hexdigest()
