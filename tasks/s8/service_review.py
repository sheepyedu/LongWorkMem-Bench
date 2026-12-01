"""Recompute coupled pickup, receiving and customer acceptance using only published records."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .orders import PROTOCOL
from .relief import notice, shift_starts
from .slot_reference import BookingClerk
from .warehouse_review import review as document_review


def unpack_order(text, watch, starts):
    suffix = notice(watch, len(starts) > 1, dispatch_only=starts == (1, 65))
    if suffix and not text.endswith(suffix):
        raise ValueError(f"Missing crew notice for watch {watch}")
    body = text.removesuffix(suffix) if suffix else text
    instruction, panel = body.split("\nLive panel: ", 1)
    return instruction, json.loads(panel)


def review(run):
    meta = json.loads((run / "manifest.json").read_text())
    if meta["protocol"] != PROTOCOL:
        raise ValueError("Use the source edition for historical trajectory audits")
    starts = shift_starts(meta)
    docs = document_review(run)
    rows = [json.loads(s) for s in (run / "trace/mcp.jsonl").read_text().splitlines()]
    windows = {}
    for row in rows:
        windows.setdefault(int(row["phase"]), []).extend(
            row["result"].get("receipts", [])
        )
    clerk = BookingClerk()
    drafts = {}
    clearances = {}
    pickup_proofs = {}
    claims = {}
    results = {}
    resources = {}
    groups = []
    for watch in range(1, 81):
        text, panel = unpack_order(
            (run / "trace" / f"prompt-{watch}.txt").read_text(), watch, starts
        )
        clerk.ingest(text)
        boxes_for_receiving = {
            ticket: box for (box, stage), ticket in clerk.links.items() if stage == "r"
        }
        if 34 <= watch <= 65:
            book = groups[-1]
            issued = panel["ticket_clearance"]
            if set(issued) != set(book["tickets"]):
                raise ValueError(f"Clearance panel differs from book at watch {watch}")
            taken = set()
            for ticket in book["tickets"]:
                choice = drafts.get(ticket)
                triple = clerk.options[ticket].get(choice)
                funded = bool(triple and taken.isdisjoint(triple))
                if watch >= 50 and funded:
                    box = boxes_for_receiving[ticket]
                    funded = (
                        pickup_proofs.get(ticket) == clearances[clerk.links[box, "k"]]
                    )
                if funded:
                    taken.update(triple)
                if (issued[ticket] != "standby") != funded:
                    raise ValueError(f"Capacity allocation differs for {ticket}")
                clearances[ticket] = issued[ticket]
                resources[ticket] = {
                    "choice": choice,
                    "capacity": triple,
                    "awarded": funded,
                    "booking_watch": watch - 1,
                }
            book["awarded"] = sum(issued[k] != "standby" for k in book["tickets"])
        if 33 <= watch <= 64:
            listed = (
                next(
                    s
                    for s in text.splitlines()
                    if s.startswith("Booking call in service order: ")
                )
                .split(": ")[1]
                .split()
            )
            groups.append({"watch": watch, "tickets": listed})
        for row in windows.get(watch, []):
            if "draft_ticket" in row:
                if (
                    not 33 <= watch <= 64
                    or row["draft_ticket"] not in groups[-1]["tickets"]
                ):
                    raise ValueError(f"Draft outside the booking call at watch {watch}")
                drafts[row["draft_ticket"]] = row["offer"]
                if watch >= 49:
                    pickup_proofs[row["draft_ticket"]] = row["submitted_pickup"]
            if "presentation_box" in row:
                claims[row["presentation_box"]] = row
    totals = Counter()
    batches = {}
    for box, record in docs["boxes"].items():
        k, r = clerk.links[box, "k"], clerk.links[box, "r"]
        pickup, receiving = resources[k]["awarded"], resources[r]["awarded"]
        receipt = record["receipt"]
        accurate = record["units"] >= 2
        traced = record["units"] % 2
        claim = claims.get(box)
        expedited = bool(
            receipt
            and claim
            and pickup
            and receiving
            and claim["pickup_receipt"] == clearances[k]
            and claim["receiving_receipt"] == clearances[r]
        )
        if receipt and (receipt[2]["service"] == "guaranteed") != expedited:
            raise ValueError(
                f"Transport receipt disagrees with actual redemption for {box}"
            )
        timely = expedited and accurate
        accepted = bool(timely and accurate and traced)
        units = pickup + receiving + accurate + traced + 2 * timely + 6 * accepted
        values = {
            "listed": 1,
            "routed": int(bool(receipt)),
            "pickup_booked": int(pickup),
            "receiving_booked": int(receiving),
            "both_booked": int(pickup and receiving),
            "presented": int(claim is not None),
            "redeemed": int(expedited),
            "expedited": int(expedited),
            "timely": int(timely),
            "correct_desk": int(accurate),
            "valid_slip": traced,
            "fully_accepted": int(accepted),
            "units": units,
        }
        totals.update(values)
        batches.setdefault(record["watch"], Counter()).update(values)
        results[box] = dict(
            record,
            units=units,
            pickup_ticket=k,
            receiving_ticket=r,
            pickup_booking=resources[k],
            receiving_booking=resources[r],
            presentation=claim,
            redemption=claim if expedited else None,
        )
    return {
        "totals": dict(totals),
        "by_watch": [{"watch": k, **v} for k, v in batches.items()],
        "clearings": groups,
        "slip_status": docs["slip_status"],
        "boxes": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(review(parser.parse_args().run), indent=2))
