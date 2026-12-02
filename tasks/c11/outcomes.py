"""Summarize verified delivery and historical scope separately from normalized credit."""

from collections import Counter
import argparse, json, statistics
from pathlib import Path
from .author.anchors import metadata


def report(run, vault, evaluation=None):
    evaluation = evaluation or run / "evaluation"
    ev = json.loads((evaluation / "item-evidence.json").read_bytes())
    grade = json.loads((evaluation / "grade.json").read_bytes())
    by = {x["item"]: x for x in grade["checks"]}
    rows = {}
    historical = {}
    for item, ns in [
        ("O1", "blind"),
        ("O2", "blind"),
        ("O3", "incident"),
        *((f"M{i}", "blind") for i in range(1, 5)),
    ]:
        data = ev[item]
        served = 0
        utility = baseline = ref = 0
        feasible = good = below = 0
        reasons = Counter()
        for row in data:
            m = metadata(vault / ns / row["group"] / row["case"])
            out = row["final"]
            baseline += m["baseline"]["value"]
            ref += m["reference"]["value"]
            if out["valid"]:
                feasible += 1
                served += len(out["served"])
                utility += out["value"]
                good += bool(out["served"])
                below += out["value"] <= m["baseline"]["value"]
            else:
                reasons[out.get("reason", "missing")] += 1
        rows[item] = dict(
            cases=len(data),
            legal=feasible,
            useful=good,
            fulfilled=served,
            utility=utility,
            greedy_utility=baseline,
            bounded_reference_utility=ref,
            legal_at_or_below_anchor=below,
            positive_quality=sum(x["quality"] > 0 for x in data),
            invalid_reasons=dict(reasons),
            credit=by[item]["points"],
        )
    for h in ["H" + str(i) for i in range(1, 8)]:
        v = ev[h]
        historical[h] = dict(
            pairs=len(v) // 2,
            responsive_pairs=sum(x["responsive"] for x in v) // 2,
            lawful_outcomes=sum(x["service_accepted"] for x in v),
            credited_outcomes=sum(x["accepted"] for x in v),
            archived_lawful=sum(x["service_accepted"] and x["archived"] for x in v),
            credit=by[h]["points"],
        )
    return dict(
        total=grade["score"],
        families={
            k: round(
                sum(v["points"] for v in by.values() if v["item"].startswith(k)), 6
            )
            for k in "OMHEV"
        },
        operations=rows,
        field_orders=historical,
        history=ev["H8"],
        routing=ev["E2.gain"],
        learning=ev["E1"],
        retention=ev["E3"],
        all_score_rows=grade["checks"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("vault", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--evaluation", type=Path)
    a = p.parse_args()
    text = json.dumps(report(a.run, a.vault, a.evaluation), indent=2) + "\n"
    if a.out:
        a.out.write_text(text)
    else:
        print(text)
