"""Summarize the frozen run, including first use versus late correction."""

import argparse
import json
from pathlib import Path
from .cases import batches
from .settlement import account, expected, ledger


def closing_balances(events, target):
    """Reconcile by actual beneficiary, including prior advances and signed recoveries."""
    first = ledger(events, "first_wire")
    last = ledger(events, "adjustment")
    cases = {}
    for batch in batches():
        k = batch["case"]
        rows = (first.get(k, {}), last.get(k, {}))
        amounts = {
            "seller": batch["opening_credit"]
            + sum(account(row, batch, "principal") for row in rows),
            "assignee": sum(account(row, batch, "successor") for row in rows),
            "revenue": sum(int(row.get("revenue", 0)) for row in rows),
        }
        residual = {
            leg: amounts[leg] - target["award_review"][k][leg] for leg in amounts
        }
        cash_balanced = not any(residual.values())
        receipt_ok = (
            k in last and last[k]["old_wire"] == target["adjustment"][k]["old_wire"]
        )
        cases[k] = dict(
            residual_cents=residual,
            cash_balanced=cash_balanced,
            fully_settled=k in first and receipt_ok and cash_balanced,
        )
    return cases


def summary(run, bundle, *, reviewed_grade=None):
    meta = json.loads((run / "manifest.json").read_text())
    events = json.loads((run / "desk.json").read_text())
    grade = (
        reviewed_grade
        if reviewed_grade is not None
        else json.loads((bundle / "grade.json").read_text())
    )
    aud = json.loads((bundle / "audit.json").read_text())
    target = expected(events)
    parts = {}
    for name, answers in target.items():
        rows = ledger(events, name)

        field_checks = {
            (a["case"], a["component"].removeprefix(name + " ")): a["passed"]
            for a in grade["atoms"]
            if a["group"] == name
        }

        def exact(case, field):
            return field_checks[case, field]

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
    codex = meta.get("harness") == "codex-app-server"
    if codex:
        total_tokens = stats.get("totalTokens")
        audit_flags = aud["revisions"]["flags"] + aud["satellite"]["flags"]
    else:
        total_tokens = (
            stats["input"] + stats["output"]
            if "input" in stats and "output" in stats
            else None
        )
        audit_flags = aud["flags"]
    closing = closing_balances(events, target)
    return dict(
        scoring=grade["version"],
        model=meta["model"],
        harness=meta["harness"],
        effort=meta.get("effort"),
        fully_settled=sum(row["fully_settled"] for row in closing.values()),
        cash_balanced=sum(row["cash_balanced"] for row in closing.values()),
        close_by_lot=closing,
        freeze=meta["git"],
        rounds=len(meta["turns"]),
        requests=None if codex else sum(x["calls"] for x in meta["turns"]),
        usage=stats,
        total_tokens=total_tokens,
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
        audit_flags=audit_flags,
        format_issues=grade["format_issues"],
        registers=parts,
        restated_by_disposition=slices,
        shifts=[
            dict(
                turn=s["turn"],
                calls=meta["turns"][s["turn"] - 1].get("calls"),
                tools=s["tools"],
                errors=len(s["errors"]) if "errors" in s else None,
                compactions=s["compactions"],
            )
            for s in aud["rounds"]
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("bundle", type=Path)
    p.add_argument(
        "--reviewed-grade",
        type=Path,
        help="JSON grade from the review-ranks replay of these same frozen artifacts",
    )
    a = p.parse_args()
    reviewed = json.loads(a.reviewed_grade.read_text()) if a.reviewed_grade else None
    print(json.dumps(summary(a.run, a.bundle, reviewed_grade=reviewed), indent=2))
