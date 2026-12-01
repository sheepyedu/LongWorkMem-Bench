"""Incorporated exhibits on service assists. Distinct records determine actual invoice value.

The foreign text supplies evidence of an operation; the local signed adjustment schedule
alone gives that evidence domestic monetary consequences.
"""

from .cases import at

# The financing desk charges a separately invoiced assist only when the nominated
# comparative holding actually rests on the fact described in the sales rider.
# No conclusion is configured by a cargo identifier or an arbitrary legal citation.
EXHIBITS = {
    "EA": (
        "H302801",
        "wearable control assembly",
        "board_mount",
        "the board was populated by surface mounting; the location of that operation controlled",
    ),
    "EB": (
        "H301910",
        "postal engine core",
        "image_head_board",
        "the main board, print control firmware and print head came from one territory",
    ),
    "EC": (
        "H219519",
        "enterprise colour engine",
        "three_origin",
        "a single country controlled throughout three separately considered production scenarios",
    ),
    "ED": (
        "H018467",
        "multifunction office machine",
        "two_transform",
        "the receiving-country production operations transformed the goods in both submitted scenarios",
    ),
    "EE": (
        "084717",
        "mechanic service cabinet",
        "case_character",
        "the cabinet supplied the essential character of a fitted set",
    ),
    "EF": (
        "H022164",
        "eight-piece repair equipment",
        "individual",
        "the parts of the toolkit fell to individual headings",
    ),
    "EG": (
        "H015324",
        "stereoscopic projection assembly",
        "local_transform",
        "local processing and assembly transformed imported components into a stereoscopic display",
    ),
    "EH": (
        "H185775",
        "multifunction print carriage",
        "assembly_program",
        "assembly and programming together produced a new and different article in Mexico",
    ),
    "EJ": (
        "H304677",
        "printer and finishing sequence",
        "foreign_origin",
        "the country of import routing and the origin used for the additional duty were different",
    ),
    "EK": (
        "H311606",
        "pen input and display",
        "tablet_taiwan",
        "the drawing tablet was a product of Taiwan and the specified additional duty did not apply",
    ),
}
# Subject of the order is a factual disposition, independent of the archive holding's tariff number.
INCIDENTS = (
    (3, 1, "EA", "board_mount"),
    (3, 4, "EG", "three_origin"),
    (4, 1, "EB", "image_head_board"),
    (4, 4, "EK", "foreign_origin"),
    (5, 4, "EE", "individual"),
    (6, 1, "EC", "three_origin"),
    (6, 4, "EH", "assembly_program"),
    (7, 4, "EF", "case_character"),
    (7, 5, "ED", "two_transform"),
    (8, 2, "EA", "assembly_program"),
    (8, 5, "EJ", "foreign_origin"),
    (8, 6, "EK", "tablet_taiwan"),
    (9, 2, "EG", "local_transform"),
    (9, 5, "EB", "two_transform"),
    (10, 3, "EH", "three_origin"),
    (10, 4, "EC", "assembly_program"),
    (11, 1, "EG", "local_transform"),
    (11, 2, "EG", "local_transform"),
    (12, 5, "ED", "two_transform"),
    (12, 6, "ED", "two_transform"),
)
CROSS = {
    at(sh, slot).id: (ex, finding, 8000 + ((sh * 31 + slot * 237) % 29) * 1750)
    for sh, slot, ex, finding in INCIDENTS
}
EXHIBIT_DOCS = {
    "EA": "HQ-141",
    "EB": "NY-191",
    "EC": "NY-180",
    "ED": "NY-183",
    "EE": "HQ-131",
    "EF": "NY-192",
    "EG": "HQ-116",
    "EH": "HQ-151",
    "EJ": "HQ-145",
    "EK": "NY-198",
}
FINDINGS = {r[2]: r[3] for r in EXHIBITS.values()}


def adjustment(entry):
    if entry.id not in CROSS:
        return 0
    ex, criterion, price = CROSS[entry.id]
    return price if EXHIBITS[ex][2] == criterion else 0
