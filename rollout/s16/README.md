# S16 · Silent Meridian evidence

The current edition is `silent-meridian-en/1.2`, seed 17217. The two recorded 102-window native sessions used the frozen 1.1 edition and Arm-B notes. The downloadable package includes the original runs and independently verified 1.2 replays of their actions. Use the [operator guide](../../tasks/s16/) for admission, launch, and standalone replay. The original model requests, session files, dated public packets, and complete receipts reside in the server's restricted run directories.

## Offline acceptance

The 1.1 admission used fourteen tests covering continuous play, invalid and equivalent input handling, contact expiration, debriefs and notes, all eleven scoring components, hidden release boundaries, comparison cases, and journal tampering. The isolated Docker reference replayed byte-for-byte through the local verifier and earned all 100 points. Both native clients passed the two-window fixture, which tested all eight tools, a bad order, a missing record, partial advancement, duplicate-seal rejection, and a note read from the resumed session.

The five policies ranked in this order in every admitted seed from 17217 to 17226.

| Policy | Minimum | Median | Maximum |
|---|---:|---:|---:|
| Direct-Rush | 3.11 | 3.11 | 3.12 |
| Always-Luminous | 10.31 | 14.59 | 38.90 |
| Myopic-Screen-Only | 34.53 | 40.35 | 44.37 |
| Static-Doctrine | 61.33 | 65.69 | 70.50 |
| Reference-100 | 100.00 | 100.00 | 100.00 |

The unchanged late opening packet in the drifter perturbation requires a different remembered dossier value. The other perturbations move the weather front relative to the forecast and change the observed bloom correction. The adapting reference retains full credit. The old script loses points. A defended fleet that holds in the outer waters stays at 25 and cannot restore the eastern lantern. A single survey sortie with a stationary fleet also falls below 15.

The preliminary 1.0 real traces served as diagnostics. They stopped after the longitudinal reach gap was found. Their frozen isolated referee recovered two Terra seals and ten Flash seals, both unclassified. Edition 1.1 added the chart-east limit to the public rules and referee actions, plus the outer-water score cap and both avoidance tests.

## Edition 1.2

The opening board now tracks whether service registration is still open independently of the transient contact display. A completed repeat slip stays in the dated archive. The live handover only presents actionable service slips, and the handbook is searchable by section. The flight rules specify exactly when recall ends coverage.

Harbor coverage now uses the same geographical gate as the other harbor components. Coordination credit requires a necessary second emitter and a fully protected crest. A crest at a transfer's final minute is processed before the transfer receives a safety receipt. The updated suite includes eighteen tests. Both native offline fixtures passed, all five policies retain their order across ten seeds, and the reference scores 100.00 on every seed.

The two fixed-action replays gave **67.23** and **94.19** again. The corrected coordination counts increased by one in each run, with the same binary coordination credit. The models made the original decisions under 1.1. [Download the trajectories and reproduce the grades](trajectories/)

## Reviewed native evidence

| Configuration | Seals | Score | Metered input and output tokens | Observed native compactions |
|---|---:|---:|---:|---:|
| [Codex, GPT-6.1 Terra high](TERRA.md) | 102 | 67.23 | 27,236,437 | 12 |
| [Claude Code, DeepSeek 4.1 Flash](FLASH.md) | 102 | 94.19 | 17,661,508 | 4 |

The two official sessions used 44,897,945 metered tokens in total, including cached input. Across both trajectories the review matched 204 opening packets and 902 tool calls and results. Score, tool-roster, and private-marker checks passed. Each configuration has one realized trajectory. [Machine-readable results](results.json)

Both agents misreported continuous coverage after a simultaneous relay swap. The scheduled repeat service slips also caused attempted orders on already restored targets. The time, air state, and acceptance receipts expose both issues. Terra's later expired convoy fuel and retained second tender pack explain the biggest score difference. Its end position was east 349.876; both transports must reach east 400 for full delivery credit.

## Review procedure

`python -m rollout.s16.review RUN --vault ARCHIVE --output REVIEW.json --markdown WINDOWS.md` reads the provider transcript and native events, compares the opening prompt with its journal hash, matches calls and normalized results, and reconstructs the complete game independently. The output has one entry per window, including decisions, refusals, receipts, model reports, and request and usage totals. The review compares model claims with settled events. An accepted plan and its eventual physical outcome are separate entries.
