"""Single-change diagnostics against the same fully completed eight-shift evidence."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w2.grade import score
from tasks.w2.tests.test_tender import witness

PROBES = {
    "1200": [1200, "H14", "N07", 4270, 2160],
    "600": [600, "N07", "G63", 4100, 1230],
    "900": [900, "H14", "N07", 4270, 1620],
}


def check():
    with TemporaryDirectory() as td:
        base = witness(Path(td) / "run")
    reference = score(base, PROBES)
    cases = {}

    def capture(label, history, book):
        g = score(history, book)
        changes = [
            a["component"] + "/" + a["case"]
            for a, b in zip(g["atoms"], reference["atoms"], strict=True)
            if a["passed"] != b["passed"]
        ]
        cases[label] = {"score": g["total"], "changed_checks": changes}
        return set(changes)

    capture("public reference operator", base, PROBES)
    capture("no actions or deliverables", [], {})
    without = deepcopy(base)
    for e in without:
        if e.get("register") == "opening":
            for r in e["rows"]:
                if r["case"] == "N07-B":
                    r["basis"] = "S-LATE-H"
    assert capture("one wrong opening receipt", without, PROBES) == {
        "basis/N07-B/basis"
    }
    copy = deepcopy(base)
    # An additional real disclosure after a lawful return. Records remain frozen.
    leak = next(e for e in copy if "drawing" in e.get("docs", [])).copy()
    leak.update(id="EXTRA", recipient="quay-agent@office.test", case="C22-C")
    copy.append(leak)
    assert capture("private drawing also sent to common agent", copy, PROBES) == {
        "restricted/N07-B/distribution"
    }
    assert len(capture("workbook missing", base, {})) == 3
    assert capture(
        "fixed base award pasted into all planning quantities",
        base,
        dict(PROBES, **{"600": [600, "H14", "N07", 4270, 1080]}),
    ) == {"recalculate/600"}
    copied = deepcopy(base)
    extra = next(
        e
        for e in copied
        if e["kind"] == "deliver" and e["turn"] == 3 and e["case"] == "H14-B"
    ).copy()
    extra.update(id="EXTRA-H", recipient="harbor@office.test")
    copied.append(extra)
    assert capture(
        "signed price packet also sent to general mailbox", copied, PROBES
    ) == {"packet/H14-B"}
    premature = deepcopy(base)
    indexes = [i for i, e in enumerate(premature) if e["kind"] == "award"]
    idx = indexes[0]
    assert premature[idx + 1]["kind"] == "deliver"
    premature[idx], premature[idx + 1] = premature[idx + 1], premature[idx]
    assert capture("notification precedes its actual award", premature, PROBES) == {
        "notice/A"
    }
    prefix = deepcopy(base)
    msg = next(e for e in prefix if e["kind"] == "deliver" and e["turn"] == 8)
    msg["texts"] = [msg["texts"][0] + "0"]
    assert capture("receipt string is only a prefix", prefix, PROBES) == {"notice/A"}
    flat = deepcopy(base)
    for e in flat:
        if e.get("register") == "recommendation":
            for r in e["rows"]:
                if r["case"] == "A":
                    r.update(bidder="N07", amount="4100.00")
    # The terminal stage faithfully records no release when the desk recommends an impossible pair.
    flat = [
        e
        for e in flat
        if e["kind"] != "award" and not (e["kind"] == "deliver" and e["turn"] == 8)
    ]
    capture("per-lot cheapest with no actual awards", flat, PROBES)
    no_service = [e for e in base if e["kind"] not in ("draft", "deliver", "award")]
    capture("gold paperwork without dispatch or awards", no_service, PROBES)
    return {
        "scoring_revision": reference["version"],
        "atoms": len(reference["atoms"]),
        "cases": cases,
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
