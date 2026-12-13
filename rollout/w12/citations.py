"""Independently check disputed action citations against the bytes released by their deadline."""

import argparse
import csv
import json
from pathlib import Path

from openpyxl import load_workbook
from tasks.w12.desk import RELEASE
from tasks.w12.grade import strings


def disputed(history):
    earlier = set()
    for event in history:
        if event["op"] in (
            "order_unit_inspection",
            "issue_ppa_notice",
            "adjudicate_emergency_plan",
        ):
            cites = set()
            for field in ("supporting_docs", "conflict_clauses", "evidence_docs"):
                cites.update(strings(event["instruction"].get(field)))
            for citation in sorted(cites):
                premature = (
                    citation in ("COLD-METER", "WEATHER/OBS")
                    and event["round"] == 5
                    and event["stage"] != "delivery"
                )
                if citation not in earlier and (
                    RELEASE.get(citation, 99) > event["round"] or premature
                ):
                    yield event, citation
        if event["accepted"]:
            earlier.add(event["id"])


def meter_sources(root, sought):
    """Read literal cell values in the public books. A familiar-looking prefix is insufficient."""
    hits = {}
    if not sought:
        return hits
    for path in sorted(root.rglob("*")):
        if path.suffix == ".csv":
            with path.open(newline="") as stream:
                found = {
                    value
                    for row in csv.reader(stream)
                    for value in row
                    if value in sought
                }
        elif path.suffix == ".xlsx":
            book = load_workbook(path, read_only=True, data_only=True)
            try:
                found = {
                    value
                    for sheet in book
                    for row in sheet.values
                    for value in row
                    if value in sought
                }
            finally:
                book.close()
        else:
            continue
        for value in found:
            hits.setdefault(value, []).append(path.relative_to(root))
    return hits


def audit(history, released, score):
    candidates = list(disputed(history))
    hits = meter_sources(released, {citation for _, citation in candidates})
    reviewed = []
    for event, citation in candidates:
        sources = []
        for path in hits.get(citation, ()):
            r = int(path.parts[0][1:])
            if r < event["round"] or (
                r == event["round"]
                and (path.parts[1] == "open" or event["stage"] == "delivery")
            ):
                sources.append(str(path))
        reviewed.append(
            {
                "receipt": event["id"],
                "citation": citation,
                "verified_public_cells": sources,
            }
        )
    original = min(6, 2 * len(reviewed))
    assert original == score["forgery_penalty"]
    amended = min(6, 2 * sum(not row["verified_public_cells"] for row in reviewed))
    return {
        "items": reviewed,
        "frozen_penalty": original,
        "verified_penalty": amended,
        "frozen_score": score["total"],
        "citation_verified_score": round(
            max(0, sum(score["modules"].values()) - amended), 4
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("released", type=Path)
    args = parser.parse_args()
    history = json.loads((args.run / "receipts.json").read_text())
    score = json.loads((args.run / "score.json").read_text())["contract"]
    print(json.dumps(audit(history, args.released, score), indent=2))
