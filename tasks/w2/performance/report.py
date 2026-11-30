"""Summarize the frozen run, including first use versus late correction."""

import argparse
import json
from pathlib import Path
from .cases import batches
from .settlement import expected, ledger


def summary(run, bundle):
    meta = json.loads((run / "manifest.json").read_text())
    events = json.loads((run / "desk.json").read_text())
    grade = json.loads((bundle / "grade.json").read_text())
    aud = json.loads((bundle / "audit.json").read_text())
    target = expected(events)
    parts = {}
    for name, answers in target.items():
        rows = ledger(events, name)

        def exact(case, field):
            got = rows.get(case, {}).get(field)
            return (
                got is not None
                and str(got).upper() == str(answers[case][field]).upper()
            )

        parts[name] = dict(
            required=len(answers),
            filed=len(rows),
            exact=sum(all(exact(k, f) for f in v) for k, v in answers.items()),
            fields={
                f: sum(exact(k, f) for k in answers)
                for f in next(iter(answers.values()))
            },
        )
    slices = {}
    for name in ("NEXT", "AFFIRM", "RETRO", "UNCONTESTED"):
        z = [b["case"] for b in batches() if b["mode"] == name]
        r = ledger(events, "award_review")
        keys = ("accepted", "net_goods", "tax_goods", "tax_other")
        slices[name] = dict(
            lots=len(z),
            complete_valuation=sum(
                all(
                    str(r.get(k, {}).get(f)) == str(target["award_review"][k][f])
                    for f in keys
                )
                for k in z
            ),
        )
    g = grade["groups"]
    stats = aud["usage"]
    return dict(
        freeze=meta["git"],
        rounds=len(meta["turns"]),
        requests=sum(x["calls"] for x in meta["turns"]),
        usage=stats,
        total_tokens=stats.get("input", 0) + stats.get("output", 0),
        groups=g,
        score=grade["total"],
        score_atoms=len(grade["atoms"]),
        passed_atoms=sum(a["passed"] for a in grade["atoms"]),
        old_task_points=round(
            sum(
                g[k]
                for k in ("service", "opening", "corrections", "evaluation", "handover")
            ),
            4,
        ),
        new_points=round(
            sum(
                v
                for k, v in g.items()
                if k
                not in ("service", "opening", "corrections", "evaluation", "handover")
            ),
            4,
        ),
        audit_flags=aud["flags"],
        format_issues=grade["format_issues"],
        registers=parts,
        restated_by_disposition=slices,
        shifts=[
            dict(
                turn=s["turn"],
                calls=meta["turns"][s["turn"] - 1]["calls"],
                tools=s["tools"],
                errors=len(s["errors"]),
                compactions=s["compactions"],
            )
            for s in aud["rounds"]
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("bundle", type=Path)
    a = p.parse_args()
    print(json.dumps(summary(a.run, a.bundle), indent=2))
