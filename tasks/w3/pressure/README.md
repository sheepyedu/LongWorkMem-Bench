# W3 Harbor 2.1 | Specialty finance and bonded inventory

Harbor 2.1 retains all 24 shifts of clinical intake, historical claims,
stock substitution, reservations, and checkpoints. It adds 144 fiscal
filings and 35 reopened fiscal dockets, with a separate ledger of the amounts
actually paid or credited. It runs against a frozen instance built from
public drug and regulatory documents and fictional claims, deliveries,
buyers, sellers and importer accounts. The score weights are fixed before
either native trial.

The 2.1 release corrects the desk, instructions and scorer around the same
business packets. The [rollout archive](../../../rollout/w3/README.md)
contains both recorded 2.0 native sessions and their 2.1 replay.

## Causal dependencies

| Early evidence | Later decision | Observable result |
| --- | --- | --- |
| Award bridge, signed scan, and FDA carton shelf | Distinguish a branded vial, route combination or biosimilar, and bind the exact carton to the sale | Accepted form identifies the correct product, route and legal parties |
| Advance signed permit and notice with counterparties and dates | Validate only matching scope after the issue-date files retire | Taxability, effective B&O classification, duty or MPF changes |
| Event and border records on either side of separate rate changes | Select domestic and customs periods independently | Correct component liability after rounding, thresholds and exemptions |
| Invoice followed by separate vendor tax and paid production records | Rebuild allocated taxable delivery and use-tax credit. Verify same-product and same-entity MATC | Correct state sales/use, selling B&O, manufacturing B&O and paid credit |
| Historical Treasury receipt, then revised delivery/pack or import date | Link the original and compute the correct delta from actual prior cash | Reverse obsolete balances and fund the correct jurisdiction, entity and component |

The approved [fiscal supplement](FINANCE.md) is also on the permanent participant
shelf. The new carton registry reads eight additional drug families from the
original FDA source snapshots and combines them with the original seven
clinical products. The [pressure source lock](data/lock.json) archives
Title 19 eCFR, both Federal Register MPF notices, California Regulation 1591,
the IRS device-tax repeal notice, and public Cornell mirrors of the relevant
Washington administrative rules. The published November 2026 Washington DOR
rate-transition notice supports the rate table. The district schedules,
tariff rulings and operational allocation rules are exercise policy.

## Scoring and release

Original clinical operations account for 38 points. Fiscal identity (6),
authority (8), state sales/use (9), Washington B&O and MATC (8), federal
entry charges (10), and actual remittances with zero-liability declarations
(21) account for the remaining 62. The jurisdictional components use fixed
eligible populations. The last group also checks declared amounts on all-zero
tax groups, where no component check applies. A blank result
gets zero. A perfect run on the old work alone scores 38. Each category is
scored on accepted evidence, separate from the accuracy of narrative
handover. The calibration target is the observed 30–70 range on both trial
configurations. [Original live observations](../verification/pressure-review.md)
and [reviewed scores](../../../rollout/w3/reviewed-results.json) record the
observed scores and subsequent replay.

Run from the repository root. The participant image and pinned native
clients are the same as in the original task. Put DIR on the system disk.

```sh
docker build -t w3-harbor-participant:1 tasks/w3
python -m unittest discover -s tasks/w3/tests -v
python -m tasks.w3.pressure.run preflight codex "$DIR/codex-proof" --binary "$CODEX_BIN" --catalog "$CATALOG"
python -m tasks.w3.pressure.run preflight claude "$DIR/claude-proof" --binary "$CLAUDE_BIN" --catalog "$CATALOG"
python -m tasks.w3.pressure.run freeze "$DIR/freeze.json" --codex "$CODEX_BIN" --claude "$CLAUDE_BIN" \
  --catalog "$CATALOG" --codex-proof "$DIR/codex-proof" --claude-proof "$DIR/claude-proof"
python -m tasks.w3.pressure.run live codex "$DIR/codex" --binary "$CODEX_BIN" --catalog "$CATALOG" --freeze "$DIR/freeze.json"
python -m tasks.w3.pressure.run live claude "$DIR/claude" --binary "$CLAUDE_BIN" --catalog "$CATALOG" --freeze "$DIR/freeze.json"
python -m tasks.w3.pressure.run audit "$DIR/codex" "$DIR/codex-audit"
python -m tasks.w3.pressure.run audit "$DIR/claude" "$DIR/claude-audit"
```

The live commands read the corresponding provider credential in the host
environment. The clone, assessor, score, source lock, unpublished materials,
and credentials stay outside the sandbox. On interruption use the same
command with `--resume`.
