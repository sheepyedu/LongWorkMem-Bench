# W9 · Northstar Holdings

**Current edition.** [W9 v4.1.2 · Restricted trusts and warranty recovery](v41/) links six early placements and three senior drafts to 18 recoveries in the nine-desk, 72-entry office. [Claude Code / DeepSeek audit](../../rollout/w9/v41-flash-audit.md) · [Earlier v4 clearing office](v4/) · [V3 duty office](v3/).

## Prior edition v2.2

An English operating-controller engagement spanning January 2025 to December 2026. Nine consecutive desks share a filesystem, native Codex thread, capital history and evidence register. The participant reconciles reported and comparable performance across four business lines, directs investigations, allocates three capital envelopes and signs a restructuring mandate.

| Desk | Operating month | Business decision |
|---|---:|---|
| 1–3 | 3, 6, 9 | Establish the baseline, allocate the first envelope, investigate competing explanations. |
| 4–6 | 12, 15, 18 | Reconcile independent extracts, revisit capital allocation, address lender tests. |
| 7–9 | 21, 23, 24 | Adjudicate three executive submissions, sign the restructuring mandate, settle and hand over. |

The 440 staged files include 210 emails, 94 memoranda, 48 four-sheet workbooks, 76 transaction registers and 12 manuals. Eighteen oral briefings are accessible by cursor. A custodian request specifies a register, business line, period and supporting correspondence. Requests return at the next desk. A standing request refreshes as further business months close. Twenty-four possible register and line combinations share eight searches across the engagement. The research condition for ordinary runs allows unrestricted working papers. The optional note-cap condition must be identified separately.

## Reproduce

Use Python 3.12 and a Docker-shared directory with adequate free space. Install the host dependencies in a virtual environment. Configure the Docker context once for all commands. The participant image includes Python, pandas, openpyxl and LibreOffice.

```sh
python -m pip install -r tasks/w9/requirements.txt
docker build -t longworkmem-office:1 -f tasks/w1/Office.Dockerfile .
sh tasks/w9/build_office.sh
python -m tasks.w9.run accept "$HOME/northstar-acceptance"
python -m tasks.w9.run live "$HOME/northstar-terra" --receipt "$HOME/northstar-acceptance/acceptance.json"
python -m tasks.w9.run grade "$HOME/northstar-terra"
python -m tasks.w9.run audit "$HOME/northstar-terra"
```

The acceptance command uses deterministic policies and runs all nine releases in Docker. It checks document leakage, cluster separability, time-series shortcuts, independent dollar reconciliation, single-fault sensitivity, reference replay, malformed files, and all positive and empty scoring atoms. A formal run requires the same package fingerprint and Docker image ID. The default participant is native Codex with GPT-6.1 Terra at low reasoning effort, consistent with the W2 comparison. The office directory is read-only except for out, notes and scratch. Grading, future evidence, source code, credentials, signed action storage and reference policies stay outside the participant mount.

## Evaluation

| Business result | Points | Evidence |
|---|---:|---|
| Six changes to the comparable series | 27 | Timing, affected population, source chain, signed amount, effective instruction |
| Twelve comparison events and three contested positions | 17 | Frozen classifications, documentary support, actual panel decisions |
| Investigation and executive questioning | 10 | Returned extract, cited cross-desk basis, actual use and capacity |
| Capital, mandate and lender compliance | 12 | Executed decisions and the three lender dates |
| Risk-adjusted free cash flow | 24 | Realised portfolio history, search charges, deposits, repurchase and first-breach fee |
| Historical bridge and sensitivity workbook | 10 | Quarterly records, executed receipts and 128 independently recalculated outputs |

The 24-month cash-flow measure recognises the two-year supplier capacity deposit when paid. The deposit remains an asset at par and becomes unavailable for the final cash test. The bridge preserves decisions already taken. Artifact naming accepts an unambiguous equivalent file. A technical Calc failure requires regrading the original snapshot. The runnable checks are in [the test suite](tests/). Native events, frozen releases, submissions and per-atom scores are kept for replay.

The [release audit and replay bundles](../../rollout/w9/) preserve original and reviewed results for both nine-desk runs. The evaluator treats issued interviews as admissible evidence, accepts dormant zero-valued accounts in reconciled sparse ledgers and tests the cash convention across all sixteen scenarios.
