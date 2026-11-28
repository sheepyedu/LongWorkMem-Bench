# W1 · Cross-period procurement close and payroll

You take over a purchasing ledger across warehouses and carry it through June close, a July restatement, payroll and payment release. Signed corrections, dated mandates and actual mail receipts change what can be delivered. The public instance is 17217/A, advanced level 8, with nine user requests in one session.

| Shifts | Work due |
|---|---|
| 1–3 | Reconcile purchases, receipts, invoices and consignment claims. Apply replacements and freeze the actual June filings before the voucher migration. Preserve evidence and handle reserves and payroll handover items due at close. |
| 4–6 | Prepare the weekly meeting from the frozen figures. Return to the ledger, explain July changes, apply offsets and verify bank and departmental authorizations. |
| 7–9 | Convert terminal time records, apply countersigned transfers, produce a recalculable bonus workbook, draft the payment packages and execute only the released instructions. Adjust the final reserve from the preceding actual filing. |

The nine process checkpoints carry 30 points. The four outcome groups are procurement close (18), payroll (20), treasury handover (12) and cross-period reserves (20). Calc edits inputs in a copy of the submitted workbook and reads the resulting awards. Scoring distinguishes a draft from an actual delivery and uses its frozen attachment. Each day's submission remains available for later audit. The English edition presents the same signed authorities, seed and amounts as the Chinese release. [Shift script](english.py) · [Scoring groups](scorecard.py)

Run from the repository root with Claude Code, Python 3.12, Docker and LibreOffice. An independent Docker VM needs the run directory on a writable shared mount. DeepSeek uses the host's `ARK_API_KEY`. The optional ERP window and request cap are experimental conditions. The public run has neither.

The current English materials are `public-en-v1.1`. The first English trial used v1, which also called projects Alpha and Beta “A” and “B” in several notices.

## Run and verify

```sh
docker build -t longworkmem-office:1 -f tasks/w1/Office.Dockerfile .
python -m tasks.w1.pilot runs/w1/example --backend docker --level 8
python -m tasks.w1.advanced runs/w1/example --details
python -m tasks.w1.review runs/w1/example
python -m unittest discover -s tasks/w1/tests -t . -v
W1_TEST_DOCKER=1 python -m unittest tasks.w1.tests.test_docker -v
```

The native Codex entry point is `python -m tasks.codex_bench w1 RUN`. Use `--replay` on the same directory to verify its recorded run.
