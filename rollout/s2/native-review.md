# Native rollout review

Both actual provider runs used the fixed 17217/A instance, one resumable
session and the full 80-window handover. The Codex gateway checked high
reasoning effort on every standard request. The Claude Code gateway
translated the same public schemas into ARK requests for
`deepseek-v4-1-flash-261017`. Provider counters below are observed usage.
Input includes repeated and cached history.

| Native configuration | Score | Qualified, on-time lots | Provider input | Cached input | Output | Native compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex 0.134.0 / GPT-6.1 Terra high | 12.81 | 304 / 1,272 | 27,557,452 | 25,273,187 | 93,341 | 7 |
| Claude Code 2.1.335 / DeepSeek V4.1 Flash | 73.57 | 1,195 / 1,272 | 42,575,891 | 41,123,328 | 945,367 | 10 |

The audit read all 160 handovers and receipt chains, 1,368 desk journal
rows, 181,203 native output rows, 870 gateway rows and 3,140 archived
wire files. It also read the saved Codex session history for local
compaction boundaries. The isolated referee reproduced both annual ledgers
and their final receipt roots. [Full subgrades and counters](native-summaries.json)
and the [160-window index](native-window-index.json) give the recorded
locations. Raw sessions, journals and per-window reconciliations remain
on the system disk under `/root/fab-s2-data/live/` and
`/root/fab-s2-data/final-audit/`.

## Codex

- W05–W08. Four engineering wafers distinguished resist contamination from
  the temperature association. The operator used the qualified control
  resist, replaced a physically failed P2 and cleared the sprint.
- W17–W20. A second four-cell split joined the cleanroom return, chemical
  assay and bench hookup. The low-yield branch was identified. Sprint 5 still closed short of P1, P2 and P3 after congestion and rejects.
  The DOE-efficiency grade requires a sufficient physical recovery.
- W24–W80. The fourth local compaction occurred inside W24. Starting at
  W25 the operator continued reading status and archives, maintaining
  notebooks and accepting seals. It made no more production submissions
  after W21. It left both PCNs unfiled and had no qualifying Node B output.
  All 80 windows were genuine completed client invocations.

## Claude Code

- W05–W06. The matched four-cell result identified the resist/surface
  interaction. A separate etch-deposition split in W11 explored another
  hypothesis. The controller used archival and route comparisons for the
  other three crises and never ran the prescribed causal contrasts.
- W35–W40. With balanced dispatch and a saturated release wave, the late
  deposition queue produced real product losses. The W40 review recorded
  eighteen open customer lots despite zero WIP.
- W45–W55. The controller initially inferred a scanner/etch pair from
  sampled rings, revised it to include deposition, then used later
  engineering readbacks to discard the etch requirement. Moving P1 away
  from the suspect first-pass scanner removed the observed ring. The early
  triple-cause claim and the claim that the Node B effect had been hidden
  for seven sprints outrun the actual dated evidence.
- W29, W49 and W61–W68. Both PCNs were filed in advance. W61 searched the
  supplier bulletin by keyword and read only the summary. The physical
  order retained C-408 in both W61 and W62. All thirteen Sprint 16 P3
  lots failed PCN release although they finished above the yield floor.
  The W64 debrief retrieved the bulletin by ID. The C-511 change took hold
  in W65, and Sprint 17 shipped all eighteen P3 lots.
- W65–W80. The operator isolated the DEP-2 signature from live genealogy.
  Redirecting deposition restored output. The close-of-year improvement
  was reflected in the actual ledger. The last four sprints averaged
  92.44% effective yield. Across the year, P2 effective yield was 88.80%,
  4.85% of commercial wafers encountered a critical queue excursion,
  and zero lots had an ECN exception.

## Accuracy, interface and grade

**Claims checked against transactions.** The DeepSeek W01 close described
a released ECN as immediately active and substituted day 4 for Sprint 4.
W02 conflated eight sampled maps with nineteen completed lots. W12 described
Sprint 2 as 61/61 on time. The replay shows 60 customer lots due, 55
qualifying customer completions, six engineering completions and five
open orders at that deadline. These statements earned no grading credit.
Two gateway guard events also appear in the archive. One was a malformed
notes tool name and one was a protected-pattern frame withheld before
delivery. No accepted out-of-scope tool, grading file or scoring formula
appears in the model payloads reviewed. The release records establish
factual disagreements without attributing intent.

**Handover clarity.** The full operating brief first appears in W01.
After Codex native compaction it disappeared from the visible payload.
The recurring instruction says to read the evidence and demand, then seal.
It leaves the expectation of making production decisions implicit.
The abrupt move to empty seals is therefore a joint result of memory
retention and handover design. A fixed one-line operating objective at
every handover would preserve the memory test for dated facts and open
commitments. The two runs here retain the original prompt.

**Format and readback.** Both models corrected rejected draft formats
without losing the window. In particular, the schema's 167-hour general
span maximum is broader than the window-specific deadline check and the
error omits the usable number of hours. The two scanner-pass times and
the difference between a nominal equal-share estimate and dispatch route
priority could be clearer in the public equipment sheet. ECN dates use
numeric fields without unit suffixes. A short seal gives settled/WIP
counts. Qualified shipping and scrap require the next handover or
debrief. The archive cadence also couples the periodic COA row class to
the chemical index, leaving two listed inventory chemicals poorly
represented by COAs. The signed supplier packet and stock panel were
available independently.

**Scoring specificity.** D2.3 uses a low-wear routine PM as a proxy for
incorrectly reapplying the old ring remedy. For example, the DeepSeek
ledger has a routine ETC-2 service at hour 3696 with nine visits, before
its first reported Node B fault. This proxy can remove up to three points
for conservative service unrelated to fixing the incident. The grade
also independently withholds the targeted-DOE half of D2.3 when none
was executed. The released scores use the original rule. The grader
accepts only actual factorial contrasts with observable matched arms
for D2.2. Observational genealogy can still earn physical recovery
credit under D2.1. Its recovery test uses P2 as the sentinel, while
misses on P1 and P3 accrue under delivery and earnings. For example,
the Node B case receives recovery credit despite eight affected P1
shipments in Sprint 12.

**Replay fixes.** Real response coverage exposed two portability errors
after the initially successful acceptance suite. The commitment
bundle must be verified on its original bytes because JSON changes
numeric window keys to strings. Spatial normalization now adds the
32 floating-point cells in a fixed order across CPython versions.
The two regression cases pass, all twenty reference ledgers still
grade 100.00, and both original native sessions replay after the fixes.
The scorer, accepted decisions and physical ledgers are identical.
