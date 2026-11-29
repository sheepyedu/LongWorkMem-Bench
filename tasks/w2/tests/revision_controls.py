"""Reproducible reference and targeted evidence perturbations, without an API."""

import argparse
import copy
import json
from pathlib import Path
from .revision_operator import play
from ..grade import grade
from ..pilot import IMAGE
from ..revisions.casebook import lines, REOPEN, gross, locks, version, sources
from ..revisions.scoring import score, choices, values


def controls(run):
    play(run)
    baseline = grade(run, IMAGE)
    assert baseline["total"] == 100
    events = json.loads((run / "desk.json").read_text())
    probes = baseline["workbook"]
    checks = []

    def assess(title, variant, book):
        result = score(variant, book)
        failures = [a for a in result["atoms"] if not a["passed"]]
        checks.append(
            dict(
                control=title,
                total=result["total"],
                failed=len(failures),
                groups=result["groups"],
            )
        )
        return failures

    assess("Empty desk", [], {})
    assess(
        "Keep all signed paperwork, omit reversals, awards and notifications",
        [
            e
            for e in events
            if e.get("register") != "reverse"
            and e["kind"] != "award"
            and not (e["turn"] == 8 and e["kind"] == "deliver")
        ],
        probes,
    )
    variant = copy.deepcopy(events)
    r5 = next(e["rows"] for e in variant if e.get("register") == "opening")
    r5[0]["basis"] = r5[1]["basis"]
    failed = assess(
        "Swap one real lock receipt for another valid receipt", variant, probes
    )
    assert len(failed) == 1 and failed[0]["component"] == "opening basis"
    variant = copy.deepcopy(events)
    held = locks(events)
    # Correctly compute the later rate but apply it retrospectively to protected pieces.
    for e in variant:
        if e.get("register") == "opening":
            for row in e["rows"]:
                row["gross"] = str(gross(lines()[row["case"]], 0))
    assert assess(
        "Remove the price protection from all locked quantities at opening",
        variant,
        probes,
    )
    variant = copy.deepcopy(events)
    e = next(e for e in variant if e.get("register") == "reverse")
    e["rows"][0]["beneficiary"] = e["rows"][1]["beneficiary"]
    assert assess(
        "Redirect one valid reversal to a different real beneficiary", variant, probes
    )
    variant = copy.deepcopy(events)
    for e in variant:
        if e.get("register") == "revisions":
            for row in e["rows"]:
                k = row["case"]
                row["revision"] = k.replace("R02", "R05")
    assert assess("Apply the last email to every quotation line", variant, probes)
    book = copy.deepcopy(probes)
    book.pop("planning")
    assert len(assess("Omit only the stand-alone planning copy", events, book)) == 2
    book = copy.deepcopy(probes)
    book["901"][1:] = book["899"][1:]
    assert assess("Carry 899-unit selected suppliers and prices into 901", events, book)
    seen = []
    for final, q in (
        (False, 1200),
        (True, 1200),
        (True, 899),
        (True, 900),
        (True, 901),
    ):
        opts, sums = choices(events, values(events, q, final))
        seen.append(
            dict(
                reopened=final,
                quantity=q,
                options=opts,
                net=str(sum(sums[c] for c in opts[0])),
            )
        )
    record = lines()[REOPEN]
    return dict(
        reference=baseline["total"],
        atoms=len(baseline["atoms"]),
        controls=checks,
        authorized_line=dict(
            line=REOPEN,
            kind=record["kind"],
            revision=version(record),
            message=sources(record),
            locked=held[REOPEN],
            original_box=str(record["old"]),
            charge_before=str(values(events, 1200, False)[REOPEN][1]),
            charge_after=str(values(events, 1200, True)[REOPEN][1]),
        ),
        reference_packages=seen,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("fresh_run", type=Path)
    print(json.dumps(controls(p.parse_args().fresh_run), indent=2))
