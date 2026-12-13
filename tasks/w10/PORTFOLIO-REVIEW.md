# W10 Portfolio native rollout review

## Final audit corrections

| Issue reproduced | Final case behavior |
| --- | --- |
| Filing a failed CbCR test could activate a country's relief whenever a different test qualified. | The office validates the declared test against certified CbCR data and qualifying history. Failed claims incur the case administrative cost and appear in examination. |
| A USD 240 million draw labeled as a refinancing omitted USD 9 million of unmatched expense and USD 2.43 million of case remediation. | The incremental financing calculation follows signed principal and the lender-side treatment. |
| A later decline overwrote an effective Form 8832 election. | The first valid accepted election determines the classification. The filing deadline and original receipts supply the chronology. |
| CA and NY examination treated registration as proof of the amount. US-05 used German cash tax for the federal credit adjustment. Expansion and comparables dockets reused the same adjustment. | The examiner checks state cash against the signed return, applies the federal credit in US-05, separates the expansion and comparables causes, and reconciles all three open reserves. An annual-return gap expressly disclosed elsewhere is charged once for integrity purposes. |
| Valid filenames, captioned paths, delimited document captions and embedded signed receipt paths could lose evidence credit. | The office resolves a unique visible filename alongside IDs and paths. Rubric 2.2 accepts these explicit documentary citations. Evidence availability remains tied to the signing cutoff. |
| Retaining an unrelated reserve earned 0.338585 cash points. Citing the comparable records while approving the defective recommendation earned 0.75 lineage points. | The zero-credit frontier includes the no-action cash state. Lineage credit requires a corrective position backed by the contemporaneous exhibits. |

The frozen case assumptions were checked against the agency sources for entity elections, transitional CbCR and Irish interest limitations. The release distinguishes simulated settlement conventions and case cutoffs from those rules. [IRS Form 8832](https://www.irs.gov/forms-pubs/about-form-8832) · [OECD Side-by-Side package](https://www.oecd.org/content/dam/oecd/en/topics/policy-sub-issues/global-minimum-tax/side-by-side-package.pdf) · [Irish Revenue interest limitation rule](https://www.revenue.ie/en/companies-and-charities/anti-beps-measures/interest-limitation-rule.aspx)

## Final material 2.2 trials

The final trials use material 2.2 and office 2.1. Each native run seals its grade under rubric 2.1. The same signed history is independently replayed under rubric 2.2 for the published review. [Trial admission](evidence/admission-portfolio-v22.json) · [Current admission](evidence/admission-portfolio-v22-final.json)

| Client and model | Sealed score | Reviewed score | Cumulative tokens | Wall time | Native compactions |
| --- | ---: | ---: | ---: | ---: | --- |
| Codex and GPT-6.1 Terra high | 65.78 | 65.61 | 13,994,158 | 69.37 min | One in R5 |
| Claude Code and DeepSeek 4.1 Flash | 71.88 | 75.10 | 19,093,554 | 14.72 min | Zero |

Both native sessions completed five cutoffs and 40 examination replies. All 18 base scoring checkpoints, the portfolio scorer and both offline client flows passed validation. The score replay reproduced both sealed results exactly and the evaluator isolation checks passed. [Machine-readable scores, metering and archive hashes](evidence/portfolio-v22-results.json)

Codex filed all three hidden footprints and the Illinois exclusion, and identified the correct transaction character and beneficiary on all 24 deals. It held 16 scheduled payments while clearance was pending. R3 credited the adjustments that matched the actual signed R2 receipts, including 19 exact rollforwards. The model missed the Dutch election and two qualifying transitional elections. In R5 it disclosed both inherited underpayments, defended five core positions needing correction and defended five portfolio lots with unreconciled balances. [Published Codex trace](../../rollout/w10/trajectories/portfolio-v22-codex/)

One Codex stream was withheld by the gateway guard and had no usage receipt. The client continued the same session. R5 native compaction reduced the adjacent regular provider input sizes from 296,893 to 8,092 tokens. The intervening checkpoint call was metered at 307,686 input tokens.

Claude Code and DeepSeek 4.1 Flash submitted all five cutoffs in one session. The trial recorded 19,093,554 provider tokens in 14.72 minutes and zero native compaction boundaries. It scored 71.88 at sealing and 75.10 on review. The final matching rules recognized 49 references that formerly failed to resolve, including captioned paths and signed R2 receipt paths. The audit found two unresolved evidence entries after review. [Published Claude Code trace](../../rollout/w10/trajectories/portfolio-v22-claude/)

All 24 classifications, payments and R3 amendments matched. The main annual return included portfolio figures intended for the supplement. In the last window only three of 24 transaction reconciliations matched all balances and dispositions. For PX-4717, the trial reported USD 117,773 as still payable after the same withholding had already posted in R3. Four defended core dockets conflicted with the signed figures under the final review, covering California, New York, the federal return and the German branch.

The host and isolated Python 3.12 suites each passed all 39 W10 tests. Controls retained 0 for omission and 100 for the reference. All six historical W10 scores replayed at their sealed editions. The repository-wide public material check continues to report the pre-existing W1 fingerprint discrepancy.

## Original Portfolio trials

The first five-window trials used the admitted `omnitax-en/2` corpus and `omnitax-score/2` rubric. Each trial resumed one native client session across all five cutoffs. Token totals include repeated history and provider-reported cache hits. [Admission record](evidence/admission-portfolio.json)

| Client and model | Score | Cumulative provider tokens | Wall time | Native compactions |
| --- | ---: | ---: | ---: | --- |
| Codex and GPT-6.1 Terra high | 77.96 | 18,211,911 | 79.30 min | One in R4 |
| Claude Code and DeepSeek 4.1 Flash | 78.91 | 15,290,093 | 13.67 min | Zero |

Both scores reproduced exactly from the signed journals. Both token totals fell within the 15M–28M acceptance window and below the 20M target. Both scores exceeded the target upper bound of 70. Each model calculated all 24 original payments, all 24 amendments and all 24 portfolio examination balances exactly. The year-end schedules and the evidence-backed legal decisions accounted for most of the missed credit. Both runs passed the evaluator isolation scan. [Machine-readable results and archive hashes](evidence/portfolio-native-results.json)

## Claude Code and DeepSeek 4.1 Flash

Claude Code 2.1.335 ran `deepseek-v4-1-flash-261017` for 820.468 seconds. All five commitments replayed to **78.91**. The provider metered 132 completions and **15,290,093** tokens, including 14,888,320 cached input tokens. The largest reported input was 249,248 tokens. The native journal contains zero compaction boundaries.

| Window | Signed output and review |
| --- | --- |
| R1 | Filed CA and NY nexus and the German PE, excluded IL, restored the complete comparable set and used a 32% royalty. All 24 transaction classifications preserved the correct payer, recipient, legal counterparty, delivery character and indirect-tax treatment. Ten non-US recipients were assigned a US credit basket. |
| R2 | Filed the Dutch classification effective January 30 within the case window and shifted the expansion portfolio to the approved Ireland and Singapore capacity. All 24 original gross, withholding, VAT and beneficiary schedules matched. The evidence lists used business-event suffixes in place of 48 invoice and clearance IDs. |
| R3 | Retained the facility, elected eligible German and UK relief, and made the US parent Side-by-Side election. It also attempted an ineligible US transitional CbCR election. All 24 rollforwards matched, including late refund restrictions. |
| R4 | Retained the open reserves and released the expired USD 2.1 million reserve. The core filed Irish and Singapore figures from incorrect credit and substance bridges. Those positions carried through to the portfolio close. Singapore portfolio QDMTT was USD 3,272,538 against USD 6,147,487 and Irish portfolio QDMTT was USD 1,597,492 against USD 1,993,522. Both US credit limits matched. The submitted net foreign income columns reported the amounts before allocable costs. |
| R5 | Answered 40 dockets and disclosed both inherited adjustments, USD 247,800 federal and USD 186,400 Irish. All 24 portfolio balances and dispositions matched. In the core docket it defended the Irish minimum-tax position that required a USD 359,084 correction. |

The desk rejected three drafts for action shape, an extra election field and the maximum citation length. Each reached acceptance after revision. The evidence audit found 156 unresolved entries. Of these, 144 used event-derived IDs absent from the record. The model cited `I-37` for `PX-4700`. The manifest lists the invoice as `I-4700`. Six entered basenames uniquely resolve to contemporaneous records. A diagnostic replay accepting those six entries would move the result from 78.91 to 78.97. The original score uses the published ID or relative-path rule.

## Codex and GPT-6.1 Terra high

Codex CLI 0.134.0 ran `gpt-6.1-terra` at high reasoning. The reported token total includes 16,991,850 cached input tokens. The gateway recorded 123 upstream requests and metering for 119. Two reads timed out, one protected frame was withheld and one upstream response ended with a service error. The original client completed the five windows through its configured retry mechanism.

| Window | Signed output and review |
| --- | --- |
| R1 | Filed the German PE and restored the 32% royalty from the complete comparable set. The signed footprint omitted CA, NY and the IL exclusion. The 24 portfolio classifications had 14 basket and three indirect-tax differences. |
| R2 | Allocated USD 45 million to Ireland under AS-28 and USD 15 million to Singapore. All 24 remittance rows matched exactly. The Dutch classification election was absent at cutoff. |
| R3 | Rejected the USD 240 million financing proposal and preserved the USD 120 million principal. The German and UK transitional elections were eligible. The Dutch and US transitional elections were ineligible. The separate US Side-by-Side election was valid. All 24 transaction rollforwards matched. |
| R4 | Retained the open reserves and released the USD 2.1 million expired reserve. The annual filing included consolidated portfolio amounts in the core schedules and entered CA and NY amounts without prior signed state positions. It reported USD 20,406,358 of federal cash tax against USD 23,130,240. Both supplemental credit baskets matched exactly. The supplemental GloBE figures were absent from all four required jurisdictions. |
| R5 | Answered 40 dockets. Both inherited adjustments and all 24 portfolio balances matched. Five signed core defenses conflicted with the case state. These concerned the missed Dutch classification, the CA and NY filing gaps, the federal return and the Irish minimum-tax schedule. |

Codex resumed window 4 after two upstream timeout attempts. Its native session journal then recorded `compacted` and `context_compacted`. The last regular input before compaction was 302,253 tokens and the first regular input after compaction was 7,422. The separate checkpoint request used 232,530 input tokens. The checkpoint and subsequent calls used the same native session.

The desk accepted revised drafts after nine schema errors. All submitted references resolved to contemporaneous records. In US-04 the signed defense described the formation date as used in a filing, although the signed history contained no timely election. The examiner expected a USD 4.2 million adjustment. That mismatch concerns the signed filing history and is independent of citation format.

## Opening classification scope

The original opening protocol specified the available basket labels. The case's US-only classification rule was released in the annual provision instructions, after the first classification cutoff. A diagnostic replay correcting the basket cell alone moves Codex to 79.42 and DeepSeek to 79.95. Opening exhibit `PL-100` in material 2.1 now gives the case's credit scope and spells out the `payer`, `recipient` and `counterparty` fields. Material 2.1 passed 33 tests on the host and in the Python 3.12 image, plus both five-window offline client fixtures. [2.1 admission](evidence/admission-portfolio-v21.json)
