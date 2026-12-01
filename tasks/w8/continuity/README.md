# W8 · Meridian customs continuity desk

This is the frozen 2.0 English edition of W8. [Continuity 2.1](../v21/) contains the subsequent public clarifications and effective amendments. One filing officer handles 60 appointments across 14 attendances. Six estates share the port but hold separate reserve and supplementary duty accounts. The officer inherits 24 older liquidations. The original ordinary customs desk continues to accept classifications, petitions, protests, disclosures and audit responses.

| What changes during the year | What the participant has to do |
|---|---|
| An original head, a replacement and a sister holding use the same commercial channel. Interim assignments and later appeal orders cover different groups. | Match the port traveler, work order, inspection seal, plant and signed mandate. Apply an issued company undertaking on its actual effective day. |
| The finance route can use accepted sales, cumulative production or the remaining reserve. Pledges, assignments, hearing premiums and corrected inspections have different effective dates. | Reconcile production revisions, the independent inspection book and the routing ledger. Carry actual prior reserve draws into the next period. Pay ordinary and supplementary duty on the same dated declaration. |
| Later orders reopen some liquidations. Bank sweeps can precede the voluntary claim and protected or expired accounts remain closed. | Recover an overpayment or tender a shortfall after liquidation and before expiry. Preserve the original basis and draw. Match cleared cash to a single entry and close each estate separately. |

The dated folders contain 510 messages, 220 instruments and briefs, 155 engineering files, 150 CSV registers and 65 workbooks. Written narratives contain 1,545,356 whitespace-delimited words. The 30 oral records contain another 29,264. The workbooks contain 80,306 data rows. Across the reference appointments, 31,953 distinct production, inspection and routing rows directly establish sale quantities. These figures describe the available evidence; a participant can use targeted searches and scripts.

The public comparisons reproduce excerpts from dated U.S. government records. Each exhibit identifies its original ruling or CFR section. The governing law, parties and financial outcomes in the exercise are fictional. The [source register](SOURCES.md) lists the exact CROSS identifiers and volume checksums. The underlying public collections are [CBP CROSS](https://rulings.cbp.gov/) and [GovInfo's 2024 CFR collection](https://www.govinfo.gov/app/collection/cfr/2024/title19).

### Run the frozen edition

From the repository root, use Python 3.12, the W8 Python requirements, a working Docker daemon, the W8 office image, and a native Codex login for a live run. Use new output directories for each invocation.

```sh
python -m pip install -r tasks/w8/requirements.txt
docker build -f tasks/w1/Office.Dockerfile -t longworkmem-office:1 tasks/w1
docker build -t longworkmem-w8-office:1 tasks/w8
python -m tasks.w8.continuity.run install /tmp/meridian-office
python -m tasks.w8.continuity.run validate /tmp/meridian-office /tmp/meridian-validation
python -m tasks.w8.continuity.run live /tmp/meridian-office /tmp/meridian-terra /tmp/meridian-validation/acceptance.json
python -m tasks.w8.continuity.run replay /tmp/meridian-terra
python -m tasks.w8.audit /tmp/meridian-terra /tmp/meridian-audit --acceptance /tmp/meridian-validation/acceptance.json
```

The installer verifies the published supplemental archive and the combined deck. Only released business material, incoming receipts and participant work directories are visible in Docker. The evaluator and future releases stay on the host. The trial uses one continuous thread, medium reasoning and default native compaction. There is no benchmark request cap. The intake limits for laboratory appointments and petitions are part of the simulated business calendar.

### Scoring and controls

| Monetary or delivery outcome | Points |
|---|---:|
| Ordinary classification, origin and duty on 60 filings | 12 |
| Ordinary recoveries and audit settlements | 7 |
| Supplementary cash paid and reconstructed gross duty | 24 |
| Correct reserve draws and end-to-end reserve accuracy | 11 |
| Dedicated undertakings actually applied at the cash desk | 6 |
| Legally actionable remedies on 19 current and 12 inherited accounts | 24 |
| Protected accounts preserved during a genuine estate settlement | 4 |
| Current accounts settled without compulsory collection | 6 |
| Ordinary bridge, recalculated forecast and six bank reconciliations | 6 |

Each edition has a fixed denominator. Amounts use decimal arithmetic and cents. A correctly calculated later liability is scored against the actual lawful opening balance after earlier transactions. Each filing also has a separate original-payment check. An accepted request is distinguished from a granted instruction and a cleared cash transfer. A missing citation has no standalone penalty. The 2.0.1 scorer also accepts a renamed close and identical copies. The dated business material and amounts are identical to the 2.0 blind instance. The panel may require substantive support to issue an ordinary ruling.

The reference clerk reads the same released office as the participant and submits through the public forms. The host separately interprets the legal record. Preflight checks every one of 657 items against the complete and empty controls, replays all four policies, seals 14 snapshots and verifies the Docker mounts. The uniform-allocation control scored 52.09457. An otherwise capable clerk who never settles supplementary reviews scored 70.10. [Rollouts and per-account evidence](../../../rollout/w8/)


### Replication note on the grant scope

In the supplementary covenant the named SKU identifies which issued undertaking activates the banking channel. After its issue, the bank applies its reduction to every otherwise entitled import on that channel, including imports of other SKUs. Ordinary MCU tariff classification has its own product-specific scope. The original trial saw the signed covenant and its SKU/channel wording. This editorial clarification is outside the frozen participant inbox. For the quantity join, the production register supplies each revision's signing status. Carry that revision number through the routing register to the corresponding lab row.
