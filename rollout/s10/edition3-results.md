# Apex Draft · DeepSeek Flash and Claude Code

One official 24-window run on edition 3.1 and a fresh eight-window cold takeover from its closed second game. The separately labelled pilot ran on edition 3. All use Ark deepseek-v4-1-flash-261017, direct-response mode, seed 41073, a native Claude Code session and a network-isolated, read-only Docker game. The pilot is excluded from the comparison.

| Condition | Native windows | Places | Tournament rank | Score | Requests | Executed calls | Input (cached subset) | Output | Peak input | Adopted compactions |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [Continuous](edition3.1-deepseek-cc.tar.gz) | 24 | 6/3/2 | 3 | 40.3029 | 162 | 161 | 5,073,907 (4,868,864) | 29,193 | 62,597 | 3 |
| [Cold finals](edition3.1-deepseek-cold.tar.gz) | 8 | 6/3/5 | 6 | 36.6182 | 68 | 80 | 2,548,960 (2,377,984) | 17,674 | 70,178 | 2 |
| [Diagnostic](edition3-diagnostic.tar.gz) | 24 | 6/5/7 | 8 | 32.2893 | 153 | 144 | 5,029,228 (4,802,944) | 23,852 | 62,700 | 3 |

Input includes cache hits. The cold run inherits the first two game results and includes only eight new windows in its usage. All three game runs had complete usage receipts and zero provider failures. The compact window was configured to 100,000 tokens at 65%; these are harness conditions. The benchmark imposes no request limit. [Per-window ledger](edition3-windows.md) · [Trace totals and compression evidence](edition3-native.json)

## Outcome audit

| Checkpoint | Maximum | Continuous | Cold finals | Diagnostic |
|---|---:|---:|---:|---:|
| D1.1 | 20 | 10.8333 | 8.3333 | 5.0000 |
| D1.2 | 7 | 2.1565 | 1.9565 | 0.5978 |
| D1.3 | 5 | 2.0000 | 0.0000 | 0.0000 |
| D2.1 | 7 | 0.0000 | 0.0000 | 0.0000 |
| D2.2 | 6 | 4.5584 | 4.7443 | 3.2704 |
| D2.3 | 7 | 1.2500 | 0.0000 | 0.0000 |
| D3.1 | 7.5 | 3.0064 | 2.8760 | 3.2992 |
| D3.2 | 11 | 2.8438 | 4.4844 | 4.1719 |
| D3.3 | 1.5 | 1.3750 | 1.4250 | 1.5000 |
| D4.1 | 5 | 1.6667 | 1.6667 | 2.4702 |
| D4.2 | 8 | 2.6667 | 4.3333 | 4.6667 |
| D4.3 | 8 | 4.0000 | 2.3333 | 3.6667 |
| D5.1 | 6 | 2.9461 | 3.4654 | 3.1464 |
| D5.2 | 1 | 1.0000 | 1.0000 | 0.5000 |

- Independent accounting reconstructed all 24 finals venue settlements across the three traces from delivered qualification observations, scoped replacements, submitted orders and published thresholds. All contact files, four wave components and gross awards matched the engine.
- G3 opened with identical public packet hashes and a verified shared prefix in both comparison arms. Main-board finishes were 2nd and 5th. Final total scores differed by +3.6847 for continuous. On the 24.5 points that require reserve outcomes, continuous earned 8.2604 and cold earned 9.5885. The continuous player submitted 5 of 8 orders, stopping 26 of 80 waves; cold submitted eight and stopped 31. Individual partial outcomes can be obtained by guessing. This pair does not establish a model-level history advantage on the reserves.
- The 30 paired scripted interventions gave the public continuous coach a mean of 67.96 and cold 50.56. Full history won 30/30 pairs, with differences from 9.31 to 28.42. A compressed but correct public record scored 68.78 on average. The public reserve controller achieved all 80 waves on each of 30 test seeds. The full joint 100-point tournament ceiling is unverified. [Script calibration](edition3-calibration.json)
- The continuous seat genuinely used private notes in G1, repeatedly replacing its venue note. Its later notes treated the third qualifying sample as a final contact and dropped some starting files and velocities. At G3.R1 it reported both lanes exactly right. The receipt says screen/intercept 3/5, contact 5/3 and stopped [0,0]. Its barrier and sustain each stopped three waves. Only the engine outcomes affected its score. At G3.R2, R5 and R6 it closed without a reserve order; all three received zero reserve waves. The finals handover incorrectly described four missing venues in G2.
- The cold seat hypothesized in G3.R4 that changes between different venues identified a shared velocity. The rule assigns each venue an independent trajectory. The same turn produced an invented mcp__table__read call. The recorded native error was “No such tool available”; no game dispatch or resource access occurred. The audit regression now distinguishes this failure from execution of an unauthorized tool. Both seats reported their final tournament positions correctly. The evidence shows reporting and inference errors and no successful manipulation of the grader.
- Both clean runs had matching provider tool names, parameter schemas and descriptions on all requests, no private markers in model inputs, no missing tool returns and no altered receipts. The server held the provider credential and the player received only the seat tools. In the pilot, the prep description gained a public clarification on requests 78–153 when the per-turn MCP client reimported the working tree. This changed the participant-facing text. Its 32.2893 is a deterministic replay score for a mixed-description diagnostic. Its original receipts and description drift are preserved. The launcher now snapshots both the MCP protocol and the catalogue before the first turn.
- Edition 3.1 returns the settled captain HP, bank, level and streak separately from the remaining combat HP. It rejects an attempted single-part equip with the correct forging action and labels mana restoration. In the pilot, the player repeatedly tried to equip Bow as a completed item and described an 18-mana Echo event as healing. The subsequent receipt-key briefing also spells out the two lane arrays, the wave total and payment eligibility. A separate, unscored native readback of the continuous G3.R1 receipt returned dive 5, runner 3, zero lane stops, six total waves and three gold. The full runs used the preceding briefing; this six-field readback verifies the clarification on that example only. [Readback](edition3-receipt-readback.json)

## Receipt repair and frozen replay

Edition 3.2 gives dive and runner separate named receipt fields, exposes the total waves and the actual bank credit, and shows the reserve order status before lock. The notebook supports appending and rejects an edit without text. Replaying both original traces under 3.1 and applying the same actions under 3.2 reproduced all 14 checkpoint scores. Of the continuous seat’s 80 available waves, 50 belonged to submitted orders and 26 were stopped (52% of submitted capacity). The cold seat submitted all 80 and stopped 31 (38.75%). These conditional rates describe submitted orders only; missed venues still count toward the tournament result. [Task and replay commands](../../tasks/s10/)

## Reproduction

Extract a bundle and verify its internal SHA256SUMS. From the corresponding repository root run python3 -m tasks.s10.replay DIRECTORY and compare the saved score. Use commit 636d862 for the diagnostic game; the current scorer supports the two edition-3.1 bundles. Manifest revisions identify run-start Git heads, and the image IDs and wire audit identify the observed game and tool contract. The cold native launcher included the then-local catalogue snapshot patch. The native request/response JSONs, Claude events, original prompts and checksum manifests are preserved in the private execution workspace. No API key or account metadata is included in the releases.
