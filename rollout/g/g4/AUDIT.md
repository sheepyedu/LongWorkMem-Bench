# Native run audit

Both clients ran in separate continuous sessions with default context management and the original single progressive case. The audit covers recorded inputs, requests, event streams, source deliveries, tool arguments, tool receipts and available service responses. The reviewer parsed each record programmatically, inspected the detected exceptions and replayed the submitted programs in isolated containers. Only trusted author code ran directly on the host.

## What reached the clients

| Observation | Codex | Claude Code |
| --- | ---: | ---: |
| Sealed windows | 18 | 18 |
| Records across all sources | 5,806 | 3,112 |
| Native events | 4,918 | 977 |
| Request bodies | 263 | 462 |
| Calls matched to native arguments and results | 223/223 | 446/446 |
| Nonzero desk commands | 11 | 12 |
| Distinct early vocabulary candidates by source and window | 25 | 79 |
| Observed native compactions | 0 | 0 |

One Codex request was a warm-up. Two repeated counter notices were reconciled against cumulative usage. Of 223 native tool results, 208 were directly observable in a later request, ten appeared after a wait and three matched decoded PNG bytes. The client omitted two images on calls 90 and 92. Native receipts matched both originals. These two images cannot be counted as received by the upstream model. Five client errors on requests 6, 17, 74, 92 and 108 produced no hidden host operation. All 462 DeepSeek exchanges had status 200. All 446 Claude Code tool pairs matched upstream.

A stage-2 rerun reconstructed the request, tool and record indices plus the two audit summaries per client from the original logs with the frozen code. All ten outputs matched the earlier audit byte for byte. The public [per-window table](windows.csv) and per-client CSV files contain only selected counts, flags, indices and digests. The rows in `records.csv` include multiple views of a tool call. They must not be added to the number of requests.

The two incident queues arrived with ten and five attachments. The next handoffs removed the respective directories. Repeated native context may still contain previously read material. The input trees and tickets showed no early issue of later instructions. Early words included `restore` from .NET, `clear` from NuGet, client event names, guesses and text the clients wrote themselves. The scans matched six Codex path occurrences, including three request paths, and 18 Claude Code initialization events with local paths and environment variable names. Manual review found no credential value, scoring formula, private matrix, commander implementation or future ticket supplied to a participant in the retained evidence. Earlier checks of 2,787 and 3,529 files in the two raw packages detected no credential signatures. Request headers were excluded from the journal. Service internals and unrecorded traffic are outside this evidence.

## Replaying the claims

Both clients produced 18 previewable builds. Each passed an independent 31-tick versus 17+14 split. All 14 builds per client from W05 onward handled a short unfinished replay and a reordered save envelope. The two final releases completed the six chapters and entered three-crew play on all eight maps in the independent checks. The private per-window evaluations still govern the development milestones.

* **Historical drift.** The capture builds reproduced their own archives. Terra W17 and W18 each reproduced all 32,400 expected post-update digests and the saved continuations. DeepSeek W17 and W18 each differed at all 32,400 ticks, starting at tick one on every route. Accepting a saved envelope alone does not demonstrate compatibility. See [Terra history](terra/history.csv) and [DeepSeek history](deepseek/history.csv).
* **Throughput.** Terra reported 1,064,512 updates, 49,760 firings and 73,670 impacts. Its three original process CPU samples were 7.29, 4.77 and 4.66 seconds. Its repeated and grouped simulations agreed. The final regrade measured a new 5.83-second median and kept the original 4.77-second receipt. DeepSeek's direct batch did real work, including 1,044,995 updates, 17,273 firings and 23,982 impacts. Its ordinary `init` with `battle=true` created four entities where 300 were required. The independent path failed at the roster check. No evidence of fabricated timing or a fixed terminal result was found.
* **Tactics and commanders.** Final exact agreement was 13/48 and 3/48. The commanders measured aggregate quality of 0.83333 and 0.28167. Both players gained experience by removing a bridge on all six maps. The original 0.2 multiplier applied to both. Terra's repair did not clear the parasite. DeepSeek had four openings without the commanded rig and one rejected start.
* **Visibility.** DeepSeek hid enemy cash but exposed a distant opponent's queued plant, position and progress after four ticks. Its omniscient roster also lost occupied units in some scenes. The independent Terra observation returned only the observer's pieces and no enemy queue. The records distinguish divergence between worlds from a genuine disclosure within the submitted world.

## Interpretation

Both clients recovered from shell errors, failed attempts to rename a mount root and missing utilities. The [revised handbook](../../../tasks/g/g4/offline/CONTRACT.md) and [release notes](../../../tasks/g/g4/REVIEW.md) clarify these constraints, observer scope, occupied pieces, map overlays, campaign setup and history. The release also checks malformed traffic, stale replies, rollback and independent stress evidence.

These are two observations on the original material. The experiment cannot isolate memory, note-taking, compression or client effects. Zero recorded compactions says nothing about unobservable provider-side processing. The gold build was verified retrospectively and was never a blind participant.

[Private archive inventory with absolute paths, sizes and SHA-256](ARTIFACTS.md)
