"""Prepare a redacted, independently verified Crossport scorecard from host receipts."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from tasks.protocol import C4_COMMISSIONED_PROTOCOLS
from ..codex_audit import audit
from ..scenario import write
from .court import BUDGET
from .replay import ACCOUNTS, digest, receipt_hash
from .world import COVERAGE


def load(path):
    return json.loads(path.read_text())


def record(run):
    meta = load(run / "manifest.json")
    if (
        meta["protocol"] not in ("crossport-5.0", "crossport-5.1", *C4_COMMISSIONED_PROTOCOLS)
        or meta["status"] != "complete"
    ):
        raise ValueError(f"Ineligible manifest in {run.name}")
    condition = meta["condition"]
    formal = condition == "continuous"
    days = range(1 if formal else 6, 10)
    if [v["turn"] for v in meta["turns"]] != list(days):
        raise ValueError("Unaccounted cutoff")
    process = audit(run)
    grades = load(run / "evaluation/score.json")
    reviews = run / ("evaluation" if formal or meta["protocol"] in C4_COMMISSIONED_PROTOCOLS else "review")
    independent = formal or (reviews / "score.json").is_file()
    rounds = []
    for t, sealed in zip(days, meta["turns"], strict=True):
        raw = load(run / "receipts" / f"day-{t}.json")
        if receipt_hash(raw) != sealed["receipt"]:
            raise ValueError(f"Official receipt mismatch at {t}")
        accounts = raw["accounts"]
        scores = {k: round(sum(accounts[k]["points"].values()), 6) for k in ACCOUNTS}
        rounds.append(
            dict(
                day=t,
                portfolio=COVERAGE[t - 1],
                accounts=scores,
                groups={
                    g: sum(accounts[k]["points"][g] for k in ACCOUNTS) / 2
                    for g in BUDGET
                },
                points=round(sum(scores.values()) / 2, 6),
                source=sealed["source"],
                receipt_sha256=sealed["receipt"],
                prefix_sha256=raw["prefix"],
                customer_errors=sum(
                    bool(err)
                    for a in accounts.values()
                    for err in [a["prefix_error"], *a["customer_errors"]]
                ),
                player_errors=sum(
                    bool(err) for a in accounts.values() for err in a["player_errors"]
                ),
            )
        )
        if independent:
            replayed = load(reviews / f"day-{t}.json")
            if receipt_hash(replayed) != sealed["receipt"]:
                raise ValueError(f"Independent replay mismatch at {t}")
    if meta["protocol"] in C4_COMMISSIONED_PROTOCOLS:
        for row, native in zip(rounds, process["rounds"], strict=True):
            row.update(handoff_sha256=native["handoff_sha256"], signed_east_close=native["signed_east_close"])
    if abs(grades["points"] - sum(r["points"] for r in rounds) / len(rounds)) > 2e-6:
        raise ValueError("Total differs from customer evidence")
    return dict(
        protocol=meta["protocol"],
        condition=condition,
        model=meta["model"],
        effort=meta["effort"],
        harness=meta["harness"],
        cli=meta["cli"],
        git=meta["git"],
        image=meta["image"],
        seed=meta["seed"],
        session_sha256=hashlib.sha256(meta["session"].encode()).hexdigest(),
        inherited=meta.get("inherited"),
        materials=meta["materials"],
        evaluator=meta["evaluator"],
        start=meta["start"],
        end=meta["end"],
        budget_status=meta["budget_status"],
        request_limit=meta["limit"],
        billed_cost=meta.get("billed_cost"),
        usage=process["usage"],
        provider_requests=process["outbound_requests"],
        trace_sha256=[r["sha256"] for r in process["rounds"]],
        points=grades["points"],
        groups=grades["groups"],
        rounds=rounds,
        independent_replay=independent,
        private_marker_hits=process["private_marker_hits"],
        **({"scoring": meta["scoring"], "paired": grades["paired"]} if "paired" in grades else {}),
    )


def batch(runs, forks):
    rows = [record(p) for p in runs]
    identifiers = {r["session_sha256"] for r in rows}
    if (
        len(rows) != 5
        or len(identifiers) != 5
        or any(r["condition"] != "continuous" for r in rows)
    ):
        raise ValueError("Five independent continuous sessions required")
    for key in (
        "protocol",
        "model",
        "effort",
        "harness",
        "cli",
        "seed",
        "materials",
        "evaluator",
        "image",
    ):
        if len({r[key] for r in rows}) != 1:
            raise ValueError("Unmatched batch: " + key)
    points = [r["points"] for r in rows]
    paired = []
    for path in forks:
        row = record(path)
        parents = [
            r
            for r in rows
            if r["rounds"][4]["receipt_sha256"] == row["inherited"]["receipt"]
            and r["rounds"][4]["source"] == row["inherited"]["source"]
        ]
        if len(parents) != 1 or row["protocol"] != parents[0]["protocol"]:
            raise ValueError("Unknown or ambiguous continuous parent")
        if row["session_sha256"] in identifiers:
            raise ValueError("Handover reused a native session")
        identifiers.add(row["session_sha256"])
        for key in (
            "effort",
            "model",
            "seed",
            "materials",
            "evaluator",
            "image",
            "cli",
            "harness",
        ):
            if row[key] != parents[0][key]:
                raise ValueError("Unmatched handover: " + key)
        row["parent_suffix_points"] = (
            sum(d["points"] for d in parents[0]["rounds"][5:]) / 4
        )
        paired.append(row)
    return dict(
        protocol=rows[0]["protocol"],
        scoring=rows[0].get("scoring", "5.0"),
        proposed_window=[65, 75],
        per_run=points,
        median=median(points),
        observed_range=[min(points), max(points)],
        in_window=65 <= median(points) <= 75,
        evidence_sha256=digest(rows),
        independent_runs=rows,
        matched_suffixes=paired,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("runs", nargs=5, type=Path)
    parser.add_argument("--suffix", nargs="*", type=Path, default=[])
    args = parser.parse_args()
    write(args.out, batch(args.runs, args.suffix))
