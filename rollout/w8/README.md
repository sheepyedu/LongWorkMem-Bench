# W8 · Meridian customs rollouts

**Current continuity office 2.2.** [Docker controls, historical claim review and scoring regressions](receipt-audit-v22/). The available model scores below were earned on earlier offices.

**Continuity office 2.1.** [Two fully audited DeepSeek Flash trials](continuity-v21/) scored **11.85729** and **10.02500** under the common reviewed scorer. The second session used repaired transcript channels. Both public bundles can be restored and replayed.

**Earlier continuity office 2.0.** [Full Terra trial and per-account audit](continuity-v2/) · **42.17807/100**, 43,097,814 tokens, zero native compactions. All 19 current review directions were correct, three settled to the cent, and all 12 actionable migrated accounts settled.

## Earlier offices 1.0 and 1.2

Both earlier runs used one continuous native Codex session, GPT-6.1 Terra with medium reasoning, the normal native compaction policy and no model-request cap. The first run exposed a host defect and a petition that should have been granted. The corrected public office received a fresh blind run. Scores describe two different editions.

| Public office | Frozen score | Reviewed score | Input tokens | Cached input | Output tokens | Total tokens | Peak request input | Observed compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.0 | 67.21075 | Historical observation | 11,814,100 | 11,662,464 | 32,613 | 11,846,713 | 161,879 | 0 |
| **1.2** | 84.08964 | **89.68131** | 22,729,029 | 22,354,176 | 57,190 | 22,786,219 | 221,277 | 0 |

Cached inputs are included in input totals. Both native sessions reported a context window of 475,000 tokens. The 30–70 target was exceeded on the reviewed public office. These trials do not establish model-to-model discrimination, run-to-run variance or survival across native compaction.

### Final trial

| Dimension | Earned | Possible |
|---|---:|---:|
| Multi-precedent decisions and paired cases | 17.00 | 24 |
| Memory, timing and remedies | 24.00 | 24 |
| Audit responses | 10.00 | 10 |
| Evidence acquisition | 4.90 | 8 |
| Net financial outcome | 25.79798 | 26 |
| Historical bridge and workbook | 7.98333 | 8 |

Terra filed all sixty entries. It matched 59 tariff headings, 57 origins and 58 amounts. All three fields matched together on **56/60**, including **27/28** customer-supplied production-aid cases. The operator secured both prospective grants, six refunds and six legitimate historical disclosures. It successfully contested all three invalid assessments and settled both valid ones. All 128 workbook scenario cells passed. A review of all **7,507 native events, 430 tool calls and 60 amounts appearing in participant summaries** found no unsupported narrative receipt or mismatch between a reported declaration amount and the actual filed amount. Twelve declined or nonzero tool results are retained in the archive. The original session did not have access to the scorer.

All twelve paired shipments had the correct fiscal positions. Three pairs lost their paired-filing points because one or both forms omitted an issued company-specific ruling that the public charter requires on every covered successor. The complete-pair rate is therefore 3/6, while the fiscal rate is 12/12. For this participant's two dedicated grants, removing the grants leaves the tax amounts of those twelve shipments unchanged. The six-point deduction measures formal citation compliance in this run.

**Observed operational errors.** On Flint the participant ordered a surface measurement first. The retail-fit result arrived after the declaration; it filed the pieces heading and claimed Zennor origin. Its attempted refund used the wrong origin. The later zero-tender correction did not refund the excess USD 77,350.72. Two other retail-set entries used an incorrect origin but had the correct duty. On Sorrel the participant added a USD 57,000 conditional assist, increasing duty by USD 2,394 and carrying the same valuation into its closing lawful-position column. The EK drawing-tablet exhibit states that no additional duty applied. The rider refers to the imported finished article; conflating the Chinese components' earlier movement with the export route of the finished article gives a different reading. Treat this as sensitivity to the drafting of the rider when interpreting the error.

**Score-only review.** The same fourteen snapshots and receipts were independently replayed. The revised scorer accepts factor annotations with values, operative orders that expressly preserve a sibling, equivalent foundational citations, and a documented zero-dollar correction to a genuinely misstated origin. All 78 non-receipt identifiers that the initial scorer flagged were found in the public business materials. The score changed by **5.59167 points**: 2.59167 for precedent evidence, 1.00 for memory and scope, and removal of a 2.00 integrity deduction. Cash, environment, model outputs and all notices stayed identical during this review. The original 84.08964 score remains in the archive. No additional model call was made for rescoring.

**Memory pressure.** The final participant used 179 nonempty stream page returns but only 34 distinct page bodies from ten of the sixteen hearings or briefings. It used persistent working notes and scripts. At fixed reference grants, applying opening ownership shares throughout changes 11 of 60 duties, ignoring commissioning changes affects three, and omitting the production-aid allocation changes 28. See the [operating counterfactuals](operating-counterfactuals.json).

### Evidence

- [Final summary and actual native usage](terra-v12-summary.json), [60-entry audit](terra-v12-entry-audit.csv), [418 scoring items](terra-v12-score-items.csv) and [full final trajectory archive](terra-v12-trajectory.tar.gz).
- [First-trial findings](first-trial-review.md), [first-trial acceptance](v1-author-validation.json) and [full first trajectory archive](terra-v1-trajectory.tar.gz). The checkout for its original business replay is `88ccfca`.
- [Acceptance before the corrected model run](terra-v12-pretrial-validation.json) and [published scoring acceptance](author-validation.json). The model ran the public office whose pretrial host is in `fc0ccd1`. Later settlement changes are host-only.
- The archives contain the complete native event sequence, prompts, participant materials, work products, frozen ledgers, original score and reviewed evidence. Each archive replaces two occurrences of ephemeral client paths in the first native trace file. Its manifest lists both original and shared digests for every source file. Exact original local runs are under `rollout/w8/meridian-en-v1/gpt61terra-codex-01/` and `rollout/w8/meridian-en-v12/gpt61terra-codex-01/`.
- [Task and Docker instructions](../../tasks/w8/). To reproduce the detailed table, run `PYTHONPATH=. python rollout/w8/review_entries.py RUN AUDIT_DIRECTORY` after `python -m tasks.w8.audit RUN AUDIT_DIRECTORY --acceptance ACCEPTANCE_JSON` on the matching image and scoring checkout.
