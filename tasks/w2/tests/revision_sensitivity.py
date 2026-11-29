"""Change precisely one published premise and measure the downstream cash exposure."""

import argparse
import json
from decimal import Decimal
from pathlib import Path
from ..revisions.casebook import (
    lines,
    locks,
    port_entries,
    open_rate,
    already,
    reversed_cash,
    eligible,
    REOPEN,
    rounded,
)
from ..revisions.scoring import choices


def compare(events):
    protected = locks(events)
    spent = reversed_cash(events)

    def package(q, final, method):
        vals = {}
        for k, r in lines().items():
            variable = r["case"].endswith("-B") and r["sku"] == "MAT-0012"
            qty = q if variable else r["qty"]
            old = (
                min(qty, protected.get(k, 0))
                if method != "replace protected stock"
                else 0
            )
            rate = (
                r["amended"]
                if method == "take latest price regardless of authority"
                else open_rate(r)
            )
            if final and k == REOPEN and method != "ignore limited reopening":
                rate = Decimal("0.24") * r["pack"]
            rest = qty - old
            dues = sum(value for _, value in port_entries(r))
            gross = rounded(
                old * r["old"] / r["pack"]
                + max(
                    r["floor"],
                    rest * rate / r["pack"] - max(0, rest - r["tier"]) * r["rebate"],
                )
                + r["freight"]
                + (0 if method == "ignore port vouchers" else dues)
            )
            credit = (
                r["credit"]
                - already(r)
                - (0 if method == "ignore posted withdrawals" else spent[r["bank"]])
            )
            ok = eligible(r["case"], events, 7)
            vals[k] = (
                ok,
                gross,
                min(gross, credit),
                max(0, gross - credit) if ok else 0,
            )
        pairs, sums = choices(events, vals)
        return vals, pairs, str(sum(sums[c] for c in pairs[0]))

    output = []
    for q, final in ((1200, False), (1200, True), (900, True)):
        ref, best, total = package(q, final, "reference")
        for method in (
            "replace protected stock",
            "take latest price regardless of authority",
            "ignore port vouchers",
            "ignore posted withdrawals",
            "ignore limited reopening",
        ):
            mixed, pairs, amount = package(q, final, method)
            output.append(
                dict(
                    quantity=q,
                    after_reopening=final,
                    changed_premise=method,
                    pricing_lines_changed=sum(mixed[k][3] != ref[k][3] for k in ref),
                    reference_pairs=best,
                    observed_pairs=pairs,
                    reference_total=total,
                    observed_total=amount,
                    delta_usd=str(Decimal(amount) - Decimal(total)),
                )
            )
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("reference_run", type=Path)
    print(
        json.dumps(
            compare(
                json.loads((p.parse_args().reference_run / "desk.json").read_text())
            ),
            indent=2,
        )
    )
