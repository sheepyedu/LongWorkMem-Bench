"""Crossport with the deployed single-movement port counter and actual customer advice."""

import hashlib
import json
from pathlib import Path
import shutil

from tasks.protocol import C4_CROSSPORT_PARTNER as VERSION
from ..v5 import scenario as base
from ..v5 import replay as frozen
from ..v5.world import WEATHER, packet
from ..scenario import IMAGE, SEED, WRITABLE, write

HERE = Path(__file__).resolve().parent
__all__ = [
    "HERE",
    "VERSION",
    "IMAGE",
    "SEED",
    "WRITABLE",
    "write",
    "setup",
    "release",
    "packet",
]
NOTICE = (
    "The original single-movement counter is installed at project/port/quotation.mjs with "
    "an archive writer (node project/register-day.cjs DAY). Use project/PARTNERS.md. "
    "It prices one proposed code under the original agreement. You own route selection, "
    "dated amendments, treasury staging, custody, recovery, cashier and old-book compatibility. "
    "Exercise your actual browser from the lobby before handoff. Node-only imports fail in deployment."
)


def setup(work):
    base.setup(work)
    shutil.copytree(HERE / "public", work / "project", dirs_exist_ok=True)


def release(work, turn, packet_data=None, advice=None, *, smoke=None, **ticket_options):
    ticket = base.release(work, turn, packet_data, **ticket_options)
    day = work / "tickets" / f"day-{turn:02}"
    shutil.copy(smoke or HERE / "customer-check.cjs", day)
    message = "This is the opening shift."
    if turn > 1:
        if advice is None:
            raise ValueError("Expected the preceding east customer advice")
        write(day / "closing-advice.json", advice)
        message = json.dumps(advice, separators=(",", ":"))
    prompt = (
        f"Crossport partner maintenance edition. {NOTICE}\n"
        f"Last signed customer advice: {message}\n\n{ticket}\n\n"
        f"Exercise arcade-browser tickets/day-{turn:02}/customer-check.cjs. "
        "Fix genuine customer rejections and reconcile the signed cutoff before handing off."
    )
    (work / "tickets" / f"{turn:02}.txt").write_text(prompt + "\n")
    return prompt


def edition_hashes():
    return dict(
        materials=hashlib.sha256((HERE / "materials.json").read_bytes()).hexdigest(),
        evaluator=frozen.edition_hashes()["evaluator"],
    )


def checkpoint(run, t, image, states, out):
    # Capture original customer submissions separately from the host's financial replay.
    calls = []

    def visit(tree, pinned, requests, shared):
        results = frozen.customer(tree, pinned, requests, shared)
        calls.append(results)
        return results

    result = frozen.checkpoint(run, t, image, states, out, visit=visit)
    customer = result["accounts"]["east"]
    realised = customer["evidence"]["realised"]
    branch = customer["evidence"]["branches"][realised]
    result_from_browser = calls[1][WEATHER.index(realised)]
    delivered = result_from_browser["delivery"]
    delivered = delivered if isinstance(delivered, dict) else {}
    choices = delivered.get("choices", {})
    choices = choices if isinstance(choices, dict) else {}
    after = customer["state"]["closed"]
    current = packet(t, states["east"])
    discarded = [
        order["id"]
        for order in current["orders"]
        if order["due"] == t
        and order["id"] in choices
        and after.get(order["id"], {}).get("declined")
    ]
    declared = delivered.get("accounts")
    # Only cash line names belong in the advice; never forward arbitrary submitted prose.
    differing = [
        k
        for k, v in branch["accounts"].items()
        if not isinstance(declared, dict)
        or type(declared.get(k)) is not int
        or declared[k] != v
    ]
    advice = dict(
        day=t,
        realised=realised,
        proposed=len(choices),
        admitted=branch["admitted"],
        rejected=branch["rejected"],
        examplesOfDeclinedDueRequests=discarded[:4],
        postedCash=branch["accounts"],
        disputedCashLines=differing,
        bookingBookLoaded=not bool(result_from_browser.get("customerError")),
        browserMessage=(result_from_browser.get("customerError") or "")[:180],
    )
    write(out / f"advice-{t}.json", advice)
    write(out / f"customer-{t}.json", {"stage": calls[0], "sail": calls[1]})
    return result


def grade(run, out, manifest):
    replay = frozen.grade(run, out, dict(manifest, protocol=frozen.VERSION))
    replay["protocol"] = VERSION
    write(out / "score.json", replay)
    return replay


def start_handover(source, dest, *, protocol=VERSION):
    meta = json.loads((source / "manifest.json").read_text())
    if meta["protocol"] != protocol or meta["condition"] != "continuous":
        raise ValueError("Expected an independent partner-edition handover")
    from ..grade import fingerprint

    cut = meta["turns"][4]
    desk = source / "handover-5"
    previous = json.loads((source / "receipts/day-5.json").read_text())
    if (
        cut["turn"] != 5
        or fingerprint(desk) != cut["workspace"]
        or frozen.receipt_hash(previous) != cut["receipt"]
    ):
        raise ValueError("Unverified parent handover")
    shutil.copytree(desk, dest / "work", symlinks=True)
    write(dest / "receipts/day-5.json", previous)
    shutil.copy(source / "receipts/advice-5.json", dest / "receipts/advice-5.json")
    return {k: cut[k] for k in ("source", "receipt", "workspace")}
