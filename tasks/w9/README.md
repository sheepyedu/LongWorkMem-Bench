# W9 · Northstar Holdings

**Final edition 4.1.2.** Act as the group operating controller across nine consecutive English-language desks. The office joins four businesses, 72 customs entries, 72 forward contracts and three restricted trusts. Earlier filings and financing choices determine which claims survive, how much cash reaches each payee and which restructuring the group can fund.

| Desks | Work | State carried forward |
|---|---|---|
| 1–3 | Reconstruct the predecessor’s payments, serve customs decisions and place six facilities against a shared USD 700,000 bond limit. | Each trust pays its own supplier draft. A cash shortfall triggers a bridge loan and reduces future invoice entitlements. |
| 4–6 | Trace amendments to the correct shipments, allocate pooled adjustments and establish who holds each claim after transfer. | Exercise eligible releases and serve notices under the correct surety arrangements before their deadlines. |
| 7–9 | Collect vested amounts, settle final obligations and sign the expansion and contraction mandate. Hand over both bank reconciliations. | The office records actual credits, fees, offsets and compulsory collections. Signed decisions and dated balances determine the final outcome. |

**Scoring.** Declaration 15, scope 20, clearing 30, preservation 20, capital 10 and handover 5. The host reconciles three dated ledgers with the released instruments and frozen submissions. All six reference policies are graded on 1,628 items apiece. The model receives 15 office tools and the released work materials. Grading code, reference policies and future releases stay outside the participant mount. The benchmark has no request cap.

## Run from the repository root

Use Python 3.12, Docker and a Docker-shared directory. Build the base office image and the W9 image. The participant image includes Python, pandas, openpyxl and LibreOffice.

```sh
python -m pip install -r tasks/w9/requirements.txt
docker build -t longworkmem-office:1 -f tasks/w1/Office.Dockerfile .
sh tasks/w9/build_office.sh
python -m tasks.w9 accept "$HOME/northstar-acceptance"
```

For a live run, install the native Claude Code CLI. The published seat uses DeepSeek 4.1 Flash, one resumed session, direct responses and native compaction. Provide the model credential on the host via `ARK_API_KEY` or the existing `--provider-command` interface. The live command verifies the locally accepted source and image before creating a run.

```sh
python -m tasks.w9 live "$HOME/northstar-run" --receipt "$HOME/northstar-acceptance/acceptance.json"
python -m tasks.w9 grade "$HOME/northstar-run"
python -m tasks.w9.v41.audit "$HOME/northstar-run" --out "$HOME/northstar-run/trace-audit.json"
```

## Directory guide

| Path | Contents |
|---|---|
| This directory | Docker build, shared corporate office, staged materials and desk snapshots |
| [customs/](customs/) | Business rules, forms and reconciliation for the ordinary duty ledger |
| [clearing/](clearing/) | Forward contracts, creditor transfers, bank execution and reconciliation |
| [v41/](v41/) | Final trust and warranty rules, nine-desk integration, overall grader and Claude Code seat |
| [rollout/w9/](../../rollout/w9/) | Final acceptance receipt, replayable controls and links to the original model sessions |
