# W9 v4 · Northstar Holdings clearing and restructuring

The group controller inherits 72 forward duty contracts attached to the existing 72 customs entries. The original tariff, corporate operating books and six product families continue through the same nine English-language desks. Each forward has its own beneficiary ledger. An accepted instruction, an in-flight transfer and cash at the beneficiary are different states. The ordinary and supplemental duty books both affect the corporate bank and its binding restructuring decision.

| Desks | Business work | What carries forward |
|---|---|---|
| 1–3 | Match manufacturing, inspection and service records to signed riders. Reconcile predecessor cash and standing advances. Sign valuations, clear the monthly book and arrange six facilities against one underwriting line. | Pending orders that mature, beneficiary balances, collection fees, actual pledges and unused headroom. |
| 4–6 | Reassess warrants, split pool costs by weight, resolve a subsequently executed adjustment, check the prospective creditor and exercise signed releases. | A signed novation transfers future increases. Previous payments, including compulsory collections, stay on their actual accounts. |
| 7–8 | Reallocate revoked memberships, apply individual allowances, process a subsequent partial reinstatement, exercise mature setoffs and settle before the restructuring signature. | Available cash, unused guarantees and legitimate recovered amounts determine the expansion premium. |
| 9 | Hand over both the ordinary duty history and the clearing history. | The bank separately records payments, debt offsets, recovery charges and collection fees. |

The case includes 18 within-family matched pairs. Six isolate the served rider version, six distinguish an outstanding order from a cleared payment, and six distinguish a mature note from a later-maturing note. The remaining 36 contracts provide additional states and counterparties. Signed corrections can alter all surviving members' shares of a single tranche. The test cases independently change a single source field and check which dollar balances move.

## Scoring

| Outcome | Weight | Frozen evidence |
|---|---:|---|
| Ordinary customs declarations | 15 | Signed opening and current entries, parcel amounts and deposited cash. |
| Initial and revised lawful scope | 20 | Two operative valuations for each of 72 forward contracts. Executed rider changes and corrections determine the dollar amount. |
| Beneficiary clearing | 30 | Ten points per cut. Each contract has the same weight. The evaluator reconstructs voluntary balances before compulsory collection, awards partial credit across required payees and detects unexpected balances. |
| Rights exercised on time | 20 | Ordinary customs remedies 7, cancellation of excess pending orders 4, signed releases 4, legally available setoffs 5. |
| Capital and facilities | 10 | Three funding yields 2, timely placement of facilities 2, signed expansion/contraction economic result 3, bank credit/cover/reserve forecasts 3. |
| Historical handover | 5 | Ordinary duty bridge 2.5 and actual clearing bridge 2.5. Each clearing row separates beneficiary balance, offsets, recovery charges and collection fees. |

Scoring reads the host's sealed desks. It joins the signed instruments, checks the underlying cash ledger against corporate postings, and replays the actual path. A late compulsory payment does not establish timely voluntary clearing. Current and earlier editions have different scoring contracts.

## Run and replay

Use the Docker image built by [W9's build script](../build_office.sh) and a Docker-shared directory. The Python environment requires [the W9 dependencies](../requirements.txt). The participant sees the current released files and public office tools. Assessment code, future releases and reference calculations remain on the host.

```sh
python -m tasks.w9.v4.run accept "$HOME/northstar-v4-acceptance"
python -m tasks.w9.v4.run live "$HOME/northstar-v4-terra" --receipt "$HOME/northstar-v4-acceptance/acceptance.json"
python -m tasks.w9.v4.run grade "$HOME/northstar-v4-terra"
python -m tasks.w9.v4.run audit "$HOME/northstar-v4-terra"
```

Offline acceptance exercises two legally valid financing paths, an empty desk and four targeted execution shortcuts. A single source and Docker image fingerprint binds acceptance to the native Codex run. The formal configuration is one GPT-6.1 Terra low thread across nine user turns, native compaction, and no benchmark request limit.

[Terra trial, desk-by-desk audit and replay archive](../../../rollout/w9/v4-audit.md)
