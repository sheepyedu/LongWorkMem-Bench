"""Rescore the six original, recorded portfolios on exactly the frozen vault."""

import hashlib
import json
from .assessment import assess
from .calibration import BANDS, HURDLES, POLICIES
from .exchange import Book


def rescore(root, vault, ledger_dir, dest):
    old = json.loads((ledger_dir / "calibration.json").read_text())
    sha = hashlib.sha256(vault.read_bytes()).hexdigest()
    if sha != old["vault_sha256"] or old["development"]:
        raise ValueError("Different corpus or development run")
    anchors = dict(net=old["raw"]["fundamental"]["net"], alpha=0.10, **HURDLES)
    out = {}
    hashes = {}
    for name in POLICIES:
        path = ledger_dir / (name + ".ledger.json")
        data = json.loads(path.read_text())
        book = Book(daily=data["daily"], ledger=data["fills"])
        r = assess(vault, root, book, anchors)
        if abs(r["net"] - old["raw"][name]["net"]) > 1e-10:
            raise ValueError("Net account value changed")
        out[name] = r
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    deviations = {}
    for k, r in out.items():
        lo, hi = BANDS[k]
        s = r["score"]
        deviations[k] = {
            "expected": [lo, hi],
            "actual": s,
            "signed_distance": round(min(0, s - lo) + max(0, s - hi), 6),
        }
    result = {
        "passed": len(out) == 6
        and out["cash"]["score"] == 0
        and out["equal_weight"]["items"]["D1.2"] == 0,
        "development": False,
        "vault_sha256": sha,
        "ledger_sha256": hashes,
        "anchors": anchors,
        "reference_active_alpha_observed": out["fundamental"]["alpha"],
        "alpha_full_credit_percentage_points": 10,
        "scores": out,
        "baseline_deviations": deviations,
        "bands_are_diagnostic": True,
    }
    dest.mkdir(exist_ok=False)
    (dest / "calibration.json").write_text(json.dumps(result, indent=2))
    return result
