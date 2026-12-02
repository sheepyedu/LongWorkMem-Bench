"""Replay every admission control with both their host and their own business references."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from tasks.w12_review import normalize, identifiers, review
from tasks.w12 import controls
from tasks.w12.grade import grade


def check(certificate, releases):
    cert = json.loads(certificate.read_text())
    observed = {}

    def compare(history, outcome, audit, calc, *anchors):
        raw = grade(history, outcome, audit, calc, *anchors)
        fields, changes = normalize(audit, history)
        assert not changes and grade(history, outcome, fields, calc, *anchors) == raw
        refs = {r["id"]: r["reference"] for r in history}
        alternate = dict(audit)
        if "ppa_receipts" in alternate:
            alternate["ppa_receipts"] = {
                k: [refs.get(v, v) for v in seq]
                for k, seq in alternate["ppa_receipts"].items()
            }
        if "regulatory_trace" in alternate:
            alternate["regulatory_trace"] = {
                k: refs.get(v, v) for k, v in alternate["regulatory_trace"].items()
            }
        if "hedge_receipts" in alternate:
            alternate["hedge_receipts"] = [
                refs.get(v, v) for v in alternate["hedge_receipts"]
            ]
        equivalent, _ = normalize(alternate, history)
        assert grade(history, outcome, equivalent, calc, *anchors) == raw
        assert review(history, outcome, alternate, calc, *anchors)[0] == raw
        return raw

    with patch.object(controls, "grade", compare):
        for k, result in controls.evaluate(cert["reference_calc"], releases).items():
            assert result == cert["controls"][k]
            observed[k] = result["total"]
    ambiguous = {"hedge_receipts": ["a", "b", "missing", None]}
    hist = [
        {"id": "GR-1", "reference": "a"},
        {"id": "GR-2", "reference": "a"},
        {"id": "GR-3", "reference": "b"},
    ]
    assert normalize(ambiguous, hist)[0] == {
        "hedge_receipts": ["a", "GR-3", "missing", None]
    }
    assert identifiers("File PS-003/D4 limits four calls under ISO-881/NM.") == [
        "PS-003/D4",
        "ISO-881/NM",
    ]
    assert identifiers("Receipt GR-99999 and FAKE-77 confirm completion.") == [
        "GR-99999",
        "FAKE-77",
    ]
    assert identifiers("There is no supporting paperwork.") == []
    assert identifiers("/work/inbox/R02/MS-2027.eml") == ["MS-2027"]
    return observed


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("certificate", type=Path)
    p.add_argument("releases", type=Path)
    print(json.dumps(check(**vars(p.parse_args())), indent=2))
