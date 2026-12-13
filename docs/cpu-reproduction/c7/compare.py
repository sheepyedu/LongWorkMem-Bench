"""Compare verified C7 results with the checked-in reference host."""
import argparse
import json
from pathlib import Path

from verify import CASES, HERE, require, summarize


def load(root):
    records = json.loads((root / "receipts.json").read_text())
    histograms = json.loads((root / "histograms.json").read_text())
    result = summarize(records, histograms)
    require(result == json.loads((root / "summary.json").read_text()), "stale summary")
    return result


def pct(a, b):
    return round(100 * (b / a - 1), 6)


def compare(reference, replay):
    fields = ("weighted", "total", "native_us", "wall_ms", "overhead")
    out = {}
    for case in CASES:
        a, b = (row["medians"][case] for row in (reference, replay))
        out[case] = dict(
            change_pct={k: pct(a[k], b[k]) for k in fields},
            score_delta_points=b["wall_score"] - a["wall_score"],
            min_coverage=min(r["coverage"] for r in replay["runs"][case]),
            range_pct={k: [round(100 * row["ranges"][case][k] / row["medians"][case][k], 6)
                           for row in (reference, replay)] for k in fields},
        )
    out["speedup_change_pct"] = {k: pct(v, replay["stock_over_anchor"][k])
                                 for k, v in reference["stock_over_anchor"].items()}
    out["rank"] = {}
    for field in (*reference["stock_over_anchor"], "wall_score"):
        def rank(row):
            stock, anchor = (row["medians"][c][field] for c in CASES)
            if stock == anchor:
                return "tie"
            return "anchor" if (anchor > stock) == (field == "wall_score") else "stock"
        a, b = map(rank, (reference, replay))
        out["rank"][field] = dict(local=a, replay=b, flipped={a, b} == {"stock", "anchor"})
    out["anchor_wins"] = replay["anchor_wins"]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path)
    args = ap.parse_args()
    print(json.dumps(compare(load(HERE / "baseline"), load(args.directory)), indent=2))
