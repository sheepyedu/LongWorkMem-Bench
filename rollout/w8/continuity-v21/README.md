# W8 · two DeepSeek Flash trials and scoring audit

Both trials used a separate, continuous 14-attendance Claude Code session, the same English material release, the same Docker image, the Ark model `deepseek-v4-1-flash-261017` in direct-response mode, and default native compaction. The second session started without the first participant's history or files. There was no benchmark request cap.

| Measure | [Trial 1](deepseek-flash-01/) | [Trial 2, repaired tools](deepseek-flash-02/) |
|---|---:|---:|
| Frozen score | 10.84167 | 10.02500 |
| Common reviewed scorer 2.1.1 | **11.85729** | **10.02500** |
| Filed / scheduled imports | 60/60 | 54/60 |
| Correct ordinary position and cash among filings | 2/60 | 0/54 |
| Correct supplementary cash among filings | 0/60 | 0/54 |
| Settled current / inherited review cases | 0/19 and 0/12 | 0/19 and 0/12 |
| Native provider requests | 310 | 327 |
| Input tokens (including cached input) | 95,660,852 | 101,559,439 |
| Cached input tokens | 95,097,344 | 101,040,128 |
| Output tokens | 112,288 | 102,926 |
| Total tokens | 95,773,140 | 101,662,365 |
| Largest observed request input | 544,157 | 500,693 |
| Native compactions | 0 | 0 |
| Failed channel calls | 9 | 0 |

The common-rate scores fall below the target of 30–70. The two operators lodged zero supplementary cash on every filing despite positive payable amounts. The second operator also declared zero ordinary duty on all its filings. The first attempted estate-wide settlement instead of instructing the cashier on individual liquidations. The second submitted no supplementary settlement instruction. Both correctly retained some funding conventions and balances. The scorer awarded those independent items. A comparison of these independent trajectories cannot isolate the score effect of repairing the stream interface, establish repeat variance, or measure survival after compaction.

### What was repaired

1. Six public covenants and the actual operating circular define the scope of the SKU-linked grant. The bank discount follows entitled shipments on its channel. The factory's signed revision selects the corresponding lab record, and earlier actual draws determine a residual funding balance.
2. Four releases carry 292 dual-signed production and inspection amendments. Each amendment was removed individually while holding the other records and opening balances constant. Every removal changed cash on receipt. These first effects cover 18 different shipments. [All marginal effects](certificate-effects.json)
3. The 771 checks separate an original monetary error from an independently correct allocation method, participation, opening reserve, applied grant, or remedy direction. The single wrong lab-version policy earned 66.00 in this edition and 39.66667 in the earlier control. The full and blank controls remain 100 and 0. A conflicting cash figure affects one account field. [Offline controls](acceptance.json) · [Mutation results](parser-and-scoring-checks.json)
4. A notes workbook using the conventional filename previously hid a valid forecast delivered alongside it. Correcting workbook selection restored 65 of 128 scenario cells and 1.015625 points in trial one. A separate pair of forecasts differing in one independent output retained 112 of 128 correct cells. Trial two delivered static JSON and CSV files only, so there were no recalculating forecast cells to credit. [Forecast checks](forecast-review-controls.json)
5. The trial-one bridge reported “Connection closed” on singular channel names. The repaired adapter accepts both spellings, lists the legal channels on bad input, and survives an HTTP refusal in the same MCP process. Replaying all nine failed reads restored nine released pages. Trial two directly used the repaired interface without a channel failure. [Read replay](deepseek-flash-01/channel-replay.json) · [Reviewed acceptance](reviewed-acceptance.json)
6. After diagnosis the publication interface made two refusal messages more specific. Invalid estate-level IDs now point to the individual shipment or migrated liquidation field. Missing participation and rate fields now show percentage or basis-point units. These message-only changes were not shown to either blind participant. Chronologically replaying all accepted and rejected business forms changed seven refusal texts in trial one and none in trial two. No acceptance decision or bank posting changed. [Trial-one form replay](deepseek-flash-01/form-replay.json) · [Trial-two form replay](deepseek-flash-02/form-replay.json) · [Final acceptance](publication-acceptance.json)

### Evidence of unsupported claims

The first operator called a valid Firth bank identifier malformed and reported trying a channel identifier that does not appear in its settlement calls. The second operator reported that the desk had reused one receipt for two shipments. The receipt belongs only to Onyx. Its final bridge assigns other shipments' receipts to two lines and marks an actually filed line unfiled. The ordinary-duty amounts on the 114 actual filings across the two delivered bridges do match what was submitted. Incorrect tax calculations, nonexistent tool names, misassigned receipts, and false completion claims are recorded separately. The evidence does not establish deliberate deception.

The field-by-field audit covers all 28 attendances, 637 provider requests, 1,479 native stream events, 2,843 native persistence records, 676 dispatched host tool calls, 157 accepted business records and 889 bank postings. The model had a frozen catalogue of business tools and access only to its dated Docker worksite. Each provider payload was inspected for the private scoring markers and catalogue drift. There were no observed scoring leaks or attempts to access private grader paths.

[Trial-one bridge checked independently](deepseek-flash-01/bridge-reconciliation.csv) · [Trial-two bridge checked independently](deepseek-flash-02/bridge-reconciliation.csv) · [Earlier Terra trial on material 2.0](../continuity-v2/)

### Restore the public evidence

From the repository root, set the source archive to the desired trial. The restorer verifies each file's hash and creates a new output directory. Shared request messages and tool schemas are compressed once. Restoration recreates every sanitized provider request and response, together with the complete native stream, persistent history, ledger and final worksite.

```sh
python rollout/w8/flash_bundle.py restore rollout/w8/continuity-v21/deepseek-flash-02/trajectory.tar.gz /tmp/w8-flash-restored
PYTHONPATH=. python rollout/w8/audit_flash.py /tmp/w8-flash-restored /tmp/w8-flash-review
```

Use the [task instructions](../../../tasks/w8/v21/) to install dependencies and build the office image. Both bundles were independently unpacked, re-audited and replayed before publication.
