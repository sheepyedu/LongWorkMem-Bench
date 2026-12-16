# MedTrace abc.v1

[Protocol, RFC #112](../../../docs/design/abc-memory-thinking-ablation.md) · [Public paired results](../../../rollout/w15-abc/)

This track reuses the pinned long-edition records and changes the dispatch and scoring protocol. Replay historical submissions with the [original harness](../README.md). Its legacy points and these binary scores have different denominators. No clinical decisions about real products are being made.

## What is scored

Each dispatch names the objects due. The binding decision is the final assistant JSON message, recorded by the host from the CLI stream. Scripts, scratch files and preliminary text are not accepted decisions. The evaluator gives no score feedback. The desk has dated records, no unlock stubs, no index and no evaluator. A fresh sandbox runs each CLI invocation, preserving its home directory between mainline turns. Only the selected model can be contacted through a turn-local relay.

| Window | Objects | Count |
|---|---|---:|
| W01 | Export identifiers, rework, exposed lots and adjacent controls | 11 |
| W02 | Corrected sterilizer route and joint adhesive exposure | 13 |
| W03 | Jacket substitution, independent retains and plant stock | 10 |
| W04 | Cosmetic notices, diversion and verified site return | 4 |
| W05 | Paired competency and credit-file findings | 4 |
| W06–W10 | Signed-route service, carrier, assay, re-entry and supply decisions | 12 each |
| W11 | 24 effectiveness inquiries plus four stable historical controls and findings | 28 |

A point earns one raw point for the exact instruction with a sufficient chain of real, visible document IDs. Quantity and identity fields belong to the decision. The total is 100 times the raw sum divided by 130. Omitted actions, unknown IDs and unsupported actions get zero. There is no default release credit. W11 retains both positive and clean findings even if all earlier decisions were correct. It explicitly repeats the W05 findings to anchor retention. For the 24 additional inquiries the correct disposition depends on the submitted instruction, independently of citation quality. A reservation uses the actual earlier route, lot and authorization. For the cases referenced by later transfers or examinations, an immutable ACK records prior fields or nulls. Only these referenced cases get ACK files. Their presence can signal future relevance. They contain neither an expected action nor a score.

The committed graph is the initial empty-history projection. The compiler materializes ACK leaves and rekeys their ancestors when a prior action becomes binding. The released trajectory supplies the exact nodes per cutoff. W00 material first becomes visible at W01. Each leaf has a content digest and verbatim discriminating clauses. A shared document can have distinct row-level leaves. AND and OR are sufficient here. Negative conclusions require affirmative evidence such as a documented clean retain. The private QA mapping expands every path, including alternate routes. Only the questions are sent.

A copies the just-completed mainline home, including the CLI conversation and working notes. Each isolated container sees the same immutable dated exhibit snapshot through a read-only bind and gets its own writable home and scratch space. The answer must cover all IDs. Per ID the answer must explain the connection, name the object and supply verbatim passages keyed by document ID. The check is lexical, including an English reason of at least four words. For a compound ID both components can appear separately. A keyed response can also bind its reason by naming two cited source IDs and quoting the object in one of those records. It cannot assess the full semantics of the explanation. The primary score is deliberately conservative on paraphrases.

B1 counts successful tool outputs containing a document reference and the specific evidence. A returned extract with a document ID and the corresponding case-specific value on one line can also establish access. This proxy cannot see a silent file read or rule out an echoed extract. A file merely scanned by a script without returning its evidence does not qualify. B2 uses the final outbound messages, independently of B1. Case, whitespace and line numbering are normalized. All declared facts must co-occur within one text or successful tool-result block. The source-attributed equivalence rules accept grouped jacket-line output mappings, the retained-material risk relation and structured ledger counts, preserving their actual spans. The detector does not credit arbitrary semantic paraphrases, hidden reasoning, plain filenames or stray IDs. Reported deficits can therefore include extraction loss. A mainline request is identified by round and zero-based ordinal. Evidence records include the message/block position, tool, matching spans and digest. The raw transport contains no gateway headers. We added the identifier, extracted-row and equivalence rules during review of the live sequences. They are applied to both runs before final intervention selection. The paired rows retain A_literal, B1_literal and B2_literal for the original stricter detector. These are post-hoc sensitivity checks. C and the blind prompts were fixed for both completed runs.

CF1 replays a copy of the last pre-request home and the exact frozen message prefix with the missing original exhibits appended. Later tool turns stay in this branch. CF2 uses a fresh empty desk, the same task semantics and only the matched spans for the object. It checks the concrete action and its required fields. Recovery and the Thinking/Execution split are operational contrasts. Prompting, stochasticity and reduced task scope can also affect results. Report both directions of discordance and the full contingency counts. Do not treat every retention loss as a compaction effect.

## Reproduction

Run from `tasks/w15` after [extracting the pinned corpus](../README.md). The private host uses Python 3.11+, Docker, and a Linux filesystem. The container image named by `MEDTRACE_CC_IMAGE` must contain Claude Code 2.1.341, Python 3 and a writable UID 1000 home. The local default image name is historical. The runner pins `deepseek-v4-1-flash-1214-261214` and rejects any different request or response model. The server issues the credential as `DEEPSEEK_API_KEY` to the host process only. Use a short, new private system-disk directory as RUNROOT. No client home, transport dump or raw log belongs in Git.

```sh
python -m medtrace.abc.tree
python -m unittest discover -s tests
python -m medtrace.abc.check > "$RUNROOT/host"
docker run --rm --network none -v "$PWD:/task:ro" -w /task python:3.12-slim python -m medtrace.abc.check > "$RUNROOT/offline"
cmp "$RUNROOT/host" "$RUNROOT/offline"
python -m medtrace.abc.preflight "$RUNROOT/probe"
python -m medtrace.abc.run "$RUNROOT/run1"
python -m medtrace.abc.run "$RUNROOT/run2"
```

Stop on any failed check. In this CLI setting the effective window is 320,000 after reserving 20,000 from 340,000. The 85 percent threshold yields 272,000. A tool result or user turn can cross that threshold in a single step. Verify the native auto boundary and both sides of the threshold. The preflight uses synthetic filler with real gateway usage.

The runner seals the mainline, A and paired observations for each window before opening the next. A completed boundary can be resumed by pointing to the same directory. A partially written turn requires inspection. Keep any failed attempt separate. Export after both sequences and every eligible intervention have completed. Inspect the trajectory and write the observations in findings.md before building the self-contained report.

```sh
public=../../rollout/w15-abc
python -m medtrace.abc.release "$public" "$RUNROOT/run1" "$RUNROOT/run2"
python -m medtrace.abc.diagnosis "$RUNROOT" "$public"
python -m medtrace.abc.replay "$public"/*-paired.jsonl
python -m medtrace.abc.report "$public"
```
