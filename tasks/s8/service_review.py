"""Recompute coupled pickup, receiving and customer acceptance using only published records."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .slot_reference import BookingClerk
from .warehouse_review import review as document_review


def review(run):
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
    claims = {}
    results = {}
    resources = {}
    groups = []
    for watch in range(1, 81):
        text, panel = (
            (run / "trace" / f"prompt-{watch}.txt")
            .read_text()
            .split("\nLive panel: ", 1)
        )
        panel = json.loads(panel)
        clerk.ingest(text)
        if 34 <= watch <= 65:
            book = groups[-1]
            issued = panel["ticket_clearance"]
            assert set(issued) == set(book["tickets"])
            taken = set()
            for ticket in book["tickets"]:
                choice = drafts.get(ticket)
                triple = clerk.options[ticket].get(choice)
                funded = bool(triple and taken.isdisjoint(triple))
                if funded:
                    taken.update(triple)
                assert (issued[ticket] != "standby") == funded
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
                assert row["draft_ticket"] in groups[-1]["tickets"]
                drafts[row["draft_ticket"]] = row["offer"]
            if "redeemed_box" in row:
                box = row["redeemed_box"]
                assert box not in claims
                for kind, key in [("k", "pickup_receipt"), ("r", "receiving_receipt")]:
                    assert (
                        row[key] != "standby"
                        and row[key] == clearances[clerk.links[box, kind]]
                    )
                claims[box] = row
    totals = Counter()
    batches = {}
    for box, record in docs["boxes"].items():
        k, r = clerk.links[box, "k"], clerk.links[box, "r"]
        pickup, receiving = resources[k]["awarded"], resources[r]["awarded"]
        receipt = record["receipt"]
        accurate = record["units"] >= 2
        traced = record["units"] % 2
        timely = bool(receipt and box in claims)
        assert not receipt or (receipt[2]["service"] == "guaranteed") == timely
        accepted = bool(timely and accurate and traced)
        units = pickup + receiving + accurate + traced + 2 * timely + 2 * accepted
        values = {
            "listed": 1,
            "routed": int(bool(receipt)),
            "pickup_booked": int(pickup),
            "receiving_booked": int(receiving),
            "both_booked": int(pickup and receiving),
            "redeemed": int(box in claims),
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
            redemption=claims.get(box),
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
