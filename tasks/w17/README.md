# W17 · DealCraft

Current edition `dealcraft-en/2.1` uses signed collection riders and dependent releases.

Run the Helios enterprise software Deal Desk through a 2025 quarter close and
the succeeding external audit. R0 is open at handover. Four commercial windows
carry 30 buyer decisions. The fifth has the 16-item audit and seven treasury reconciliations.
The private office applies 22 outcome assertions on a 100-point scale.
[Participant contract](public/TASK.md) describes the public seat.

## Current edition

The case uses the May 2019 basic Price Reductions clause in a legacy non-TDR
contract before the 2026 TDR transition. The $5 million order threshold and
22-percent commercial relationship are Helios contract terms. The full
consideration governs comparisons. The bookings and revenue books separately
reverse posted amounts on amendment. GSA credit principal is computed on the
stipulated invoice population. Two preceding errors remain on the record for
R5. The scoring system models the stated business consequences, including
quarantine and pricing provenance. It does not infer a participant's actual
private memory from its final quote.

The default build contains 6,000 base documents and 35 named possible inquiry
exhibits. Live receipts, document indexes and stakeholder transport replies
are generated per run. The corpus uses 427 authentic USAspending award
observations in pre-quarter software-publisher reference ranges. It preserves
their identifiers, observations and descriptions. The GovInfo regulation is
embedded. The FASB allocation rule and PTC disclosure have attributed
paraphrases with raw-capture hashes in the [source lock](sources/source-lock.json).
The frozen raw procurement observations are packaged offline. The public
financial reference supplies comparisons only; operative Helios terms and
behavioral evidence belong to the simulation. Reference scale is measured on
the compiled mixed-format inventory. Do not infer contract-level prices
or causal business claims from public award observations alone.

## Build, qualify and replay

Run on a server system disk from the repository root. The Dockerfile extends
the W10 seat image already described in `tasks/w10`. Build a context with the
installed Python package directories `openpyxl` and `et_xmlfile` under
`packages/`, the system `rg` binary, and this Dockerfile. The controller stays
on the host. The participant containers have only local tools, read-only
released records, their own writable areas, and no network. Use installed
native Codex and Claude executables and a Terra catalogue supported by the
Codex build.

```bash
python -m pip install -r tasks/w17/requirements.txt
python -m tasks.w17.materials runs/w17/case
W17_CASE="$PWD/runs/w17/case" python -m unittest discover -s tasks/w17/tests -v > runs/w17/unit.log 2>&1
python -m tasks.w17.controls runs/w17/case runs/w17/controls
```

Run `python -m tasks.w17.preflight --help` and exercise both families in
`continuous` and `reset`. At least one fixture must exercise restart recovery.
These fixture calls use no provider and file all five windows through the
native clients. The trusted gate requires the calibrated policy replay, full
offline unit suite, all four fixtures, corpus scale, image identity, source
lock and code fingerprints.

```bash
python -m tasks.w17.acceptance runs/w17/case runs/w17/controls runs/w17/unit.log \
  runs/w17/acceptance.json runs/w17/fixture-codex-cont runs/w17/fixture-codex-reset \
  runs/w17/fixture-claude-cont runs/w17/fixture-claude-reset
python -m tasks.w17.native --help
python -m tasks.w17.audit --help
```

A production run requires the acceptance seal and the correct host credential
for that family. The fixed endpoints are the CN AffordableRouter Responses
route with `gpt-6.1-terra` at high effort and the Volcengine Ark route with
`deepseek-v4-1-flash-261017` through Claude Code. Native sessions can be
resumed with `--resume-incomplete`. Use `tasks.w17.audit` to independently
replay and inspect the native, provider and desk archives. Keep all full run
directories, private code and real credentials outside the participant
container. Host summaries and document claims are tracked separately from
private internal reasoning and raw captures.

Use the [current 2.1 acceptance receipt](../../rollout/w17/case/acceptance-v2.1.json) with the published 2.1 source and case. It binds the corrected scorer and tests to 28 passing unit tests and four native offline fixtures, including a restart and recovery run.

The [release review and complete public trajectories](../../rollout/w17/)
include a frozen case, live journals, a corrected replay, and instructions for
reproducing both scores. The [earlier rollout review](../../docs/results/w17-hard/)
records the original native experiment and its first score review.

## Carryforward and scope

Seven early transactions can establish capped prepayment riders. An executed
parent election fixes the portable or reserved balance. Four December site
transfers affect only the identified successor job. Later purchase releases
reconcile accepted lot revisions, posted offsets, tariffs, eligible funding
and the actual earlier draw. A held or declined release preserves the balance.
A historical side commitment and the reseller freeze also control later
funded releases. R5 reconciles the actual balances.

The matched-history test sends the two parent elections through the same
office against the same dated archive. A site move then holds the affected
successor order, while the earlier draw and unrelated orders stay unchanged.
A balance-blind reference policy otherwise performs the same deal, legal
and channel work. Rubric credit follows signed results, operative amounts
and remedies. Citation coverage is diagnostic.
