"""Carrier arbitration on three outboard assemblies in the bonded transit edition."""

from decimal import Decimal
from pathlib import Path
from shutil import copyfile

from ..materials import tables
from .dossiers import drawing

SCORE = "w2-bonded-transit-score/4"
BOUNDARY = (1194, 1195)
# Rail clerk's seal, number of purchase boxes per transport cradle, ratified USD.
LOTS = {
    "N07-B": ("QHB-EAST-TRAVERSE-27-0176-OUT-B", 6, Decimal("18.75")),
    "G63-B": ("QHB-EAST-TRAVERSE-27-0716-OUT-B", 4, Decimal("42.50")),
    "F52-B": ("QHB-EAST-TRAVERSE-27-0176-OUT-D", 6, Decimal("0")),
}


def terms(row):
    if row["sku"] == "MAT-0012":
        return LOTS.get(row["case"])


def charge(row, ordered, locked):
    entry = terms(row)
    if entry is None:
        return Decimal(0)
    _, boxes, rate = entry
    capacity = boxes * row["pack"]
    return rate * ((max(0, ordered - locked) + capacity - 1) // capacity)


def publish(work, turn, rows):
    source = Path(__file__).with_name("transit_records") / str(turn)
    if source.is_dir():
        for path in sorted(source.rglob("*")):
            if path.is_file():
                root = work / ("input" if turn == 1 else f"inbox/shift-{turn:02}")
                target = root / path.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(path, target)
    if turn == 1:
        survey = []
        for row in rows:
            if row["case"] not in LOTS or row["sku"] not in ("MAT-0011", "MAT-0012"):
                continue
            seal, boxes, _ = LOTS[row["case"]]
            if row["sku"] == "MAT-0011":
                seal = seal.replace("-OUT-", "-IN-")
            survey.append(("EQ-27", drawing(row), seal, boxes, "AS BUILT"))
            survey.append(("EQ-26", drawing(row), seal, boxes + 2, "AS BUILT"))
            survey.append(("EQ-27", drawing(row), seal, boxes + 1, "TRIAL FIT"))
        tables(
            work / "input/Loan/Berth examiner - lifting frame survey.xlsx",
            [
                (
                    "Cradle returns",
                    ("job", "drawing", "frame seal", "boxes per cradle", "inspection"),
                    survey,
                )
            ],
        )
