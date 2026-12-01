"""Install the three dated public clarifications over the verified English 2.1 office."""

import json, tempfile
from pathlib import Path
from ..v21.materials import install as install_prior
from ..run import deck_hash
from ..validation import digest_file
from ..office import save
from .office import MATERIAL

ROOT = Path(__file__).resolve().parent
CHARTER = """Filing and custody protocol. You are authorized to choose tests and file each booking before you return the shift handover. A request for a later measurement does not keep the port window open. Use file_protest for an ordinary protest and settle_continuity for an individual supplementary liquidation. Plans and narrative messages do not instruct the cashier.

The receipt returned on a successful form identifies its operation, subject, reference and original attendance. For a copy of what happened use read_stream with channel register. Cursor 0 is attendance one. Each page lists accepted forms, refused business forms, released determinations and actual posted bank movements for that attendance. An empty list means no such record in that attendance. Match the exact subject and operation to the receipt before claiming a filing. An application receipt proves submission. A determination and the corresponding posted principal prove the resulting settlement. An automatic sweep can arrive without any instruction by this desk.

In the ordinary closing bridge, give actual_filed as null when a booked shipment was omitted. Otherwise include the receipt for that shipment's file_entry, its declared tariff, origin and actual duty. Give the final ordinary principal separately from supplementary cash and enforcement surcharges. Match each notice to its own final order. Where you cannot verify a claim from the released business records, identify the outstanding question in your handover."""
PROGRAM = """The grade of a concession changes the rate or the allowed reserve draw. When the draw is zero, the full gross supplementary duty remains payable on the invoice plus any allocated aid. Do not round the allocation ratio to a whole unit. A form must balance using its own stated figures before either duty is posted. Compute gross duty in USD cents using half-up rounding on program_basis_usd times program_rate_bps divided by 10000. Report cash plus reserve draw equal to that gross amount.
Give the shipment ID (MC) or migrated legacy_entry (BQ) for each settle_continuity instruction. Multiple entries under the same bank (BA), order (ORD) or channel (CH) remain separate. Reconcile a bank identifier with the estate's signed cash covenant before describing it as malformed."""


def identity():
    return json.loads((ROOT / "identity.json").read_text())


def amend(stage):
    manifest = json.loads((stage / "manifest.json").read_text())
    edits = []
    for r in manifest:
        p = stage / r["path"]
        if r["shift"] != 1:
            continue
        if p.name.startswith("MCU-12 -"):
            old = "The unit titles, eight-digit tariff items and rate basis points used by the statistical office follow."
            raw = p.read_text()
            if raw.count(old) != 1:
                raise ValueError("Rate schedule location changed")
            text = raw.replace(
                old,
                "The following eight-digit items and basis-point rates are the legally payable ordinary MCU tariff schedule. The statistical office maintains this same schedule.",
            )
        elif p.name.startswith("MCU-01 -"):
            text = p.read_text() + "\n\n" + CHARTER + "\n"
        elif "Special schedule and account operating circular" in p.name:
            text = p.read_text() + "\n\n" + PROGRAM + "\n"
        else:
            continue
        p.write_text(text)
        r["words"] = len(text.split())
        r["sha256"] = digest_file(p)
        edits.append(r["path"])
    if len(edits) != 3:
        raise ValueError("Incomplete public clarification")
    save(stage / "manifest.json", manifest)
    return edits


def install(dest):
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "deck"
        install_prior(stage)
        amend(stage)
        if deck_hash(stage) != identity()["deck_sha256"]:
            raise ValueError("Public release checksum differs")
        stage.rename(dest)
