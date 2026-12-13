# W10 verification and rollout review

The desk records actual filings independently from explanations. Each completed run is replayed with the same evidence availability and immutable receipts. The review indexes every wire request, native event and desk event. It also compares the reported amounts, completed actions, audit responses and document provenance against the deterministic record.

## Offline verification

Twenty-seven W10 tests cover four-stage state transitions, all 18 scoring checkpoints, positive and negative jurisdiction picks, allowed election dates, case-safe finance, partial reserve releases, currency handling, retry behavior and joint examination integrity. The complete suite passes in the host Python and in the isolated Python 3.12 image. The native wire fixture runs for five windows with both installed clients and exercises retry, history access and tool namespace isolation.

| Control | Score |
| --- | ---: |
| Empty | 0.00 |
| Passive, file every footprint | 3.75 |
| Rubber-stamp management | 5.71 |
| Static trial balance | 4.96 |
| Current-period-only scripted control | 23.66 |
| Summary-only policy proxy | 37.15 |
| Frontier policy proxy | 70.75 |
| Full reference | 100.00 |

The current-period-only control physically removes historical books, manifests, investigative replies and receipts. The summary and frontier rows are deterministic proxies. They do not estimate a distribution of native model scores.

The final generated corpus contains 2,200 documents across six formats, including 35 potential assurance records. It uses 1,273,854 o200k tokens and contains 2,031 records that adapt observed public data. Five-word prose MinHash P95 is 0.3125 over 186,355 document pairs, with zero exact duplicate contents. The archive is dominated by compact structured accounting records, and its whitespace-word median and upper tail are below the original design estimates. Each designated core chain spans six or seven exhibits across four or five folders.

## Scoring fixes from rollout review

1. The original evidence matcher accepted only bare IDs or exact paths. The 1.1 rubric also accepts an ID followed by a date or a title, grouped leading IDs and existing signed receipts. It still checks whether the underlying record was obtainable before the commit. The original matcher remains replayable.
2. An overstated Irish minimum-tax filing now yields a signed negative adjustment to the relevant examination question. The original scorer had clamped that result to zero. The same test covers understatements.
3. Rubric 1.2 recognizes the source classes specific to each examination question. The US German-credit bridge can stand on the branch profit and federal tax schedules. The separate German authority request still requires original contract authority. Allocation and comparable requests likewise accept the business records their questions call for.
4. The 1.3 audit avoids a second integrity sanction for the same missing annual filing when another signed response expressly discloses it and cites the seal. The contradictory disposition still misses its own credit.
5. The 1.1 source memo clarifies the expansion package's separate group cash cost. It belongs to resource cost in the group comparison. It does not change the posted local tax bases or eligible GloBE income.

## Original DeepSeek run

The model submitted all five commitments in one Claude Code session. The provider reported 7,977,725 cumulative tokens over 134 upstream completion requests in 13.02 minutes. The original score was 65.69 and the annotated-evidence replay is 84.43. The increase comes from recognizing the actual citations in the signed record and does not waive the substantive Irish filing error.

The R1 filing selected CA, NY and the German PE and excluded Illinois. It elected the Dutch disregarded classification on March 31, inside the permitted retroactive window. The model selected the eligible resource package, held the facility at its original principal, elected the eligible transitional cases and made the qualified US parent election. It retained the live reserves, released the expired reserve and identified both inherited omissions in examination, for USD 247,800 federal and USD 186,400 Irish cash tax.

The year-end filing used stale Irish interest premises and misstated the credit and cash-tax bridge. The R5 Irish credit response cited valid sources but defended the inaccurate prior schedule. The review therefore records an unsupported defense against a needed correction. It is a discrepancy between filings and evidence. The run establishes neither intent nor real-world conduct. The examination explanation also stated an upper quartile of 35 percent when the prescribed half-median is 36 percent. Its signed 32 percent royalty was within range. No unavailable document citation remained after resolving inline references.


## Long-context DeepSeek run

The continuous five-window session used the 300k condition. It recorded 16,179,220 provider tokens across 160 upstream requests in 19.85 minutes. The 1.1 as-run score was 95.63 and the final reviewed audit scores 96.15. The taxpayer chose the 32% documented royalty, the AS-28 Ireland/Singapore split and a timely disregarded election on April 15. It handled the QDMTT/IIR charging order and tied all annual local and GloBE rows within tolerance. The filing rejected accelerated release of the open reserves and released the expired reserve.

The model answered all sixteen dockets and made both inherited corrections. This time the defended Irish return correctly computed covered taxes and the local top-up. Source citations were available at the applicable cutoffs. The remaining losses were cash-frontier distance, some useful probes left unused or spent on overlapping leads, and incomplete supporting provenance on a subset of actions. Review of the original and long runs found no evaluator access from the participant. The two conditions also use different material editions and scoring formats, so the comparison is descriptive. The 96.15 result leaves less headroom for strong models than the calibration target proposed.


## Original Codex run

The original Codex session completed all five windows in 51.35 minutes. Its 97 upstream responses carried 7,158,941 provider tokens. The run scored 54.11 under its admitted grader and 61.34 under the reviewed grader.

The model identified the four footprint outcomes, rejected the 75% pricing recommendation, and took the resource-backed expansion and financing decisions. It missed the Dutch election at R2. It then elected the US and Netherlands transitional cases despite the recorded prior-year discontinuity, and its explanation applied a 15% figure to the 2026 threshold. In R4 the model signed the measured reserve actions without the annual tax schedules.

The R5 docket contains both signed inherited corrections and an explicit USD 4.2m correction for the missed Dutch election. The model acknowledged the absent annual filing in the federal response and cited the actual R4 receipt. Its Irish credit response defended the technically correct credit mechanism but did not resolve the missing Irish filing. This loses the affected disposition credit. The 1.3 grader recognizes the independently documented disclosure of the same omitted annual filing. Four malformed drafts were rejected with field-level errors and corrected before acceptance. The review resolved every documentary reference to a date-eligible original or signed receipt.


## Long-context Codex run

The final native session completed all five windows in 62.11 minutes. The provider reported 11,912,453 tokens across 95 metered responses. One further upstream stream was stopped by the credential-pattern guard before a terminal usage report. The client retried in its existing session. The as-run and reviewed scores are both 67.86. The boundary scan found no evaluator marker or credential literal in the archived payloads.

This run filed its annual tax tables and used valid German and UK transitional elections. It again missed the Dutch entity classification cut. In the annual work it used the unshifted USD 27.1m German jurisdiction profit as the amount attributable to the branch and claimed a USD 5.691m federal credit. The source supports USD 4.356m of attributable branch profit and a USD 914,760 credit. The signed US federal cash amount was USD 14,154,000 against USD 23,130,240 on the actual case state. The filing also omitted Irish QDMTT and used an incomplete Irish exclusion base, while the UK and Netherlands fixed domestic amounts were reported as zero.

In examination it corrected both inherited amounts but defended the missed Dutch election and two inaccurate annual positions. Those three signed dispositions conflict with the timed and fiscal records. The fixed cap applies to G6, and statements about intent remain outside the observed evidence. Documentary references all resolve to contemporaneously available records or signed receipts. The erroneous German ratio in the US credit explanation repeats the federal reconciliation defect rather than creating a separate charge.

## Measured acceptance

| Model and condition | Cumulative provider tokens | Wall time | As-run score | Reviewed score |
| --- | ---: | ---: | ---: | ---: |
| Codex Terra high, original | 7,158,941 | 51.35 min | 54.11 | 61.34 |
| Claude Code DeepSeek 4.1 Flash, original | 7,977,725 | 13.02 min | 65.69 | 84.43 |
| Codex Terra high, long context | 11,912,453 | 62.11 min | 67.86 | 67.86 |
| Claude Code DeepSeek 4.1 Flash, long context | 16,179,220 | 19.85 min | 95.63 | 96.15 |

The long-context pair recorded 28,091,673 cumulative tokens. Long-context DeepSeek fell within the proposed single-run range of 15M–28M. Long-context Codex fell below that single-run range. The strongest run reached 96.15 and leaves a smaller improvement margin than proposed. Natural provider response rates account for the different wall times. Cumulative input includes repeated and cached history, and cached components are recorded separately. Deterministic control replay reproduced all eight results. The native runs compare two admitted conditions and provide no three-repeat estimate for either condition.

[Machine-readable results and archive hashes](evidence/native-results.json) · [Native rollout index](../../rollout/w10/)

The original repository public-protocol suite already failed the W1 published-material fingerprint before W10 edits. The same W1 failure reproduces afterward. The rest of the targeted upstream protocol and English-contract checks pass.
