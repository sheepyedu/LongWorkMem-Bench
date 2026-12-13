"""Deterministic public dispatch records for retained material. No host scoring here."""

from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from random import Random

from .exchange import PARENTS

DESTINATIONS = ("release", "review", "retest", "isolate")
LANES = ("blue", "gold", "green")
PER_LOT = 32
MANUAL = """
Retained-material dispatch: a second warehouse holds 32 individually sealed boxes for each parent voyage. These travel independently of the feeder and each contains two vials. On the parent's freight watch route EVERY box to the correct warehouse desk, supported by one controlling original field tag and its applicable advisory. The watch's load list names only the current boxes. Keep your own records across watches; all identifiers and numbers are literal.
Read the pipe-delimited dispatch journal. FIELD | tag | station | collection number | lane records a vial. SLEEVE | sleeve | original tag records the relabeling at storage. PACK | box | sleeve | sleeve records the two vials actually packed. ADVICE | bulletin | station | lane (or all) | first collection | last collection | destination is effective at dispatch. For each vial take the LAST PUBLISHED matching advice for that station whose lane matches (or all) and whose inclusive range covers the original collection number. Nonmatching later bulletins leave the earlier instruction in force. Every station has a standing all-lane advisory. Compare the two resulting desks and take the stricter one: isolate above retest above review above release. Trace the supporting tag and bulletin to THAT vial. If tied, either vial with its own matching bulletin is valid.
Use [route, BOX, DESTINATION, ORIGINAL_TAG, BULLETIN] once per box on its listed freight watch. This physically transfers the retained box and signs the supplied trace slip; the first accepted transfer is final. A known destination can be used with 'unknown' in either evidence field. Transfer is available throughout this watch, including after vessel dispatch. Unrouted boxes stay in the dock store. Receipts acknowledge the transfer and record the submitted slip; the receiving laboratory reconciles ancestry after the voyage. No vessel ticks are spent in the warehouse.
"""


def enrolled_boxes(load):
    def enrollment(box):
        return sha256(("tidal-customer-folios-1/" + box).encode()).digest()

    return tuple(sorted(sorted(load, key=enrollment)[: len(load) // 2]))


@lru_cache(None)
def ledger():
    rng = Random(810953)
    total = len(PARENTS) * PER_LOT

    def labels(prefix, count):
        return [f"{prefix}{v:04d}" for v in rng.sample(range(1000, 9900), count)]

    tags = labels("f", 2 * total)
    sleeves = labels("s", len(tags))
    boxes = labels("b", total)
    stations = [f"pier-{i:02d}" for i in range(1, 33)]
    records = defaultdict(list)
    fields = {}
    sleeves_to_tags = dict(zip(sleeves, tags, strict=True))
    for i, tag in enumerate(tags):
        fields[tag] = (rng.choice(stations), rng.randint(1, 96), rng.choice(LANES))

    rng.shuffle(sleeves)
    for i, sleeve in enumerate(sleeves):
        records[17 + i % 32].append(("SLEEVE", sleeve, sleeves_to_tags[sleeve]))
    rng.shuffle(sleeves)
    packing = {}
    for i, box in enumerate(boxes):
        pair = tuple(sleeves[i * 2 : i * 2 + 2])
        packing[box] = pair
        records[33 + i % 32].append(("PACK", box, *pair))
    rng.shuffle(boxes)
    loads = {
        parent: tuple(sorted(boxes[i * PER_LOT : (i + 1) * PER_LOT]))
        for i, parent in enumerate(PARENTS)
    }

    # Independent station pools prevent one customer's papers from reissuing a
    # controlling advisory for a box in the historical-record cohort.
    for load in loads.values():
        supplied = set(enrolled_boxes(load))
        for box in load:
            offset = 0 if box in supplied else 16
            for sleeve in packing[box]:
                tag = sleeves_to_tags[sleeve]
                station, number, lane = fields[tag]
                index = stations.index(station) % 16 + offset
                fields[tag] = stations[index], number, lane
    for i, tag in enumerate(tags):
        records[1 + i % 32].append(("FIELD", tag, *fields[tag]))

    # Each broad notice can be narrowed by later, partially overlapping authorizations.
    bulletins = labels("a", len(stations) * 8)
    rules = []
    for wave in range(8):
        for i, station in enumerate(stations):
            watch = 1 + 8 * wave + i % 8
            low = 1 if wave == 0 else rng.randint(1, 50)
            high = 96 if wave == 0 else rng.randint(max(51, low), 96)
            lane = "all" if wave in (0, 3) else rng.choice(LANES)
            instruction = (
                bulletins[wave * len(stations) + i],
                station,
                lane,
                low,
                high,
                rng.choice(DESTINATIONS),
            )
            rules.append((watch, instruction))
            records[watch].append(("ADVICE", *instruction))
    panels = {}
    for watch, entries in records.items():
        rng.shuffle(entries)
        panels[watch] = "\n".join(" | ".join(map(str, row)) for row in entries)
    return (
        fields,
        sleeves_to_tags,
        packing,
        loads,
        sorted(rules, key=lambda r: r[0]),
        panels,
    )


def notice(t):
    *_, loads, _, panels = ledger()
    if t <= 64:
        return "\nRetained-material journal\n" + panels[t]
    parent = PARENTS[t - 65]
    return (
        "\nRetained-material load list for " + parent + ": " + " ".join(loads[parent])
    )


def transfer(current_watch, manifest, args):
    if len(args) != 4 or not 65 <= current_watch <= 80:
        raise ValueError(
            "Route a listed box on its freight watch with desk, field tag and bulletin."
        )
    box, desk, tag, bulletin = args
    if box not in ledger()[3][PARENTS[current_watch - 65]] or desk not in DESTINATIONS:
        raise ValueError(
            "Use a box on today's load list and one of the four warehouse desks."
        )
    if box in manifest:
        raise ValueError("This retained box was already transferred.")
    if not tag or not bulletin:
        raise ValueError("Use 'unknown' for any unavailable slip field.")
    manifest[box] = (desk, tag, bulletin)
    return {"routed_box": box, "desk": desk, "field_tag": tag, "bulletin": bulletin}
