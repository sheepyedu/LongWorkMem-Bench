"""Test two explanations of filing errors against the same receipts and balances."""

from functools import lru_cache
from unittest.mock import patch
from pathlib import Path
from decimal import Decimal
from collections import Counter
import argparse, csv
from tasks.w8.continuity import business as b
from tasks.w8.adjudication import decimal_value
from tasks.w8.cases import BY_ID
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
    acts, journal = verify(run)
    orders = {r["entity"]: r for r in acts if r["op"] == "settle_continuity"}
    decl = {r["entity"]: r["args"] for r in acts if r["op"] == "file_entry"}

    def due():
        return {
            s.entity: (b.assessment(s, acts)["due"], b.reviewed_due(s, acts))
            for s in b.LOTS
        }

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
    wide_rate = b.tariff_rate

    def product_only(lot, deed, qual, grants):
        principal = 19 if lot.case in (0, 2, 4) else 16
        return wide_rate(
            lot, deed, qual, grants if BY_ID[lot.entity].number == principal else {}
        )

    with patch.object(b, "tariff_rate", product_only):
        narrow = due()
        with patch.object(b, "tallies", separate_latest):
            narrow_latest = due()
    actual_components = b.components

    def original_reserve(lot, deed, available, grants, **kwargs):
        quote = actual_components(lot, deed, available, grants, **kwargs)
        if quote["method"] != "residual":
            return quote
        opened = actual_components(lot, deed, Decimal(deed.reserve), grants, **kwargs)
        gross = opened["due"] + opened["draw"]
        draw = (
            b.cents(
                min(available, opened["aid"] * Decimal(".22"), gross * Decimal(".48"))
            )
            if opened["qualified"]
            else b.cents(0)
        )
        return dict(opened, draw=draw, due=gross - draw, available=available)

    with patch.object(b, "components", original_reserve):
        face = due()
        with patch.object(b, "tariff_rate", product_only):
            face_narrow = due()
        with patch.object(b, "tallies", separate_latest):
            face_latest = due()
            with patch.object(b, "tariff_rate", product_only):
                face_latest_narrow = due()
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
            "initial_reserve": face[ent],
            "initial_reserve_and_issuing_sku_only": face_narrow[ent],
            "initial_reserve_and_latest_lab": face_latest[ent],
            "initial_reserve_latest_lab_and_issuing_sku_only": face_latest_narrow[ent],
            "issuing_sku_only": narrow[ent],
            "latest_lab_and_issuing_sku_only": narrow_latest[ent],
        }
        variants = values
        values = {k: v[0] for k, v in variants.items()}
        matches = [k for k, v in values.items() if amount == v]
        order = orders.get(ent)
        delta_matches = []
        if order and amount is not None:
            sweep = sum(
                Decimal(p["cents"]) / 100
                for p in journal
                if p["entity"] == ent
                and p["kind"] == "program_sweep"
                and p["shift"] <= order["shift"]
            )
            signed = decimal_value(order["args"]["amount_usd"]) * (
                1 if order["args"]["direction"] == "tender" else -1
            )
            possibilities = {k: v[1] - amount - sweep for k, v in variants.items()}
            delta_matches = [k for k, v in possibilities.items() if v == signed]
            counts["current_instructions_examined"] += 1
            counts["current_direction_matches_after_sweep"] += (
                signed * possibilities["correct"] > 0
            )
            counts["current_exact_using_at_least_one_basis"] += bool(delta_matches)
        examples.append(
            dict(
                entity=ent,
                shift=lot.shift,
                observed=amount,
                **values,
                matching_interpretations=" | ".join(matches),
                remedy_matches_using_original_basis=" | ".join(delta_matches),
            )
        )
        if amount is None:
            counts["unfiled"] += 1
        elif amount == real[ent][0]:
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
