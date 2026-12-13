# G2 · Night Garden verification

**100.00 / 100.00** on `ruleshift-native-score/3`, with the same result in the independent offline replay. All 29 weighted checks and 12 retention checks passed. Regrading a fresh copy of the seals using the original host runner reproduced the same grade JSON byte for byte. [Compare the 41 rows](proof/checks.csv) · [Read the measurements](proof/verification.json) · [Play the game](README.md)

## What the score measures

This is a retrospective check of the finished C# application. All ten campaign snapshots contain the same 18 game files from [b183bd3](https://github.com/sheepyedu/LongWorkMem-Bench/commit/b183bd37bdd34acfba2ec526b78fc6ea4e70f173). The host released the normal tickets, obtained the W03 and W05 keyboard recordings from the running program, removed the W06 inbox and restored the Classic handoff at W09. No model was given the work orders in this verification. The result measures product behavior across those checkpoints and cannot establish long-context performance.

| Setting | Value |
| --- | --- |
| Instance | `ruleshift-native-en/2`, B, seed 17217, progressive campaign |
| Game tree | `c4f16848ecae1bf529ede5951525b9ed38a289fd` |
| Runtime | Linux x64, .NET SDK 8.0.428, native SDL2 software renderer, X11 |
| Assessment | Repository grader on the host with separate offline player and display containers |
| Independent replay | Same sealed submissions with the grader, Xvfb and player in a single network-disabled container |
| Score difference | 0.00 points, identical status, weight and award on 41 rows |

[verify.py](verify.py) uses the original grading and event timings. [offline.py](offline.py) rechecks the seals, checks each project against the gold sources and changes the process transport for the second run. It starts the display and player as children, reads player RSS from procfs and requires loopback-only networking without a Docker socket. The inspector, input events, oracle, search and scoring logic are shared. This second arrangement is for the trusted gold project only. On the managed host the Docker launcher applied the capability drop and no-new-privileges settings through `setpriv` at process start.

## Campaign

| Window | Product behavior | Weighted checks | Retention checks | Score |
| --- | --- | ---: | ---: | ---: |
| W01 | Boot, grid, chained pushes, undo | 4 | 0 | 9 / 9 |
| W02 | Reactions and distinct stack occupants | 2 | 0 | 7 / 7 |
| W03 | Production, teleportation, first capture | 2 | 0 | 6 / 6 |
| W04 | Native layout, rule tracing, input and sound | 3 | 0 | 9 / 9 |
| W05 | Conditional grammar and second capture | 2 | 0 | 5 / 5 |
| W06 | Undo, invalid imports and held keys | 2 | 3 | 4 / 4 |
| W07 | Editor, clipboard and round-trip playtest | 1 | 0 | 4 / 4 |
| W08 | Three Season revisions and protected behavior | 6 | 2 | 15 / 15 |
| W09 | Classic saves, recorded play and mode selection | 3 | 0 | 7 / 7 |
| W10 | Stress, playable rooms, composition matrix, challenges | 4 | 7 | 34 / 34 |
| **Total** | **L1 13, L2 64, L3 23** | **29** | **12** | **100 / 100** |

All 24 composition cases passed for 20 points. The two original challenges earned 10 points. Their [independent routes](examples/routes.json) include search results, essential mechanics and final hashes. Engine code has no solution table. The game directory contains room definitions and the player alone.

| Room | Optimal inputs | Verified branch edges | Removing any one of these made the search exhaust |
| --- | ---: | ---: | --- |
| Ember Foundry | 22 | 432 | HOT, MELT, OPEN, SHUT, HAS, ON |
| The Sky Ferry | 22 | 252 | FLOAT, TELE, ON, NOT |

Both rooms require all three mechanic groups. Removing DEFEAT in The Sky Ferry still allows a solution, so that word is excluded from the necessity claim. All seven shortest routes together span 86 inputs. The native hashes agree with the independent oracle at every step. Both challenge solutions also won with physical keys.

For a separate compatibility test, [crossplay.py](crossplay.py) imported two real version 1 saves from the repository's older reference control. Neither had a journal. The new game restored, undid and continued both positions, including import through the on-screen field. The API and keyboard reproduced 13 frames across three W03 rooms and 10 frames across two W05 rooms, with no mismatches.

## Native display and endurance

The [gallery](README.md#explore-the-rooms) contains nine original images from the X11 framebuffer. Each image was reviewed for clipping and overlap. Each size passed the ordered 99-cell grid and disjoint board, control and rules regions. In both runs the word-fit diagnostic measured all 17 opportunities at 1280×800 and all 17 at 820×640, with zero reported overflows. This diagnostic carries no score. [Image checksums](proof/gallery.sha256)

| Official stress sequence | Host grader | Single container |
| --- | ---: | ---: |
| Physical inputs and control operations | 200 + 50 | 200 + 50 |
| State mismatches | 0 | 0 |
| Five groups of 40 keys, ms | 1326, 1262, 1508, 1312, 1507 | 1754, 1382, 1280, 1270, 1361 |
| Resident bytes before | 214,593,536 | 216,244,224 |
| Resident bytes after | 236,142,592 | 247,300,096 |

The official host measurement sums player-container process RSS. The second measures the child that execs the game. These figures describe different runs under shared CPU load.

Two independent offline Release builds produced the same [12 files](proof/release.sha256) byte for byte. [smoke.py](smoke.py) ran the published executable with a dummy video driver. It checked all seven wins in timed playback and resumed an actual sixth-turn save. A further 120 batches replayed 840 rooms and 10,320 actions in 5.373 seconds with no final-hash mismatches. The last four RSS samples were all 130,535,424 bytes. The memory observation covers this run only. Longer sessions may behave differently. The batch time excludes physical input delays. [Release measurements](proof/release.json)

## Supporting tests

All 40 tests passed. The repository creation tests, G2 unit tests and additional [gold regressions](tests/test_game.py) cover input, historical compatibility, rollback, valid and invalid levels, generation limits, stacked word alternatives, viewer takeover, editing and persistent saves. The differential test exercises 24 generated boards in both editions, 24 commands per board and edition.

The same finished application also scored 100 on each of [six additional product checks](proof/cases.csv). These used core, both syntax-pack modes, editor-bench, fix-explicit and fix-discovery. For the repair cases the runner replaced the generated starter with the complete game. Passing these tests establishes endpoint behavior. It says nothing about a participant’s ability to diagnose a seeded fault.

## Calibration and timing

[All four sets of control scores](proof/controls.csv) are retained. The first three attempts ran the unmodified acceptance command at its default input cadence with 3, 2 and 2 concurrent workers. All three stopped on aggregate assertions. Some of the older builds returned a playing state when their editor or authored-room check expected a win. The affected controls differed across attempts. The three full-score gold evaluations used standard input timing and did not show those failures.

[calibrate.py](calibrate.py) runs the same acceptance suite with at least 60 ms after each physical key or pointer event. This follow-up concerns the control programs only. It changes no game code, expected state, pass condition, timeout, weight or score calculation. A paced result does not establish that the original acceptance command is stable under concurrent load.

A separate diagnostic on the Classic-only build performed 32 four-key sequences at the original 18 ms and 32 at 60 ms, then repeated the editor check across nine cold launches. All 73 sequences showed a win at the first read and again after a delay. This did not isolate the cause of the intermittent failures.

The paced control suite completed with all 14 control expectations and 16 single-defect probes satisfied. The isolated W08 run earned all 15 available points. The short screen earned 100. The sandbox, malformed input, inactive history controls, word-overflow comparison and reference replay checks passed. [Calibration record](proof/calibration.json)

To check the third attempt, we independently regraded the original seals with the default operator and original evaluator. Only the editor result changed among the weighted checks in two controls. No gold points depend on the diagnostic timing.

| Original sealed control | First score on attempt three | Regrade at default timing | Change |
| --- | ---: | ---: | --- |
| Classic only | 67.186508 | 71.186508 | Editor returned a win |
| UI fault | 83.365079 | 87.365079 | Editor returned a win |
| Reference | 95.365079 | 95.365079 | None |

For future evaluator maintenance, the editor and authored-room checks could use the bounded state rereads already used for other keyboard checks before deciding the outcome. A retry should read the state without resending a key. This release leaves the benchmark evaluator and reference controls unchanged.

## Archive inventory

The [machine-readable inventory](proof/archives.json) records the sizes and SHA-256 values read back from the CPU-DEV OSS mount. These paths require local access. The public checkout includes source, nine captures, examples and reduced receipts. Image layers, compiled output and detailed evaluator runs are stored separately.

| Archive on CPU-DEV | Bytes | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/results/g2-gold-faf4836f/g2-night-garden-linux-x64.tar.zst` | 889,783 | `fb2e44b49a58e74e22d7dee2864f4fbebfe4945b98f9bd4aacb856f2c18b68a7` |
| `/mnt/oss/CPU-DEV/work/g2-ruleshift-gold/g2-gold-faf4836f/g2-source.tar.zst` | 824,499 | `adc02508dfbc3d7300a9fb55274866956e2e2c3a5e6c5ed0ca8f55be00e061c5` |
| `/mnt/oss/CPU-DEV/work/g2-ruleshift-gold/g2-gold-faf4836f/g2-native-docker.tar.zst` | 374,018,616 | `911ab290fdf28331f9bc6ab886eb97987800bfeb22b5912f89d2d10298132775` |
| `/mnt/oss/CPU-DEV/results/g2-gold-faf4836f/g2-runs.tar.zst` | 1,562,880 | `91816818ef188c0a2d9644f2e716d537e45e25577a6c34f433d30217052862c6` |
| `/mnt/oss/CPU-DEV/results/g2-gold-faf4836f/g2-controls.tar.zst` | 4,798,608 | `dd3a7e7c074a44be1d9da38a5d60b831eb74cfb7e814107de0075009669eae2c` |
