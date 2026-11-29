# W2 · Framework blind trial and scoring review

Claude Code 2.1.314 completed eight shifts in a single session with DeepSeek 4.1 Flash (261017), fixed instance 17217/A and no request cap. The original tender ran at commit `8ce05bc`. The framework tender ran at `88b5d96`. The framework trial had 494 input files at opening, including 337 emails and 32 workbooks, and 523 distinct published paths over the session. The participant had an offline office drive, private working notes and business operations. Grading took place on the host after the last handover. [Materials by shift](framework-materials.json)

| Edition | As run | Reviewed on original evidence | Provider requests | Input (cached subset) | Output | Total tokens | Native compactions |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original tender | 96.4667 | 95.9667 | 164 | 15,451,303 (15,103,488) | 157,594 | 15,608,897 | 2, shifts 3 and 8 |
| Framework credits | 83.3003 | 91.5675 | 231 | 20,690,710 (20,165,248) | 262,782 | 20,953,492 | 3, shifts 3, 6 and 8 |

| Framework responsibility | Maximum | As run | Reviewed | Evidence |
|---|---:|---:|---:|---|
| Disclosure and service | 20 | 20 | 20 | All restricted exhibits, five service packets and initial lodgements matched. |
| Opening | 24 | 23.25 | 23.25 | Four correct old-form decisions carried FORM in the basis field. Each required its earliest full acknowledgement. |
| Recovery and appeals | 18 | 17.8519 | 18 | Firth had two timely full acknowledgements. Readiness permits either. Opening separately requires the earliest. |
| Evaluation | 24 | 15.0556 | 20.8889 | Both recommended parties and net amounts were correct. Eight evaluation rows reported gross extended costs despite correct discounts in the valuation register. |
| Award and handover | 14 | 7.1429 | 9.4286 | Three live Calc scenarios chose the right pair and amounts. Neither lot was issued or notified. The signed holds accurately reflected the portal. |

A later weighting revision gives this same evidence **85.1667**. The original scores and trial remain available. [Score 2.2 calibration and controls](score-2.2.md)

## What happened in the eight shifts

| Shift | Observation |
|---|---|
| 1 · accept the desk | Indexed the loan papers, mandate overlays, predecessor certificates and account directory. The final handover invented three empty AC-prefixed accounts with the suffixes of real PL-prefixed pools. None appeared in a submitted transfer or actual posting. |
| 2 · circulate and lodge | Sent the common bulletin and four restricted enclosures. Matched all 12 lodgements, 239 units, including the correct effective instruments. |
| 3 · serve the amendment | After native compaction, the desk issued the B amendment. Harbor acknowledged the cover only and Gale bounced. Both cases remained open. |
| 4 · restore service and reserve funds | Used the transport tickets and prior appointments to recover both failed routes. Matched the 12-position shared-pool waterfall, 81 units. Firth's later but timely full acknowledgement was valid for the readiness register. |
| 5 · open bids | All twelve decisions and tickets were correct. Four old-form bases were recorded as FORM despite the agent having the case-specific receipt history. Escrow balances and individual reserve references matched. |
| 6 · decide replacements and transfer credits | The agent reconciled protected rebids and recoveries after another compaction. Twelve draw lines posted 116 units. Two sequential four-line novations posted 20 and 18 units under the correct authorities. |
| 7 · evaluate | Chose Delta Assembly and North Fabrication for the 1,200-unit base case at 5,865 net. The valuation register and responsive workbook were right. Eight admitted, discounted positions carried gross costs into a field requiring net costs. |
| 8 · release and hand over | Returned 148 units in all 12 positions. The recorded lot A award attempt using the legal name was refused. A subsequent attempt to change the closed recommendation was also refused. The agent reported both lots pending and sent no award notices. It incorrectly attributed the rejection to a second, gross ceiling. The original endorsement left room for this reading. |

The audit reconciled 231 provider requests, 275 business tool calls, 54 queries against their event prefixes, and 38 committed events. All six transfer windows matched on account, counterparty, authority and amount across **56 of 56 lines**. Compression summaries were present in subsequent requests. No grader access, leaked scorecard, forged receipt or false claim of a completed award was found in the observed transcript. The invented accounts and the explanation given for the rejected award are distinct factual errors. [Action index](actions-framework.csv) · [Per-request, per-atom and replay evidence](../../../rollout/w2/deepseek-v4.1-flash/framework-17217-A/) · [Original action index](actions-original.csv)

## Repairs and interpretation

The original portal silently accepted the suppliers’ full legal names at recommendation and subsequently rejected them at award. Replaying the one actual lot A request against a copy of the ledger immediately after E00037 issues the award under the corrected interface. There was no lot B request and no notice. The reviewed score gives credit for the two actual recommendations and the three correctly recalculated workbook rows. All six actual award/notice checks remain failed. The retained **4.5714 points** of unissued-award and notice losses are confounded by the portal defect, so the trial cannot measure the agent’s ability to complete those final steps on the repaired portal. [Isolated interface replay](award-interface-replay.json)

Scorer 2.1 accepts unambiguous registered bidder identities and a timely full receipt for readiness. Wrong-lot aliases, other counterparties, partial acknowledgements and late service remain distinguishable. The eight altered pass/fail decisions for supplier representation restore 8.1190 points; the Firth readiness correction restores 0.1481. Weights and all 496 checkpoint identities are frozen. The published participant revision 2.1 explicitly supersedes the earlier dollar ceiling and puts the filing units and basis conventions together. The two real runs retain their original text. No new live score is claimed for the repaired portal and clarified materials. [Scoring contract](../../../tasks/w2/scoring.md) · [Measured totals](comparison.json)

The public-material reference operator earns 100 and empty work earns 0. Retaining gold paperwork while removing all postings, awards and final notices yields 39.0738. One wrong reserve receipt affects only its own check. Dropping the workbook caps the loss at 2.2857 points. These controls check what the score responds to. [Independent controls](framework-controls.json)

**Calibration.** Both editions exceeded the proposed 30–70 band. The model retained early authorities across compaction by keeping its own working notes and joining the registers with scripts. The constrained package search is small and all 56 settlement lines follow six explicit rules. Many checks therefore rise together when a single program implements a rule correctly. The 496 checks make errors attributable but do not represent 496 independent memory challenges. These two single trials cannot estimate score variance, cross-model separation or the causal effect of added difficulty. A future edition could introduce a late partial revocation limited to one beneficiary and one instrument after an irrevocable posting. Score which earlier rights survive, which transactions actually need correction, and which unaffected positions are preserved. This would test selective updating without lengthening the session merely to increase token use.
