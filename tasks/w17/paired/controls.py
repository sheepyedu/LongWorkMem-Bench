"""Deterministic counterfactuals, recomputed from signed office receipts."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
from ..common import read, write, wire
from ..office import restore
from ..score import grade
from ..materials import verify_manifest
from . import book as b
from .grade import seen, factsheet


def proof(receipts, preview=None):
    past = []
    stats = Counter()
    for w in range(1, 6):
        docs, facts, paths = b.source(w, receipts, past)
        ans = b.solve(facts)
        payload = list(docs.values()) + [
            wire(receipts[f"R{r}"]).decode() for r in range(1, w)
        ]
        need = {tuple(u) for x in ans.values() for u in x["need"]}
        assert need <= factsheet(facts, facts, w) and need <= seen(
            payload, facts, paths, w, receipts
        )
        assert not (need & factsheet({}, facts, w)) and not (
            need & seen([], facts, paths, w, receipts)
        )
        stats["reference"] += len(ans)
        if preview:
            b.display(preview, w, receipts, past)
            for a in (False, True):
                (preview / f"R{w}" / ("A.txt" if a else "B.txt")).write_text(
                    b.prompt(w, a)
                )
            if w < 5:
                write(preview / f"R{w}/receipt.json", receipts[f"R{w}"])
        for p in b.PODS:
            key = ans[p]["expected"]
            for bank in b.BANKS:
                altered = deepcopy(facts)
                altered[p]["prices"][bank][0] += 23000
                diff = b.solve(altered)
                stats[
                    "raise_changed" if key != diff[p]["expected"] else "raise_same"
                ] += 1
                assert (key != diff[p]["expected"]) == (key["house"] == bank)
                stats["downstream"] += sum(
                    diff[q]["expected"] != ans[q]["expected"] for q in b.PODS if q != p
                )
            if past:
                cp = deepcopy(past)
                cp[-1][p]["net"] += 1
                test = b.solve(b.source(w, receipts, cp)[1])
                assert test[p]["expected"]["net"] == key["net"] - 1
                assert all(test[q] == ans[q] for q in b.PODS if q != p)
                stats["prior"] += 1
                stats["copy"] += past[-1][p] == key
                stats["unsigned"] += (
                    b.solve(
                        b.source(
                            w,
                            {
                                **receipts,
                                f"R{w - 1}": dict(
                                    settlement=dict(
                                        deals=[
                                            dict(deal_id=k, status="held")
                                            for k in b.posted(receipts, w)
                                        ]
                                    )
                                ),
                            },
                            past,
                        )[1]
                    )[p]["expected"]
                    == key
                )
                pred = b.solve(b.source(w, receipts, [{}] * (w - 1))[1])
                stats["empty_ledger"] += pred[p]["expected"] == key
        past.append({k: ans[k]["expected"] for k in b.PODS})
    return stats


def controls(case, controls, preview=None):
    cfg = read(controls / "calibration.json")
    manifest = verify_manifest(case)
    scores = {}
    for label, row in cfg["controls"].items():
        s, sha, _ = restore(controls / label / "journal.jsonl", manifest)
        assert sha == row["journal_sha256"]
        g = grade(s, cfg["anchors"]["zero"], cfg["anchors"]["reference"])
        assert g["total"] == row["score"]
        scores[label] = g["total"]
        if label == "reference":
            result = proof(s["receipts"], preview)
            for k, x in b.source(5, s["receipts"], [{}] * 4)[1].items():
                if k in b.ACCOUNTS:
                    assert s["schedule_reconciliations"][k]["drawn_usd"] == sum(
                        x["draws"].values()
                    )
    return dict(original=scores, paired=result, blank=0)


if __name__ == "__main__":
    print(wire(controls(*map(Path, sys.argv[1:]))).decode(), end="")
