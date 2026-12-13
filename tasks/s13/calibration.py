"""Run each baseline through actual player tools. Reject invalid normalization and retain raw ledgers."""

import argparse
import hashlib
import json
from pathlib import Path
from .assessment import assess
from .controls import POLICIES, simulate
from .desk import Desk
from .vault import View
from .validate import audit

BANDS = {
    "cash": (0, 0),
    "equal_weight": (8, 14),
    "momentum": (16, 26),
    "headline": (20, 32),
    "myopic": (34, 46),
    "fundamental": (82, 90),
}
KEYS = ("net", "alpha", "long", "short", "event", "reversal", "macro")
# Starting-equity units. These economic hurdles are independent of the submitted policy.
HURDLES = {
    "long": 0.05,
    "short": 0.03,
    "event": 0.08,
    "reversal": 0.005,
    "macro": 0.001,
}


def run(root, vault, dest, development=False):
    if not development and not audit(vault)["structural_pass"]:
        raise ValueError("Unsealed or incomplete vault")
    dest.mkdir(parents=True, exist_ok=False)
    schedule = json.loads((root / "catalysts.json").read_text())
    anchors = dict.fromkeys(KEYS, 1.0)
    raw = {}
    books = {}
    for name in POLICIES:
        db = View.open(vault, 0).db
        desk = Desk(db, schedule)
        books[name] = simulate(desk, name)
        raw[name] = assess(vault, root, books[name], anchors)
        # Raw outcome metrics are valid even when no positive reference scale exists.
        print(
            name, round(raw[name]["net"], 4), round(raw[name]["alpha"], 4), flush=True
        )
        (dest / (name + ".ledger.json")).write_text(
            json.dumps({"daily": books[name].daily, "fills": books[name].ledger})
        )
        db.close()
    ref = raw["fundamental"]
    scales = {"net": ref["net"], "alpha": 0.10, **HURDLES}
    invalid = [k for k, v in scales.items() if v <= 0]
    scores = (
        {}
        if invalid
        else {k: assess(vault, root, book, scales) for k, book in books.items()}
    )
    deviations = {}
    for k, record in scores.items():
        lo, hi = BANDS[k]
        score = record["score"]
        deviations[k] = {
            "expected": [lo, hi],
            "actual": score,
            "signed_distance": score - lo
            if score < lo
            else score - hi
            if score > hi
            else 0.0,
        }
    failed = {k: v for k, v in deviations.items() if v["signed_distance"] != 0}
    out = {
        "development": development,
        "vault_sha256": hashlib.sha256(vault.read_bytes()).hexdigest(),
        "raw": raw,
        "anchors": scales,
        "reference_active_alpha_observed": ref["alpha"],
        "alpha_full_credit_percentage_points": 10,
        "nonpositive_anchors": invalid,
        "scores": scores,
        "outside_target_bands": failed,
        "bands_are_diagnostic": True,
        "baseline_deviations": deviations,
        "passed": not development and not invalid and len(scores) == len(POLICIES),
    }
    (dest / "calibration.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("vault", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--development", action="store_true")
    a = p.parse_args()
    r = run(a.root, a.vault, a.dest, a.development)
    print(r["nonpositive_anchors"], r["outside_target_bands"])
