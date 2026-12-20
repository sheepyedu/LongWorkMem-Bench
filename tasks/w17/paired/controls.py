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


def proof(receipts, case, preview=None):
    history = {}
    for i in range(5):
        for path in (case / "sealed" / f"R{i}").rglob("hx-*.csv"):
            for row in path.read_text().splitlines()[1:]:
                k = row.split(",")[0]
                assert k not in history
                history[k] = (i, row)
    for j, row in enumerate(b.bridge.ROWS):
        assert history[row.split(",")[0]] == (j // 98, row)
    schedule = list(b.sc.records())
    past = []
    stats = Counter()
    for w in range(1, 6):
        docs, facts, paths = b.source(w, receipts, past)
        ans = b.solve(facts)
        payload = list(docs.values()) + [
            wire(receipts[f"R{r}"]).decode() for r in range(1, w)
        ]
        payload.extend(b.bridge.ROWS[(w - 1) * 98 : w * 98])
        payload.extend(t for day, _, _, _, t in schedule if day <= w)
        wrapped = [
            wire(dict(data=receipts[f"R{r}"], ok=True)).decode() for r in range(1, w)
        ]
        for d, t in b.bridge.requirements(facts):
            assert b.bridge.transfers(receipts, w)[d] == t["expected"]
            stats["collection"] += 1
        need = {tuple(u) for x in ans.values() for u in x["need"]}
        assert need <= factsheet(facts, facts, w) and need <= seen(
            payload, facts, paths, w, receipts
        )
        assert not (need & factsheet({}, facts, w)) and not (
            need & seen([], facts, paths, w, receipts)
        )
        if w > 1:
            assert need <= seen(
                [x for x in payload if not x.startswith("{")] + wrapped,
                facts,
                paths,
                w,
                receipts,
            )
        if w >= 4:
            from .indemnity import challenge

            challenge(docs, receipts, w, past, facts, ans, stats)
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
                hx = paths[p][bank][-1]
                needed = (p, bank) in need
                if needed:
                    assert (p, bank) not in seen(
                        [s for s in payload if s != hx], facts, paths, w, receipts
                    )
                    stats["removed"] += 1
                line = b.structure(w)[0][p][bank]
                marks, j = b.bridge.bridges(
                    w, tuple(l for q in b.structure(w)[0].values() for l in q.values())
                )[line]
                alt = marks[1 - j][1].split(",")
                changed = deepcopy(facts)
                changed[p]["reserves"][bank] = [marks[1 - j][0], alt[0], int(alt[4])]
                fresh = b.solve(changed)
                stats[
                    (
                        "reassigned_changed"
                        if fresh[p]["expected"] != key
                        else "reassigned_same"
                    )
                ] += 1
                if not needed:
                    assert fresh == ans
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
        past.append({k: ans[k]["expected"] for k in b.PODS + b.BANKS if k in ans})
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
            result = proof(s["receipts"], case, preview)
            for k, x in b.source(5, s["receipts"], [{}] * 4)[1].items():
                if k in b.ACCOUNTS:
                    assert s["schedule_reconciliations"][k]["drawn_usd"] == sum(
                        x["draws"].values()
                    )
    return dict(original=scores, paired=result, blank=0)


if __name__ == "__main__":
    print(wire(controls(*map(Path, sys.argv[1:]))).decode(), end="")
