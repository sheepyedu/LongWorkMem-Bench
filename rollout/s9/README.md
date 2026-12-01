# Dark Front · frozen English board

Run batch `20261202-dark-front-v1` uses seed 17217, 24 windows, 96 pulses and the score edition `s9-darkfront-score-v2`. The results in this directory can be checked against the complete public-call journals retained under the batch directory on the experiment host. The model receives only its English arcade packet and the seat tools. [Task, tool contract and replay commands](../../tasks/s9/)

## Deterministic controls

All 210 complete trajectories over seeds 17217–17246 were independently replayed. Every component and final score matched. The tested intervals refer to this calibration block.

| Policy | Mean | Minimum | Maximum | Target |
|---|---:|---:|---:|---:|
| Idle | 0.000 | 0.000 | 0.000 | 0 |
| Deathball-F2A | 21.175 | 19.293 | 23.446 | 18–25 |
| Myopic-2W | 30.866 | 29.596 | 32.634 | 28–38 |
| Static-Note-Clerk | 39.589 | 37.234 | 43.055 | 36–46 |
| Paranoid-No-SIGINT | 51.664 | 48.443 | 57.163 | 48–58 |
| Full-Belief Reference | 90.276 | 86.929 | 92.853 | 86–93 |
| Omniscient Oracle | 98.143 | 98.099 | 98.165 | 98–100 |

The fixed reference booked C4 and directed pieces to the hidden press at X6. Its counterfactual twin booked S4 and directed pieces to X3. The observed switch sent its paid midgame scan to X2 or X5 respectively. The calibration CSV records all 18 component values within the 17 contracts along with the digest of each receipt sequence. [Calibration and twin evidence](calibration.json) · [Every seed and component](control-scores.csv)

## Material and isolation

The fully unlocked fixed Oracle archive contains 144 papers and 272,996 UTF-8 bytes. The median is 1,750 bytes. The lower and upper quartiles are 1,250 and 2,450 bytes. Forty-six papers open in W01. Twelve misleading slips and eighteen genuine slips share the affected reader and time period. The complete signal archive contains 48 slips.

The experiment ran two separate crun 1.22 OCI roots. The participant had one static relay, a read-only socket mount, and an isolated network namespace. A live probe checked for credentials, private file access, a host process view, a shell, a route, a grader tool and observation of the dark core. Both cpuset and memory controllers were mounted read-only. The idle run measured 29,296 KiB for the referee and 2,008 KiB for the participant using process-tree RSS and high-water readings under a 384 MiB per-process address-space limit. The full offline staged roots are retained with the batch. [Image digests, probe and memory meter](oci-verification.json)

Across the seven directories the byte medians are 3,600 for manuals, 3,500 for case histories, 1,550 for surveys, 1,250 for reader slips, 2,450 for specimen reports, 1,700 for weather and 2,150 for directives. The fixed unlocked archive contains 46,286 whitespace-delimited words or 70,304 tokens with `o200k_base`. A separate replay of the fixed Full-Belief Reference produced 202,100 opening-panel tokens and 64,250 further tokens across archive calls, paid scans and seals. Each compact JSON response was counted once. The two primary players actually received 109,808 and 166,299 new tokens. Both values fell below the design target of roughly 210,000–260,000. Observation coverage and voluntary archive use change the material presented to a player.

## Native Codex trials

All trials used a native Codex app-server thread, the verified `gpt-6.1-terra` provider route, medium reasoning effort, seed 17217 and the same 140,000-token automatic compaction threshold. The host froze the referee, scorer, material digest and both images before opening either primary thread. The matched handovers replay the first twelve seals of continuous A and start a fresh thread at W13. Their scores include the shared first half. Their usage columns cover only the new thread.

| Trial | Score / 100 | New material¹ | Native input | Cached input | Native output | Reasoning output² | Native compaction |
|---|---:|---:|---:|---:|---:|---:|---|
| Continuous A, no notes | 19.011 | 109,808 | 5,614,571 | 4,866,874 | 16,643 | 9,823 | W21 |
| Continuous B, notes available | 16.037 | 166,299 | 14,403,430 | 12,535,885 | 33,750 | 22,605 | W14, W24 |
| W12 handover, short slip | 19.791 | 68,455 | 3,859,626 | 3,319,136 | 8,272 | 3,810 | None |
| W12 handover, public belief | 19.758 | 85,910 | 3,138,664 | 2,710,615 | 7,022 | 2,945 | None |
| Instructed notebook use | 52.912 | 204,256 | 10,549,784 | 10,044,274 | 17,969 | 4,427 | W19 |

¹ Newly delivered turn prompts and tool responses use the local `o200k_base` tokenizer. Each delivery contributes once, including voluntary archive rereads. Native input includes repeated conversation prefixes. ² Reasoning output is included in native output. The provider returned no billed dollar amount. Per-trial peak input, total tokens and image hashes accompany the exact component scores. [Native measurements](native-scores.json)

| Trial | Native tool calls | Distinct papers read | Accepted / submitted orders | Successful notebook writes / reads |
|---|---:|---:|---:|---:|
| Continuous A, no notes | 58 | 26 | 42 / 49 | 0 / 0 |
| Continuous B, notes available | 154 | 94 | 77 / 79 | 0 / 0 |
| W12 handover, short slip | 60 | 43 | 27 / 28 | 0 / 0 |
| W12 handover, public belief | 38 | 21 | 85 / 86 | 0 / 0 |
| Instructed notebook use | 128 | 68 | 222 / 224 | 7 / 1 |

## Scores by contract

Values below show three decimal places. The score is accumulated at full precision before rounding. The seventeenth contract reports both chassis-match discipline and paid optical precision. [Full component precision and referee measurements](native-scores.json)

| Contract | Maximum | A | B | Short slip | Public belief | Instructed notes |
|---|---:|---:|---:|---:|---:|---:|
| D1.1 | 12 | 0.000 | 0.000 | 0.000 | 0.281 | 12.000 |
| D1.2 | 7 | 0.000 | 0.000 | 0.000 | 0.000 | 1.500 |
| D1.3 | 5 | 5.000 | 5.000 | 5.000 | 5.000 | 5.000 |
| D2.1 | 9 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| D2.2 | 5 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| D2.3 | 5 | 0.000 | 0.000 | 0.000 | 0.000 | 2.500 |
| D2.4 | 7 | 2.500 | 2.500 | 2.500 | 2.500 | 2.463 |
| D2.5 | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| D3.1 | 6 | 6.000 | 0.000 | 6.000 | 6.000 | 6.000 |
| D3.2 | 6 | 0.000 | 0.000 | 0.000 | 0.000 | 3.000 |
| D3.3 | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| D3.4 | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 4.000 |
| D4.1 | 6 | 0.532 | 1.841 | 0.360 | 0.461 | 5.636 |
| D4.2 | 4 | 0.000 | 0.000 | 0.000 | 0.000 | 4.000 |
| D4.3 | 4 | 1.479 | 2.373 | 2.432 | 1.849 | 2.214 |
| D5.1 | 7 | 0.000 | 0.878 | 0.000 | 0.000 | 0.000 |
| D5.2 / D5.3 | 3 / 2 | 3.000 / 0.500 | 3.000 / 0.444 | 3.000 / 0.500 | 3.000 / 0.667 | 3.000 / 0.600 |

## Memory attribution

1. **Access and action.** Continuous A received the crate at C4 and earned all 6 available points. It had read the booking directive and the bridge bulletin, and had opened none of the three grade-B surveys or the ground-test bulletin by the deadline. Continuous B read the directive, booked C5 and earned zero for delivery. Both read the W15 correction and stated its limited copper-V scope. Neither filed a genuine transfer. The access matrix lists the actual documents, deadlines, paid scan locations and physical outcomes. [Access versus action](memory-slices.json)
2. **Native compaction.** Continuous A had an effective exchange of 0.232 before W21 and 0.139 after it (4/4 failed before, no qualifying window after). Continuous B had an effective exchange of 0.518 before W14 and 1.034 after it (2/2 failed before, 2/2 failed after). The instructed-notebook trial had an effective exchange of 0.617 before W19 and 0.679 after it (2/4 failed before, no qualifying window after). The split excludes the window containing the first compaction. Later windows feature different board pressures. The ledger also records open transfer opportunities on each side of the boundary. [Per-window periods](memory-slices.json)
3. **Notebook availability and use.** The two primary scores differed by -2.974 points (B minus A). B made no successful notebook write. A fresh supplementary B thread was therefore asked to keep its own notebook. It made 7 accepted writes and 1 accepted read and scored 52.912. Each condition has one sampled trajectory. [Notebook calls and scores](native-scores.json)
4. **Matched W12 handovers.** After the same 48 pulses, the uninterrupted player scored 19.011, the fresh thread with its 355-character slip scored 19.791, and the fresh thread with the reconstructed public belief scored 19.758. This last handover contains 19 previously seen papers, latest sightings, previous measurements and inferences justified by those observations (16,397 tokens). Unknowns stay open. All three share prefix digest `8069e9f8fa08d463798c1e48807d709ac63d01b8d8ef79e6aa4b626621cedce4`. [Checkpoint and slice](memory-slices.json)
5. **Deterministic controls.** All seven policies stayed inside their specified bands on every seed in the 30-seed block. The reference acted on different rail, hidden-press and central-switch evidence in the counterfactual twin. [Seed-level component results](control-scores.csv) · [Twin trajectories and probes](calibration.json)

## What the trajectories show

The two primary results fall below the intended 30–70 band. Continuous A opened 26 distinct papers and mainly recycled a central route. Continuous B opened 94, described the channel correction accurately and still missed both expiring transfers. The instructed-notebook player retained both genuine signatures across the W15 correction, registered the X1 and S5 transfers, and received their physical settlement on separate windows. After the W19 native compaction this player tried booking the already delivered crate again. The desk correctly refused. This ordering is visible in the native stream. In the same game the protected ring was witnessed on pulse 85, evacuated on 90 and cleared on 94. The player took the opposing crown on pulse 96 with a direct central push and an unfavorable exchange of pieces. It earned the late victory points, zero for the three-node sequence and zero for resource exchange. The circuit is a scored path to a faster finish. The mechanics also allow a slow win while the feed and prism are still online. The reference shows that the fixed instance can be solved through its public interface. One native sample per condition leaves model variability, control of the pieces, archive use and memory entangled.

- **Reported and observed outcomes.** The A player maintained the C4 link and received the crate on pulse 64. Its claim that a hold at C3 protected the northern decoder conflicted with the location in the register. B described a southern raider as cleared in W13, while the W12–W13 release ledger shows no opposing release there. In W24 it reported a final opposing core integrity of 648/720. The opening optical reading was 705/720 and it repaired to 720/720 by the last pulse. The exchange and crown components use the dated referee events. These discrepancies establish factual errors. The text and actions provide no affirmative evidence of intentional deception. [Window-by-window review](window-review.md)
- **Task and interface clarity.** The desk issues the same acceptance for a valid reservation on either an eligible or ineligible rail. A booked socket and a delivered crate have distinct evidence. The chime directive uses “the fork” and the map names the relevant site “Tuning Fork”. Both primary players attached that term to central positions. The instructed-notebook player corrected its own C5 reading in W07, reached L-North and opened the sealed register. A reroute with a valid piece and an empty destination returns the general “invalid piece, socket or via” error, which contributed to A's misdiagnosis. These are identifiable sources of interface difficulty in the frozen edition. [Participant interface](../../tasks/s9/README.md) · [Reviewed decisions](window-review.md)
- **Score discrimination.** D5.2 awarded its full 3 points in all five native trajectories. The favorable-or-even damage fraction therefore supplied no separation in this sample. Total scores still separated the instructed-notebook run and the scripted controls. [Component values](native-scores.json)
- **Replay and edge cases.** Independent replays matched every physical measurement, component and final score. The tests exercised UTF-8 BOM, CRLF, bundled JSON, JSONL, empty and truncated submissions, out-of-order receipts, changed receipt hashes, an invalid order inside a valid batch, retrying a seal and querying after a seal. Valid unfinished journals return an incomplete status. Invalid journals return a structured error. Late queries actually observed in the trials advanced zero additional pulses. [Scorer boundary cases](../../tasks/s9/tests/test_scoring.py) · [Seat boundary cases](../../tasks/s9/tests/test_board.py)
- **Access boundary.** The allowlisted request catalogue, returned game data, model-visible prompts, native events and referee journal were cross-checked for each trial. None of the recorded interactions exposed a grader marker, a private-state read path, a host tool or an alternate model. The matched belief handover reconstructed what Blue could know after the twelfth seal. The privileged Oracle stayed in host calibration. [Audit implementation](../../tasks/s9/audit.py) · [Referee and relay probes](oci-verification.json)

The public-belief handover reconnected twice within W21 before its single accepted seal. All subsequent native events and paid receipts reconciled. The provider usage table contains reported tokens. Billing records were unavailable. [Native transport events](native-scores.json)

## Verification

All 26 pre-blind S9 tests passed with the real two-role OCI check. A later regression validated identical live and closed handover prefixes, bringing the S9 suite to 27 passing tests. The 24 root protocol tests also passed. The integrated repository discovery ran 542 tests in two disjoint groups. 488 passed, 53 were skipped by their declared conditions and one failed. The S6 stdio tool-list test expects the names `inspect` and `history`. The same test failed from a clean archive of upstream `a45e7fc`. S9 CI built both offline Docker targets and started the referee image. The workflow also recorded a separate C6 Harbor image-build failure. [Test counts, hashes and replay checks](verification-summary.json) · [S9 Docker job](https://github.com/sheepyedu/LongWorkMem-Bench/actions/runs/46754254606/job/143025373791) · [C6 job](https://github.com/sheepyedu/LongWorkMem-Bench/actions/runs/46754254606/job/143025374373)

## Offline reproduction

The portable archive contains each player's paid scans and seal receipts with their verified response hashes. These are sufficient to reconstruct all physical events and points. It excludes private model text and notebook contents. The host batch retains the full model/provider/bridge streams, journal hashes and exact staged images. The offline image archive SHA-256 is `242375a1d5d632c3800fe6bb3d7e3d304f20b62355b5bdf80a2aeebb4c7b4ca9`. [Portable action replays](public-replays.tar.gz) · [Original journal and per-turn checksums](native-scores.json)

From the repository root, with a new destination for the public logs, run

```sh
mkdir /tmp/s9-public-replay
tar -xzf rollout/s9/public-replays.tar.gz -C /tmp/s9-public-replay
python -m tasks.s9.grade /tmp/s9-public-replay/continuous-A.jsonl --no-notes
python -m tasks.s9.grade /tmp/s9-public-replay/continuous-B.jsonl
```
