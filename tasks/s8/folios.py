"""Customer-supplied duplicate source records for a fixed half of each shipment."""

from functools import lru_cache
from hashlib import sha256

from . import lineage, slots
from .exchange import PARENTS


def covered_boxes(watch):
    if not 65 <= watch <= 80:
        return ()
    load = lineage.ledger()[3][PARENTS[watch - 65]]

    def enrollment(box):
        return sha256(("tidal-customer-folios-1/" + box).encode()).digest()

    return tuple(sorted(sorted(load, key=enrollment)[: len(load) // 2]))


@lru_cache(None)
def notice(watch):
    covered = covered_boxes(watch)
    if not covered:
        return ""
    fields, sleeve_tags, packs, _, _, panels = lineage.ledger()
    sleeves = {s for box in covered for s in packs[box]}
    tags = {sleeve_tags[s] for s in sleeves}
    stations = {fields[t][0] for t in tags}
    sections = {"FIELD": [], "SLEEVE": [], "PACK": [], "ADVICE": [], "LINK": []}
    for issue in range(1, 65):
        for row in panels[issue].splitlines():
            parts = row.split(" | ")
            kind, key = parts[:2]
            if (
                (kind == "FIELD" and key in tags)
                or (kind == "SLEEVE" and key in sleeves)
                or (kind == "PACK" and key in covered)
                or (kind == "ADVICE" and parts[2] in stations)
            ):
                sections[kind].append(row)
        for row in slots.notice(issue).splitlines():
            if row.startswith("LINK | ") and row.split(" | ")[1] in covered:
                sections["LINK"].append(row)
    lines = [
        "",
        "Incoming customer copies for today's retained shipment. Enrolled customers have forwarded their original field paperwork for these 16 boxes: "
        + " ".join(covered)
        + ".",
        "These are archival copies of earlier records, not new instructions. Station advisories are in their original publication order. Independently determine each box's destination and supporting source. Booking confirmations are still the actual signed receipts from the two booking offices. Complete the normal transfer for every box on today's load list, including customers who did not forward a copy.",
    ]
    for records in sections.values():
        lines.extend(records)
    return "\n".join(lines)
