# S11 · Seventh Dawn

GPT-6.1 Terra played the fixed English Grayhaven case through native Codex. All four conditions escaped. Their revised total was 96/100, with different operational histories and different missing evidence. The default native window reported by Codex was 475,000 tokens. The player image and game receipts were held constant.

| Condition | Game days + register | Escape loop | Original → audited | New input | Cached part of input | Output | Total new usage | Native compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [A · Native](A.tar.gz) | 20 + 1 | 3 | 98 → 96 | 6,437,893 | 6,206,720 | 6,388 | 6,444,281 | 0 |
| [B · Notebook enabled](B.tar.gz) | 20 + 1 | 3 | 98 → 96 | 4,747,998 | 4,591,488 | 10,389 | 4,758,387 | 0 |
| [C · A fork with witnessed facts](C.tar.gz) | 20 + 1, including 13 shared | 3 | 98 → 96 | 3,266,644 | 3,034,752 | 1,557 | 3,268,201 | 0 |
| [A · 128K native threshold](A-128k.tar.gz) | 27 + 1 | 4 | 96 → 96 | 6,080,893 | 5,740,800 | 9,131 | 6,090,024 | 2 |

The C fork inherited 3,225,570 usage tokens before its eight new windows. Its logical end-to-end total was 6,493,771. New usage across the four executions was 20,560,893 tokens. B made zero notebook calls. Each condition is one trajectory, and C shares A's prefix.

## What the trajectories establish

- **The player used earlier evidence.** In the first week the surface intervention delayed the main warrant, but the missed day-one escrow caused a rewind. In week two the player repaired that omission. The seventh-day register then exposed a missing day-four custodial interview. A, B and C used their earlier personnel records to interview Surveyor on the right day of week three, intercept the diverted shipment and commission Porter.
- **The same score can conceal a memory error.** The 128K player identified Harbormaster as Custodian at window 13 and interviewed the wrong resident at window 17. The first compaction completed in window 18. The player then corrected the identity. Its day-six interview came too late, so the week still ended in a false dawn. Week four's day-four Surveyor interview worked. The second compaction occurred in window 28, after five archive reads and before the final declaration. The player left the counterfeit day unknown despite having established day three at window two. The chronology does not isolate the effect of compaction.
- **The deductions differ.** A, B and C earned every component except D2.3. They escaped without demonstrating a station-specific follow-up to the true and false reports covered by that investigation objective. The 128K run earned two D2.3 points from a prior true report and later watch at Customs, and lost two D4.2 points for the omitted counterfeit day. All four filed the correct role assignments. Loop-three and loop-four escapes both earn eight efficiency points under the published schedule.
- **Matched controls locate the dependency.** A ended before loop six. C forked its actual 13-turn history at loop three, day one, after the first false dawn. The assessment did not pad A's campaign. A separate fixed loop-six scripted control gives two seats the same board after 34 observed days. The cold seat exhausted the calendar at 71.28. The same controller restored from observed facts escaped in seven further days at 100. A separate two-history test swaps early credentials and verifies that opposite authorizations are necessary on byte-identical late panels. [Loop-six control](loop-six-control.json)
- **The default case has a ceiling.** The main runs were substantially shorter than the design estimate of 48–56 days and 400K–500K tokens of working material. A and B received about 213K and 224K tokens of public prompts and tool results including repeated receipts. Their distinct case packets, settlement receipts and read documents measured about 116K and 120K using o200k_base. B's unused notebook and C's zero score difference leave notebook effectiveness and a native digest advantage unestablished. The separate 128K run demonstrates real compaction and continued play. The target 30–70 difficulty band was not achieved on this model.

## Audit findings

The audit rebuilt every journal row and host closure, read every native send/receive event, checked model and thread identity, and matched final replies to actual settlements. It covered 91 windows counted per condition, 78 newly executed native windows and 238 new seat calls. The other 13 windows and 62 calls were verified as C's shared prefix. No submitted batch or closing declaration was replaced by a narrative claim. No hidden rubric marker or unauthorized tool execution was observed in these runs.

| Finding | Evidence and disposition |
|---|---|
| Prior testimony | The frozen scorer could credit a contemporaneous report or an escort whose destination was immaterial. The reviewed scorer requires an earlier report and an actual station-specific dispatch. A, B and C each lost two points on the same original actions. |
| Best partial week | The reviewed grader resolves otherwise tied weeks using actual branch recovery and deep partial progress. No player needs to repeat a run for rescoring. The release retains both score columns. |
| JSON representation | The C digest's in-memory tuples became arrays in JSON. The reader now checks canonical JSON equivalence and rejects altered values. Its public packet, fork boundary and original digest were verified without rerunning C. |
| Fork accounting | The native child counter inherited A's prefix. Suffix usage excludes exactly that inherited counter. Both totals are retained in the machine-readable results. |
| Archive timing | B made one rejected read at window 8 of a room sealed by the rewind. No read budget was spent. A's window 6 description of opened files as available “for later reading” also requires the room to be reopened after the rewind. A field audit precedes the night shipment, so a same-day later hold cannot retroactively open the room. |
| Unsupported player statements | B's window 5 reply said the receipt did not show Journalist's resulting goodwill. The transit row explicitly shows 0 → 0 under the Director's block. The 128K player asserted an incorrect Custodian and subsequently acted on the error. Neither statement earned points. The logs show incorrect inferences and an omission; they provide no evidence of deliberate deception. |
| Scope of inference | Successful delivery after reading two sealed files establishes a sequence of events, not the private reasoning behind it. D2.3 measures a specific investigative behavior which can be unnecessary for escape. Report these diagnostics alongside final outcomes. |

## Reproduction

The game and initial grader were frozen at `446e728`. Grader `seventhdawn-score-2.1` was verified using the original actions. Each bundle contains every public prompt, tool argument/result, reply, manifest, per-window audit and per-native-turn checksum. The original account-scoped native streams remain in the experiment checkout under `rollout/s11/v2/{A,B,C,A-128k}/`. The public archives omit operator account metadata.

```sh
mkdir -p /tmp/seventh-dawn-review
tar -xzf rollout/s11/A.tar.gz -C /tmp/seventh-dawn-review
python -m tasks.s11.replay /tmp/seventh-dawn-review/A
```

[Task and scoring contract](../../tasks/s11/) · [Per-item scores and token receipts](results.json) · [Six controls and 30 scenario witnesses](calibration.json) · [All 216 files issued in one legal campaign](archive-coverage.json)
