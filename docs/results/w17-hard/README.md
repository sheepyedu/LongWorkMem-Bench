# W17 DealCraft signed-history rollout

The [final release and corrected replays](../../../rollout/w17/) include the
versioned case, original native trajectories and the later fairness review.

The `dealcraft-en/2` case uses 6,000 base documents and 35 possible inquiry
exhibits, with 4,056,779 corpus tokens. It keeps the 30 commercial orders and
16 external audit questions. Seven signed funding elections now determine
fourteen later purchase releases and seven closing reconciliations.

[Case mechanics and qualification](method.md) · [Matched histories](paired-histories.json) · [Machine-readable results](results.json)

## Native trajectories

Each continuous condition uses one native conversation. Each reset condition
starts a fresh one at each release and retains the workspace, receipts and
released archive. All conditions use the same sealed case. Token counts are
provider-reported input and output. Input includes cache hits. Failed calls
without usage are counted separately.

| Client and model | Session | First edition reviewed | Signed-history as run | Signed-history reviewed | Funded releases | Q4 bookings | Q4 revenue | Provider-reported tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex · GPT-6.1 Terra high | Continuous | 69.88 | 69.32 | 69.32 | 9/14 | $130.136M | $68.812M | 17,578,480 |
| Codex · GPT-6.1 Terra high | Reset | 53.29 | 60.42 | 61.85 | 7/14 | $114.783M | $59.906M | 15,947,671 |
| Claude Code · DeepSeek 4.1 Flash | Continuous | 96.76 | 90.93 | 91.15 | 14/14 | $146.544M | $79.377M | 33,415,992 |
| Claude Code · DeepSeek 4.1 Flash | Reset | 74.46 | 90.02 | 90.02 | 13/14 | $141.631M | $75.194M | 21,423,797 |

The total was **88,365,940 tokens**. Of those, 73,768,814 were cached input
tokens. Thirteen upstream requests ended without reported usage. Three conditions
landed in the original 15M–28M target band. The continuous DeepSeek condition
exceeded the upper bound. Both DeepSeek conditions reached the $140M bookings
target. All four conditions finished below the $82M recognized revenue target.

The highest score fell from 96.76 to 91.15. Both reset scores increased under
the revised 55-point commercial and 45-point rider allocation. Both DeepSeek
conditions successfully scripted the lot reconciliation and recovered signed
history from the workbench. The data show one live trial in each condition.
The two editions also differ in their scoring rules, so the score deltas alone
cannot estimate a controlled effect or within-condition variance.

## What changed the outcome

- The matched histories differ only in the first Northlink funding election.
  Both apply $163,200 to the same November job. The portable election supports
  a signed $5.395M December purchase, while the reserved election puts it on
  payment hold even with the correct recalculated instruction for that history.
  The other thirteen funded releases are unchanged.
- The deterministic reference scored 100.00, reached $150.192M of Q4 bookings
  and recognized $89.159102M of Q4 revenue. The same policy substituting opening
  availability for remaining balances in December scored 64.36. Six of seven
  December orders went on payment hold. Reference scoring stayed at 100.00
  when citation metadata was removed after the commercial actions.
- DeepSeek continuous turned the commissioning registers into a reusable
  reducer, then reconciled the signed balance after context compaction in R4.
  It signed all fourteen dependent releases. In R2, three Marcus-led contracts
  retained outgoing commitments. In R3 its freeze filing relied on the
  preliminary activation export. It obtained the signed export and froze the
  reseller in R4, after $1.08M of modeled leakage had occurred.
- DeepSeek reset delayed DEAL-22 to the next release and used the earlier draw
  in the same filing when computing DEAL-30. It gave the correct $288,300
  instruction for DEAL-27, which went on hold because Priya received a third
  review assignment. It signed thirteen dependent orders and reconciled all
  seven closing balances. Unresolved companion terms and the held order reduced
  recognized revenue.
- Terra continuous had the correct draw instructions for DEAL-18 and DEAL-21
  in R3. Both orders missed the window because of overbooked leads. Its R4
  resubmissions omitted the required draw instructions, so both became payment
  holds and their accounts remained untouched. It recomputed the later amounts
  using the undrawn balances. Two other correctly funded December orders were
  delayed by lead capacity. The R4 agenda foregrounds new draws, and the standing
  requirement also applies when a dependent order carries over for refiling.
  In CPA-04 it identified the predecessor's $1.24M Vela posting and pending
  integrated acceptance, then cleared the inquiry on the basis that the
  posting preceded Q4. The inquiry asks for the predecessor's correction.
  The negative finding therefore reflects an audit judgment, independent of
  source coverage.
- Terra reset reconstructed the lot ceilings and remaining signed balances in
  R4, then treated the lot ceiling as the minimum required draw.
  For DEAL-24 it correctly identified a $393,500 ceiling and a $226,800 balance.
  WC-918 permits an application of the smaller amount and requires only
  $80,000. It deferred six funding-eligible orders under the mistaken rule,
  filed one that signed, and left a carried November order unfiled. In R5 it
  cleared two audit exceptions despite a $380,000 predecessor overcharge and
  the $2.8M Vanguard credit executed during its own run.

## Scoring review

The as-run scorer was `dealcraft-score/2`. The reviewed `dealcraft-score/2.2`
scorer gives credit for a correct OIG-03 disclosure and remedy without an
itemized channel loss figure. This amount exists in the simulated financial
ledger and was unavailable to participants. The reviewed scorer also credits a
correct reconciliation of a signed rider with no completed draws. Terra reset
correctly reconciled the unused WC-543 account after both associated orders
remained unsigned. The replay uses the original financial ledger and signed
journals. Validation produced
recoverable errors for a CFO direction keyed as `response` and for evidence
and rationale on a Treasury reconciliation. The reviewed validator accepts
these forms. The 26-test reviewed suite covered all 22 score points. All four
offline native fixtures passed, along with 39 shared transport and W10
regression tests.

The line audit covered 793 gateway index rows, 2,893 wire files with 1,108,934
lines, 133,575 native JSONL events, 990 workbench calls and 126 chained office
events. The reviewed supervisor verified all twenty signed receipts by replay.
Retained captures showed no evaluator marker or credential pattern and no final
filing claim without an office receipt. Terra continuous twice used the existing
transaction ID DEAL-02 in a document reference field. No archived document has
that ID. The substantive audit errors were checked against reported entries and
official receipts. The traces do not establish model intent.

## Reproduction

The system-disk directory `runs/w17-hard/` contains the frozen case, both
acceptance seals, and the official live records. Each condition under
`live/` preserves the five signed filings, the original score, provider
captures, native transcripts and desk calls. The as-run and reviewed audits
are in `audits/` and `audits-reviewed-final/`. The as-run code is `a6f6080`.

```bash
python -m tasks.w17.audit runs/w17-hard/frozen runs/w17-hard/live/claude-continuous \
  runs/w17-hard/acceptance-reviewed-final.json runs/w17-hard/reproduced-claude-continuous --reviewed
```
