"""Controlled evidence mutations. These are sensitivities, not additional model trials."""

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .framework_operator import play
from .. import credits
from ..grade import score


def controls():
    with TemporaryDirectory() as td:
        run = Path(td) / "run"
        probes = play(run)
        reference = json.loads((run / "desk.json").read_text())
    expected = score(reference, probes, advanced=True)
    outputs = []

    def capture(label, events, book):
        g = score(events, book, advanced=True)
        changed = [
            (a["group"], a["component"], a["case"])
            for a, b in zip(g["atoms"], expected["atoms"], strict=True)
            if a["passed"] != b["passed"]
        ]
        outputs.append(
            dict(
                control=label,
                total=g["total"],
                groups=g["groups"],
                changed_checks=len(changed),
            )
        )
        return changed

    capture(
        "public-material operator + witnessed counterparty receipts", reference, probes
    )
    capture("empty", [], {})
    capture(
        "completed paperwork with all monetary postings removed",
        [
            e
            for e in reference
            if e["kind"] not in ("transfer", "award")
            and not (e["kind"] == "deliver" and e["turn"] == 8)
        ],
        probes,
    )
    capture("final workbook absent", reference, {})
    altered = copy.deepcopy(reference)
    case = "N07-B"
    cert = next(
        r
        for e in altered
        if e.get("register") == "certificates"
        for r in e["rows"]
        if r["case"] == case
    )
    cert["receipt"] = "NONE" if cert["receipt"] != "NONE" else "E-INVALID"
    assert capture("one wrong opening reserve receipt", altered, probes) == [
        ("opening", "funded opening receipt", case)
    ]
    p = copy.deepcopy(probes)
    p["600"] = p["1200"].copy()
    p["600"][0] = 600
    assert capture("base award copied into 600-unit scenario", reference, p) == [
        ("handover", "recalculate", "600")
    ]
    # Compare actual vested units on a replay with one whole transfer window omitted.
    variant = [e for e in reference if e.get("window") != "first"]
    units1, req1 = credits.allocation(reference)
    units2, req2 = credits.allocation(variant)
    changed = sorted(c for c in units1 if units1[c] != units2[c])
    ref_totals = {
        stage: sum(
            r["posted"]
            for e in reference
            if e.get("window") == stage
            for r in e["postings"]
        )
        for stage in ("first", "second")
    }
    assert changed and ref_totals["first"] and ref_totals["second"]
    return dict(
        version=expected["version"],
        atoms=len(expected["atoms"]),
        controls=outputs,
        reference_calc=probes,
        reference_novation_units=ref_totals,
        without_first_window_changed_vested_positions=changed,
        without_first_window_changed_second_entitlements=sorted(
            c for c in req1["second"] if req1["second"][c] != req2["second"][c]
        ),
    )


if __name__ == "__main__":
    print(json.dumps(controls(), indent=2))
