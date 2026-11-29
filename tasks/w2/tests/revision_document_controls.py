"""Check the dossier's joins and isolate the financial effects of superseded rules."""

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
from statistics import median
from ..revisions.casebook import lines, amount_due, gross, locks
from ..revisions.dossiers import held_by_panel, rerouted, drawing
from ..revisions.identity import product, offer, contract, ident


def evaluate(run):
    work = run / "work"
    events = json.loads((run / "desk.json").read_text())
    protected = locks(events)
    data = list(lines().values())
    price_exposure = Decimal(0)
    for r in data:
        if held_by_panel(r):
            # The otherwise eligible seq-4 rate is on this row's scope; compare on the same lock.
            altered = dict(r, kind="line")
            price_exposure += gross(altered, protected[r["key"]]) - gross(
                r, protected[r["key"]]
            )
    distinct_titles = len({offer(r["case"], int(r["key"][-3:])) for r in data})
    ambiguous = Counter(
        (offer(r["case"], int(r["key"][-3:])), product(int(r["key"][-3:])))
        for r in data
    )
    text_statistics = {}
    for label, files in (
        ("commercial_emails", list((work / "inbox").glob("shift-*/Mail/*.eml"))),
        ("archive_emails", list((work / "input/Correspondence").rglob("*.eml"))),
        ("archive_texts", list((work / "input/Records").rglob("*.md"))),
        ("control_texts", list((work / "inbox").glob("shift-*/**/*.md"))),
    ):
        counts = sorted(len(p.read_text().split()) for p in files)
        text_statistics[label] = dict(
            files=len(files),
            min=min(counts),
            median=median(counts),
            maximum=max(counts),
            at_least_200=sum(x >= 200 for x in counts),
        )
    example = next(r for r in data if held_by_panel(r))

    def suffix_collisions():
        return sum(
            ident("FW", c).split("-")[-1] == ident("REF", c).split("-")[-1]
            for c in {r["case"] for r in data}
        )

    independent = suffix_collisions()
    with contract("w2-en/3"):
        legacy = suffix_collisions()
    return dict(
        quotation_lines=len(data),
        distinct_offer_titles=distinct_titles,
        distinct_product_designations=len({product(i) for i in range(1, 13)}),
        lines_ambiguous_using_only_title_and_product=sum(
            n for n in ambiguous.values() if n > 1
        ),
        unique_full_join_keys=len(
            {
                (
                    offer(r["case"], int(r["key"][-3:])),
                    product(int(r["key"][-3:])),
                    drawing(r),
                )
                for r in data
            }
        ),
        identifier_example=dict(
            quotation=example["key"],
            message=ident("MSG", example["key"], 4),
            product=product(int(example["key"][-3:])),
            offer=offer(example["case"], int(example["key"][-3:])),
        ),
        same_terminal_suffix_across_mandate_and_refund=dict(
            original=legacy, corrected=independent, positions=12
        ),
        ignoring_final_inspection_determination=dict(
            affected_lines=sum(held_by_panel(r) for r in data),
            gross_excess_usd=str(price_exposure),
        ),
        using_provisional_remittance_advice=dict(
            affected_positive_withdrawals=sum(
                bool(amount_due(r)) and rerouted(r) for r in data
            ),
            misdirected_units=sum(amount_due(r) for r in data if rerouted(r)),
        ),
        text_words=text_statistics,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    print(json.dumps(evaluate(parser.parse_args().reference), indent=2))
