# W10 Portfolio

The portfolio edition (material `omnitax-en/2.2`, office `omnitax-office/2.1`, rubric `omnitax-score/2.2`) retains the base OmniTax case. It adds 24 controlled payments and an annual provision covering US, Ireland, Singapore, Germany, the United Kingdom and the Netherlands. The filing office processes both dockets within each existing window. The opening protocol provides the US credit scope, classification fields and commitment limits.

| Window | Additional operating decision | Cross-document dependency |
| --- | --- | --- |
| 1 | Classify 24 deals | Match event and batch to executed performance, payer registration and beneficial owner. Superseded ownership and delivery estimates sit beside current records. |
| 2 | Sign gross-to-net payments | Combine accepted amounts, contractual ECB fixing, net-guarantee terms, dated treaty clearance and buyer recovery percentage. Pending clearance leaves the signed standard assessment in force. Withholding and VAT/GST affect distinct cash lines. |
| 3 | Post amended cash, credit notes and eligible refunds | Reconcile the new assessment against the actual frozen R2 posts. An expired refund application leaves WHT cash trapped. VAT and beneficiary cash use separate corrections. |
| 4 | Consolidate the tax close | Use two binding US credit baskets, shared Irish interest capacity across the portfolio and ICL-204, CA/NY income-tax increments, and four revised GloBE positions. Recompute domestic top-up and IIR on the combined bases. |
| 5 | Sign 24 additional examination replies | Compare actual R2/R3 payments and amendments against the statutory position. The same ticket can require a full debit after a hold, a refund after an excess release, or a defense after a timely settlement. |

The host scores the core case at 25 points and the portfolio at 75. Identity, remittance, regularization, annual provision and examination receive 15, 18, 14, 15 and 13 points. Documentary evidence earns credit only with a supported position or calculation. The year-end cash and examination answers are rebuilt from accepted actions. A model can recover examination credit by accurately reporting an earlier mistake. Historical material and rubric versions remain available for exact replay.

The R2 remittance mandate covers the signed amounts due at that cutoff. A hold posts zero cash and carries that actual opening balance into R3. The R3 amendment reconciles against the payment or hold that the office signed.

The 2,449 files include 249 new records. Every portfolio chain uses ten originals across six release stages and separate custodians. ECB historical observations supply the contractual exchange rates. Domestic assessments, due dates and related-party contracts are stipulated exercise facts. The in-room rule references include the [EU VAT Directive](https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=CELEX%3A02006L0112-20240101), [IRAS imported services guidance](https://www.iras.gov.sg/taxes/goods-services-tax-%28gst%29/gst-and-digital-economy/local-businesses), [IRS Form 1118 instructions](https://www.irs.gov/instructions/i1118) and [OECD Pillar Two commentary](https://www.oecd.org/en/topics/sub-issues/global-minimum-tax/global-anti-base-erosion-model-rules-pillar-two.html).

## Reproduction

Use a new output directory and the same system-disk setup and native client commands as in the [task README](README.md). Build and verify the portfolio corpus before running the fixtures.

```bash
mkdir -p runs
python -m tasks.w10.corpus runs/w10-portfolio --portfolio
python -m tasks.w10.quality runs/w10-portfolio --tokenize > runs/w10-portfolio-quality.json
python -m tasks.w10.baselines runs/w10-portfolio runs/w10-portfolio-controls
python -m unittest discover -s tasks/w10/tests -v
```

Pass this corpus and matching quality and control files to the two client preflights and admission command. Pass the resulting admission and corpus to the native command. The portfolio configures a 420k session window and 380k compaction target. The audit reports provider usage and compaction recorded by each client.

The CLI also accepts `--material omnitax-en/2` and `--material omnitax-en/2.1` to reproduce the prior frozen cases. [Current admission](evidence/admission-portfolio-v22-final.json) · [Native trial admission](evidence/admission-portfolio-v22.json) · [Opening-clarification admission](evidence/admission-portfolio-v21.json) · [Original admission](evidence/admission-portfolio.json)

## Calibration

The deterministic summary-only and frontier policy controls score in the proposed 30–70 band. The oracle, omission and masked current-period control test attainability, empty submissions and dependence on historical evidence. The native evidence records original and final trials, signed-filing discrepancies, evidence quality and context compaction. [Published trajectories](../../rollout/w10/) · [Review](PORTFOLIO-REVIEW.md)
