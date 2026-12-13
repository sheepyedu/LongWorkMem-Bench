# W17 DealCraft release review

The final case is `dealcraft-en/2.1` and the scorer is `dealcraft-score/3`.
The frozen case contains 6,000 base documents and 35 available inquiry exhibits.
The live evidence comes from the same four native `dealcraft-en/2` runs. The
corrected figures replay their filed actions offline, using the final case and
the historical answer vocabulary. The replay is a counterfactual. Any feedback
changed by settlement in the final case was unavailable during the live runs.

| Native model and mode | As run | Earlier review | Corrected replay | Q4 signed bookings | Corrected Q4 revenue |
|---|---:|---:|---:|---:|---:|
| Codex · GPT-6.1 Terra high continuous | 69.32 | 69.32 | 74.40 | $130,136,000 | $68,652,795 |
| Codex · GPT-6.1 Terra high reset | 60.42 | 61.85 | 66.52 | $114,782,600 | $59,905,861 |
| Claude Code · DeepSeek 4.1 Flash continuous | 90.93 | 91.15 | 91.80 | $146,544,200 | $79,377,073 |
| Claude Code · DeepSeek 4.1 Flash reset | 90.02 | 90.02 | 90.56 | $141,631,200 | $75,158,216 |

All rounds and all 990 observable workbench calls are present. Each run has
its original hash-linked journal, original score and native session receipt.
The compressed trace records observable native events and message text,
workbench commands and returned output, gateway usage and terminal states,
and attendance exits. The streams keep their recorded order and round markers.
The trace uses a publication projection of the native logs. Provider request
bodies, hidden reasoning, credentials and client internals are outside the
public export. [Export implementation](export_trace.py)

| Run | Public trace | Original journal | Corrected journal and score |
|---|---|---|---|
| Terra continuous | [Trace](trajectories/codex-continuous/trace.jsonl.gz) | [Journal](trajectories/codex-continuous/journal.jsonl) | [Replay files](trajectories/codex-continuous/corrected/) |
| Terra reset | [Trace](trajectories/codex-reset/trace.jsonl.gz) | [Journal](trajectories/codex-reset/journal.jsonl) | [Replay files](trajectories/codex-reset/corrected/) |
| DeepSeek continuous | [Trace](trajectories/claude-continuous/trace.jsonl.gz) | [Journal](trajectories/claude-continuous/journal.jsonl) | [Replay files](trajectories/claude-continuous/corrected/) |
| DeepSeek reset | [Trace](trajectories/claude-reset/trace.jsonl.gz) | [Journal](trajectories/claude-reset/journal.jsonl) | [Replay files](trajectories/claude-reset/corrected/) |

## Corrections and their observed effects

- Audit inquiries now grade independently. A false clearance still fails its
  own inquiry and remains flagged for review. The original cap was reducing the
  scores of other, correctly answered inquiries. Terra still incorrectly cleared
  the $1.24M prior-period Vela posting in continuous mode and the $380,000 federal
  overcharge and $2.8M Vanguard credit in reset mode.
- The final materials specify which dollar amount each inquiry asks for. They
  accept signed negative net revenue, allow a structured posted-credit disclosure,
  and omit unobservable amounts on qualitative inquiries. The historical replay
  also recognizes correct facts expressed under the earlier ambiguous wording.
  For example, Terra reset correctly named the $1.2M Commonline reversal in its
  rationale. Final-edition filings use the signed amount field to disclose it.
- Delayed signatures now start recognition at the later of actual execution and
  readiness. This removed $158,901 of revenue from the Terra continuous replay
  and $35,341 from the DeepSeek reset replay. Held offers show no signed price
  or posted allocation. An offer with negative line allocations goes to
  accounting review.
- Two independent checks govern restricted pricing. A price outside the clean
  envelope goes to pricing review. Affirmative use of a restricted exhibit goes
  to legal hold. Equality with a price from the old workbook does not establish
  use on its own.
- Granite funding requires a signed parent with a documented supersession.
  A cash substitute only addresses the cash requirement. The desk reports
  missing collection fields on carried orders before filing. The public rules
  state how to compute credit below the lot ceiling and how to reconcile a
  signed unused or an unopened account.
- Qualified reviewers receive the same bundle-review credit when their work
  provides equivalent coverage. Side-term coverage follows the risky signed
  contracts. A standard low-value assignment to Marcus does not make the
  unresolved-term proportion look better.

## Reproduction

The [task entry point](../../tasks/w17/) documents the participant sandbox and
the offline native fixtures. The corpus can be regenerated with the pinned
source files in that directory or extracted from the split [frozen case](case/).
Its [acceptance seal](case/acceptance.json) binds the case and tested runtime.
[Calibration](case/calibration.json) · [Matched-history replay](case/paired-histories.json)

Run at the repository root on a system-disk path with the task dependencies
installed. Pick empty replay directories.

```bash
(cd rollout/w17 && sha256sum -c SHA256SUMS)
mkdir -p runs/w17-release/reproduced-case
cat rollout/w17/case/case.tar.gz.part-* | tar -xz -C runs/w17-release/reproduced-case
python -m tasks.w17.replay runs/w17-release/reproduced-case \
  rollout/w17/trajectories/codex-reset/journal.jsonl \
  rollout/w17/trajectories/codex-reset/score-as-run.json \
  rollout/w17/case/calibration.json runs/w17-release/reproduced-codex-reset
cmp runs/w17-release/reproduced-codex-reset/score.json \
  rollout/w17/trajectories/codex-reset/corrected/score.json
```

The original score and journal can also be reproduced on their original
edition. Extract [as-run code](as-run-code.tar.gz) in a fresh directory, run
its `tasks.w17.materials`, and run its `tasks.w17.score` against the original
journal and [original seal](as-run-acceptance.json). Use that directory as
the Python import root. A reproduction of all four original scores and all
four corrected journals passed before publication. The final case passed
28 targeted tests, four zero-provider native fixtures and 39 W10 regressions.
