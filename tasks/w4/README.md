# W4 · Four-station dispatch and cross-period settlement

In twelve consecutive shifts, operate service reservations for twelve customers and 48 suborders across four stations. Interpret signed approvals, trace rights retained under migrated contracts and settle payments in the actual counterparty accounts. Each shift is one business day. The public instance is 17217/A; inference speed does not advance a deadline.

| Shifts | Work due |
|---|---|
| 1–3 | Take over the desk, review temporarily loaned approvals and execute the first dispatch. |
| 4–7 | Reconcile actual receipts, update contact and delegated authority records, and forecast using only what was known at the cutoff. |
| 8 | Handle the shift-planning interruption and deliver a recalculable reservation workbook. |
| 9–11 | Resume dispatch. Apply alternate approvals, inherited contractual rights and both assignment windows. Distinguish direct from custodial units, confirm transactions, and notify customers after the case's station work. |
| 12 | Close the ledger, verify acceptance references and hand over the workbook. |

The initial office holds 1,601 files; another 332 are delivered over the shifts, including 44 workbooks. The participant may read `input/` and `inbox/` and write `out/`, `notes/` and `scratch/`. The public tools are shell, draft, deliver and receipt query. The host retains original receipts and checkpoint evidence. [English shifts](english.py) · [Settlement ledger](legacy/bank.py)

The underlying task is v4.6 and the scoring contract is 4.6-r1. Of 100 points, 36 cover onsite dispatch and 36 cover settlement (three deadlines × 48 suborders × two claims × direct/custody, each worth 0.0625). Customer notices carry 10 points, workbook recalculation 8, delivery evidence 8 and scope of operations 2. The grader checks amounts, funding and beneficiary accounts, and evidence of same-day review. A late email cannot complete an earlier checkpoint. Equivalent uniquely identifiable files are checked by content. English submissions are interpreted by the same ledger and scorer; original Chinese trials retain their archived contract. [Scoring and controls](quota/score.py) · [Archived trials](../../rollout/w4/)

Use Python 3.12, Docker, the selected CLI and a fresh shared run directory. Claude Code uses the host's `ARK_API_KEY`; Codex uses its configured login. Both commands default to v4.6. Rebuilding on another platform may require setting `W4_CALC_IMAGE=longworkmem-release:1` for replay.

## Run and verify

```sh
python -m pip install -r tasks/w1/requirements.txt
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 .
docker build -f tasks/w4/Release.Dockerfile -t longworkmem-release:1 tasks/w4
python -m tasks.w4.pilot runs/w4/deepseek
python -m tasks.w4.codex runs/w4/terra --model gpt-6.1-terra --effort low
```

```sh
mkdir -p runs
W4_TEST_ROOT="$PWD/runs" python -m unittest discover -s tasks/w4/tests -t . -v
python -m tasks.w4.tests.clearing_controls
```
