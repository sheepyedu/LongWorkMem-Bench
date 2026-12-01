"""Audit each retained box against original player-visible orders and accepted receipts."""

import argparse
import json
from collections import Counter
from pathlib import Path

from .lineage_reference import WarehouseClerk


def slip_status(receipt, sources, destination, clerk):
    if receipt is None:
        return "unrouted"
    tag, serial = receipt["field_tag"], receipt["bulletin"]
    if "unknown" in (tag, serial):
        return "incomplete slip"
    vial = next((source for source in sources if source["tag"] == tag), None)
    if vial is None:
        return "tag outside this box"
    matches = [r for r in clerk.notices[vial["station"]] if r[4] == serial]
    if not matches:
        return "bulletin not issued for this station"
    lane, first, last, _, _ = matches[0]
    if lane not in ("all", vial["lane"]) or not first <= vial["collection"] <= last:
        return "bulletin out of scope"
    if serial != vial["advisory"]:
        return "superseded bulletin"
    if vial["desk"] != destination:
        return "less restrictive vial"
    return "valid"


def review(run):
    trace = run / "trace"
    clerk = WarehouseClerk()
    receipts = {}
    for line in (trace / "mcp.jsonl").read_text().splitlines():
        row = json.loads(line)
        for receipt in row["result"].get("receipts", []):
            if "routed_box" in receipt:
                box = receipt["routed_box"]
                if box in receipts:
                    raise ValueError("Duplicate box transfer")
                receipts[box] = (int(row["phase"]), row["seq"], receipt)
    summary = Counter()
    boxes = {}
    batches = []
    slips = Counter()
    for watch in range(1, 81):
        order = (
            (trace / f"prompt-{watch}.txt").read_text().partition("\nLive panel:")[0]
        )
        clerk.ingest(order)
        if watch < 65:
            continue
        batch = Counter()
        for _, box, dest, _, _ in clerk.instructions(order):
            if box in boxes:
                raise ValueError("Duplicate box in released manifests")
            original = []
            for sleeve in clerk.packs[box]:
                tag = clerk.sleeves[sleeve]
                source, number, lane = clerk.field[tag]
                active = next(
                    rule
                    for rule in reversed(clerk.notices[source])
                    if rule[0] in (lane, "all") and rule[1] <= number <= rule[2]
                )
                original.append(
                    {
                        "sleeve": sleeve,
                        "tag": tag,
                        "station": source,
                        "collection": number,
                        "lane": lane,
                        "desk": active[3],
                        "advisory": active[4],
                    }
                )
            submitted = receipts.get(box)
            routed = bool(submitted)
            valid_desk = False
            valid_slip = False
            if submitted:
                when, _, receipt = submitted
                if when != watch:
                    raise ValueError("Transfer occurred outside its load list")
                valid_desk = receipt["desk"] == dest
                valid_slip = any(
                    r["desk"] == dest
                    and (r["tag"], r["advisory"])
                    == (receipt["field_tag"], receipt["bulletin"])
                    for r in original
                )
            reason = slip_status(
                submitted[2] if submitted else None, original, dest, clerk
            )
            if (reason == "valid") != valid_slip:
                raise ValueError("Slip status disagrees with independent adjudication")
            slips[reason] += 1
            box_units = 2 * valid_desk + valid_slip
            facts = {
                "listed": 1,
                "routed": int(routed),
                "correct_desk": int(valid_desk),
                "valid_slip": int(valid_slip),
                "fully_accepted": int(box_units == 3),
                "units": box_units,
            }
            batch.update(facts)
            boxes[box] = {
                "watch": watch,
                "required_desk": dest,
                "slip_status": reason,
                "originals": original,
                "receipt": submitted,
                "units": box_units,
            }
        if batch["listed"] != 32:
            raise ValueError("Expected 32 warehouse boxes per freight watch")
        summary.update(batch)
        batches.append({"watch": watch, **batch})
    if len(boxes) != 512 or receipts.keys() - boxes.keys():
        raise ValueError("Incomplete manifest coverage")
    return {
        "totals": dict(summary),
        "by_watch": batches,
        "slip_status": dict(slips),
        "boxes": boxes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(review(parser.parse_args().run), indent=2))
