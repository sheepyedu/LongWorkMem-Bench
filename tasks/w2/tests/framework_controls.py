"""Controlled evidence mutations. These are sensitivities, not additional model trials."""

from decimal import Decimal
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .framework_operator import play
from .. import credits
from ..grade import score
from ..credit_grade import PREVIOUS, BOUNDARY_QUANTITIES
from ..model import OLD_B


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
                previous_total=score(
                    events, book, advanced=True, framework_version=PREVIOUS
                )["total"],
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
    initial = next(
        e
        for e in reference
        if e["kind"] == "deliver" and e["case"] == "H14-B" and e["turn"] == 3
    )
    assert capture(
        "omit initial Harbor dispatch but complete the later timely re-service",
        [e for e in reference if e is not initial],
        probes,
    ) == [("disclosure", "initial signed dispatch", "H14-B")]
    changed = copy.deepcopy(reference)
    for event in changed:
        if event.get("register") == "opening":
            for row in event["rows"]:
                if row["case"] in OLD_B:
                    row["basis"] = "FORM"
    assert (
        len(capture("copy routine FORM onto four old-form cases", changed, probes)) == 4
    )
    gross = copy.deepcopy(reference)
    rates = {
        r["case"]: Decimal(r["rate"])
        for e in gross
        if e.get("register") == "recovery"
        for r in e["rows"]
    }
    for event in gross:
        if event.get("register") == "evaluation":
            for row in event["rows"]:
                c = row["case"]
                row["extended"] = str(rates[c] * (1200 if c.endswith("-B") else 1))
    assert (
        len(capture("file gross instead of net in evaluation only", gross, probes)) == 8
    )
    named_only = {k: v for k, v in probes.items() if int(k) not in BOUNDARY_QUANTITIES}
    assert (
        len(
            capture(
                "workbook only returns the three named scenarios", reference, named_only
            )
        )
        == 12
    )
    off = copy.deepcopy(probes)
    off["624"][4] += 0.01
    assert capture("one cent wrong in B at the coverage boundary", reference, off) == [
        ("handover", "boundary net cash", "624/B")
    ]
    wrong_pair = copy.deepcopy(probes)
    # At 1,085 units the former pair is still eligible, but costs more.
    from ..grade import decisions

    actual_rates = {
        c: r[-1] for c, r in decisions(reference).items() if r[2] == "ADMIT"
    }
    vest = credits.vested(reference)
    wrong_pair["1085"] = [
        1085,
        "N07",
        "G63",
        *[
            float(credits.net(c, actual_rates[c], 1085, vest))
            for c in ("N07-A", "G63-B")
        ],
    ]
    assert capture(
        "carry the previous pair over the award boundary at correct own prices",
        reference,
        wrong_pair,
    ) == [("handover", "boundary package", "1085")]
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
