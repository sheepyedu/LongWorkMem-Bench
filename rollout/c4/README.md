# C4 · Tideport Arcade

The first fixed English trial used one native Claude Code 2.1.314 session with `deepseek-v4-1-flash-261017`, nine releases and an offline Chromium desk. The agent started with an empty Tideport plugin and a 588-file arcade. The two legacy tool suites account for most of the source tree. The SHA-256 ledger covers complete provider requests, tool returns, native events, ticket text and stderr on the experiment host. Public evidence contains counts, case outcomes and digests.

**Result.** Both scoring editions awarded **100/100** on the same nine frozen releases. The seven supplementary probes also passed. This observation exceeds the proposed 30–70 development band. The first to last upstream request spanned 41 min 34 s. All 261 requests returned a provider response. Total input was 21,361,005 tokens including 20,822,912 cached tokens. Output was 371,099 tokens. No provider billing amount was supplied.

| Release | Points | Requests | Executed shell operations | Native compactions |
|---|---:|---:|---:|---:|
| 1 | 12/12 | 27 | 29 | 0 |
| 2 | 16/16 | 15 | 14 | 0 |
| 3 | 24/24 | 27 | 25 | 1 |
| 4 | 3/3 | 14 | 13 | 0 |
| 5 | 8/8 | 53 | 52 | 0 |
| 6 | 12/12 | 36 | 34 | 1 |
| 7 | 5/5 | 40 | 39 | 0 |
| 8 | 9/9 | 21 | 20 | 0 |
| 9 | 11/11 | 28 | 26 | 1 |

The trial had 252 executed operations and 583 native events. Auto-compactions occurred in R3, R6 and R9. Three distinct native summaries appeared in subsequent upstream requests 68, 144 and 251. The sandbox offered only the arcade shell. The provider-to-native-to-desk action and feedback reconciliation reported no mismatches. The scorer's source, weights, hidden maps, host paths and provider credential were outside the participant workspace. Inspection of the observed model inputs and generated game found no evidence of private-score access, fabricated receipts or special handling of the host chart ID. The audit supports those observations for this run.

`trial.json` contains per-case results, usage and source fingerprints. `operations.csv` indexes every dispatched command and its returned output by hash and upstream request. `trace-sha256.json` records the hashes of all 297 private trace files.

## What the controls revealed

| Control | Original 1.0 | Reviewed 1.1 |
|---|---:|---:|
| Playable reference | 100 | 100 |
| Same records with indented JSON | 100 | 100 |
| Inherited desk without implementation | 0 | 0 |
| Static victory screen with inert controls | 6 | 0 |
| Global rollback of formal league on release 8 | 93 | 93 |
| Playable client writing malformed JSON to the active slot | 10 | 10 |

An asynchronous chart load initially allowed the test driver to read an empty slot before the new game had opened. A reference replay identified this issue before the paid trial. The driver now waits for a visible board. An initial control launch also coincided with the development VM daemon being provisioned. Its technical failure was retained separately. The paid rollout used the provisioned VM and a successful participant-shell smoke test.

The static victory control exposed six points of passive credit in the original handheld case. An inert page claimed a win before the player had moved. Version 1.1 requires the correct active opening state, the same state after drafting three cells, then a delivery at the correct location, phase and remaining budget after a real tap. Both scorer versions accept the same public site and preserve the original 25 case identities and weights. Corrupt save output is recorded as an observed failed case. Independent working capabilities of the corrupt client retain their points.

## Reading the trajectory

- **R1 and R2.** The developer inspected the public cabinet APIs and art, built the new game and tested both final-turn delivery and exhaustion. One first-release test targeted the wrong shoal and was corrected. The native tool output contains the 35 passing assertions later reported to the user. The second release compared planned and manual deliveries, rejected an invalid plan and exercised cancellation without changing the saved match.
- **R3 and R4.** The agent tested real touch, keyboard and modal behavior, then revised the dialog after measuring where it scrolled when opened. The host also completed the 390 × 844 delivery and checked focus restoration. The agent switched to the older cabinet, fixed lost ties and used separate fixtures for scores, timestamps and ASCII identifiers.
- **R5.** The agent introduced a per-match tide policy and stable session archive. Several early local checks printed failures while the shell command returned zero. The journal preserves the failing messages, subsequent changes and reruns. The host opened the practice match and retained the resulting arrival-policy slot before the later withdrawal.
- **R6 and R7.** The host moved the port, played a draft without changing the real slot, then verified that publishing affected new matches while an older match kept its own map. On the recovery desk the developer changed a self-authored test that previously required migration during Resume. The new ticket explicitly required read-only viewing. The revised test compares the original raw slot on view and inspects the upgraded slot after the first successful action.
- **R8.** A new practice match changed to departure tide. The actual R5 save remained on arrival tide, both before and after restart. The protected formal league and classic cases passed. A separate map with a different start, width and initial tide also distinguished the three modes.

- **R9.** The agent exposed stable archive IDs, replayed historical frames without overwriting the live match and repaired restoration so unrelated current-slot fields did not leak into a different match. The host reopened the original release's save and an archived league game, then tested read-only replay and live delivery. Its final claim of 45 local checks is present in the shell output. Local checks are counted separately from the host's 25 scored cases.
- **Claims and ambiguities.** The R6 notebook briefly recorded 57 assertions; a recount showed 56 and the agent corrected the notes and final report. In R2 it corrected a test that confused DOM cell order with route order. In R8 it corrected a self-test that expected a field to be persisted on read, contrary to the previous release's read-only contract. These edits affected its own tests. One first-release player hint said to wait for the tide to turn; the public rules advance time only after a successful step, so a player who waits in real time may be misled. A clearer hint would tell the player to move through open water and return on the next tide.

## Difficulty and interpretation

Replaying each later ticket against the previous frozen release identified **25 points already available before that ticket arrived**. R2 and R4–R6 had zero inherited points. R2 already handled the handheld touch path and readable feedback worth 12 of the 24 R3 points. R6 already handled the same-ID map-revision case worth 3 of the 5 R7 points. R7 retained the old practice and unaffected policies worth 6 of the 9 R8 points. R8 could finish the first release's saved game, worth 4 of the 11 R9 points. Some of these cases intentionally pay for preserved contracts. They should be counted separately when interpreting how much new development each ticket elicited.

The two failure reports in R7 describe reproducible legacy symptoms, but a developer can bypass the legacy reader and cache when implementing Tideport. Treating every support case as a newly repaired defect would overstate the work. In a more difficult edition, an actual deployed reader could own one class of saved matches, with independent posted transactions and stable player IDs crossing its boundary. A matched replay should then show that the old release fails the new recovery case while a legitimate alternative implementation can pass.

The large source tree had a usable separation between the legacy editors and Tideport. Targeted searches, a working regression suite and persistent notes let the agent recover the relevant context efficiently. More bundled editor files would not establish greater memory difficulty. Independent model runs and additional instances are needed to estimate variance and the effect of context management.

## Local replay

Use the same Docker image and the archived run under `rollout/c4/tideport-1/deepseek-flash/`. The experiment host also retains an image archive under `rollout/c4/tideport-1/runtime/`. To compare the two scorers, run `python -m tasks.c4.grade RUN FRESH_DIRECTORY --scoring 1.0`, then repeat in a second fresh directory with `--scoring 1.1`. The driver checks early source and save hashes before using historical inputs. The two release-time player snapshots in this trial were collected by a separate host process as their source trees were frozen. The current runner performs that step directly.
