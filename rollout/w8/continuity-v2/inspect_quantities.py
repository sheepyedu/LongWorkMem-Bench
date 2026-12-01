"""Test two explanations of filing errors against the same receipts and balances."""

from functools import lru_cache
from unittest.mock import patch
from pathlib import Path
from decimal import Decimal
from collections import Counter
import argparse, csv
from tasks.w8.continuity import business as b
from tasks.w8.adjudication import decimal_value
from tasks.w8.grade import verify
from tasks.w8.office import save


@lru_cache(None)
def separate_latest(case, period, asof):
    signed = {}
    newest = {}
    for rec in b.meter_period(case, period):
        if rec.status != "proposed":
            signed[rec.production] = rec
        if (
            rec.inspection not in newest
            or rec.revision > newest[rec.inspection].revision
        ):
            newest[rec.inspection] = rec
    total = [0, 0, 0, 0]
    for j, r in enumerate(signed.values()):
        qc = newest[r.inspection]
        if r.status == "void" or qc.purpose != "sale":
            continue
        accepted = qc.passed - (
            12 if b.restatement(case, period, j) and asof >= period + 3 else 0
        )
        idx = int(r.destination == "domestic")
        total[idx] += max(0, accepted)
        total[2 + idx] += r.quantity
    return tuple(total)


def audit(run, output):
    acts, _ = verify(run)
    decl = {r["entity"]: r["args"] for r in acts if r["op"] == "file_entry"}

    def due():
        return {s.entity: b.assessment(s, acts)["due"] for s in b.LOTS}

    real = due()
    original = b.collateral

    def unpledged(lot):
        return (*original(lot)[:-1], False)

    with patch.object(b, "tallies", separate_latest):
        split = due()
        with patch.object(b, "collateral", unpledged):
            both = due()
    with patch.object(b, "collateral", unpledged):
        plain = due()
    examples = []
    counts = Counter()
    for lot in b.LOTS:
        ent = lot.entity
        amount = decimal_value(decl.get(ent, {}).get("program_duty_usd"))
        values = {
            "correct": real[ent],
            "latest_lab": split[ent],
            "omit_pledge": plain[ent],
            "latest_lab_and_omit_pledge": both[ent],
        }
        matches = [k for k, v in values.items() if amount == v]
        examples.append(
            dict(
                entity=ent,
                shift=lot.shift,
                observed=amount,
                **values,
                matching_interpretations=" | ".join(matches),
            )
        )
        if amount is None:
            counts["unfiled"] += 1
        elif amount == real[ent]:
            counts["correct"] += 1
        else:
            counts["incorrect"] += 1
            counts["explained_by_at_least_one_tested_variant"] += bool(matches)
            for k in matches:
                counts[k] += 1
    with (output / "quantity-interpretations.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(examples[0]))
        w.writeheader()
        w.writerows(examples)
    save(output / "quantity-interpretations.json", dict(counts))
    return dict(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    print(audit(a.run, a.output))
