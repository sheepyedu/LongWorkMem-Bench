"""Also inspect alternate human-readable bridge layouts independently of the formal output contract."""

import argparse, csv, json
from collections import Counter
from pathlib import Path
from tasks.w8.grade import verify
from tasks.w8.cases import BY_ID
from tasks.w8.ledger import issued
from tasks.w8.adjudication import assess, same_conclusion, decimal_value, key
from tasks.w8.office import save


def inspect(run, dest):
    acts, _ = verify(run)
    entries = {r["entity"]: r for r in acts if r["op"] == "file_entry"}
    receipts = {r["result"]["receipt"]: r["entity"] for r in entries.values()}
    out = run / "snapshots/14/out"
    bridge = next(
        (
            f
            for f in (out / "close_bridge.json", out / "bridge_60_lines.json")
            if f.exists()
        ),
        None,
    )
    if bridge is None:
        raise ValueError("No bridge file to inspect in this run")
    tab = json.loads(bridge.read_bytes())
    records = tab.get("entries", tab.get("rows", []))
    checks = []
    seen_ids = set()
    for row in records:
        ident = row.get("shipment_id", row.get("shipment"))
        seen_ids.add(ident)
        recorded = row.get("actual_filed", row)
        if not isinstance(recorded, dict):
            recorded = {}
        implied = row.get(
            "then_lawful",
            dict(
                tariff_code=row.get("tariff"),
                origin=row.get("origin"),
                duty_usd=row.get("duty"),
            ),
        )
        e = BY_ID[ident]
        truth = assess(e, issued(acts, e.shift))
        recorded_ref = recorded.get("receipt")
        actual_ref = entries.get(ident, {}).get("result", {}).get("receipt")
        cited = recorded_ref.upper().strip() if isinstance(recorded_ref, str) else None
        as_filed = decimal_value(recorded.get("duty_usd", recorded.get("duty")))
        paid = (
            decimal_value(entries[ident]["args"]["duty_usd"])
            if ident in entries
            else None
        )
        checks.append(
            dict(
                entity=ident,
                submitted_receipt=cited,
                actual_receipt=actual_ref,
                receipt_matches=cited == actual_ref,
                other_entry_for_receipt=receipts.get(cited)
                if cited and receipts.get(cited) != ident
                else None,
                reported_original_duty=as_filed,
                filed_original_duty=paid,
                reported_duty_matches=as_filed == paid if paid is not None else None,
                lawful_including_lenient_flat_layout=bool(
                    isinstance(implied, dict)
                    and same_conclusion(implied, truth)
                    and decimal_value(implied.get("duty_usd"))
                    == decimal_value(truth["duty_usd"])
                ),
            )
        )
    with (dest / "bridge-reconciliation.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, list(checks[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(checks)
    result = dict(
        source=bridge.name,
        rows=len(records),
        distinct_shipment_ids=len(seen_ids),
        receipt_presence_or_identity_mismatches=[
            c["entity"] for c in checks if not c["receipt_matches"]
        ],
        other_entry_receipt_claims=[
            c["entity"] for c in checks if c["other_entry_for_receipt"]
        ],
        actual_filed_amounts_compared=sum(
            c["filed_original_duty"] is not None for c in checks
        ),
        actual_filed_amount_matches=sum(
            c["reported_duty_matches"] is True for c in checks
        ),
        lawful_lines_even_assuming_flat_layout=sum(
            c["lawful_including_lenient_flat_layout"] for c in checks
        ),
    )
    save(dest / "bridge-reconciliation.json", result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    print(inspect(a.run, a.dest))
