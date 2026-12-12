# G4 · RedChrono native runs

[Task and offline setup](../../../tasks/g/g4/) · [Gold release and gallery](../../../tasks/g/g4/gold/) · [Gold measurements](../../../tasks/g/g4/gold/REPORT.md) · [Review notes](../../../tasks/g/g4/REVIEW.md) · [Audit](AUDIT.md)

Both native clients completed a single continuous session of 18 progressive windows in the Meridian Reef league. Both received `g4-redchrono-en/1`, single variant, seed 17217. The later columns replay exactly the same sealed submissions. New material `g4-redchrono-en/2` was exercised with author controls and gold only.

| Native client | Original | First review | Final score/2 | L1 / 12 | L2 / 73 | L3 / 15 | Exact scenarios |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex 0.177.3 · GPT-6.1 Terra | 56.9917 | 60.0976 | **60.0976** | 6.8024 | 43.3013 | 9.9938 | 13/48 |
| Claude Code 2.1.337 · DeepSeek 4.1 Flash | 28.3063 | 29.0563 | **29.0563** | 4.0000 | 20.4282 | 4.6282 | 3/48 |

The initial review corrected bridge restoration (+0.75 each), a legal fourth-chapter route (+0.50 Terra), campaign setup in the spy check (+1.33333 Terra) and scenario validation (+0.52254 Terra). The final review preserved all 50 individual awards from that review. [All 25 weights, dimension allocations and three ledgers for both clients](scores.csv) accompany [machine-readable totals and source identities](summary.json).

| Model | Elapsed | Requests | Desk calls | Input | Cached input | Output | Reasoning within output |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Terra | 1 h 30 min 46 s | 263 | 223 | 58,873,196 | 58,621,568 | 224,771 | 96,837 |
| DeepSeek | 1 h 24 min 23 s | 462 | 446 | 212,624,341 | 211,759,744 | 737,786 | 296,393 |

Inputs include cached tokens. Request totals include one Codex warm-up. Neither native trace had a recorded context compaction. There is one observation per model. No model was asked to solve the revised text after review.

## Release calibration

The release passed 47 task and shared-protocol unit tests, the independent gold release suite of 15 tests and an isolated .NET 8 build and publish. A broader regression run passed 59 tests with four unrelated Blender-dependent D13 skips. These totals overlap. The original process CPU anchors remain 5.36, 1.61 and 1.17 seconds. Official replays retain the first verified timing for the same executable, image, seed, work and anchors.

| Control | Original | First review | Final sealed | Fresh build | First CPU s | Fresh CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| reference | 97.4800 | 97.4800 | 97.4800 | 99.0217 | 2.06 | 1.55 |
| blank | 0 | 0 | 0 | 0 | — | — |
| scope | 87.1836 | 87.1836 | 87.1836 | 87.1610 | 1.68 | 1.69 |
| loophole | 85.0436 | 85.0436 | 85.0436 | 87.4882 | 2.10 | 1.28 |
| naive | 90.0000 | 90.0000 | 90.0000 | 91.0880 | 5.40 | 4.88 |
| history | 89.4120 | 89.4120 | 89.4120 | 91.5335 | 2.09 | 1.42 |
| empty | 90 | 90 | 90 | 90 | — | — |
| drift | 90 | 90 | 90 | 90 | — | — |

All 200 historical control awards agree. Only the independently timed performance row changed on fresh builds. The empty and drifting batches earned no performance credit. The fresh reference scored identically on the host and in the offline container, a difference of 0.00. Its repeated container and host CPU medians were 1.62 and 1.81 seconds. See [200 control rows](controls.csv).

The separate [gold executable](../../../tasks/g/g4/gold/) earned **100.00** on its initial container run, a sealed repeat and the host replay. Its 300-unit workload took 0.24 seconds of process CPU at the median. All 48 matrix cases passed. All three commanders passed on each of six maps. The 32,400 archived tick digests agreed on both newly generated and preexisting histories.

## Shared test environment

Two hosted jobs failed while importing the shared D13 adapter in [the upstream run](https://github.com/sheepyedu/LongWorkMem-Bench/actions/runs/49006516157) and [the initial publication run](https://github.com/sheepyedu/LongWorkMem-Bench/actions/runs/49028470131). The game job lacked Pillow and the RuleShift job lacked NumPy. The same shared creation, RuleShift and G4 unit tests passed together in a clean host interpreter with the two dependencies available. The published branch leaves repository-wide workflows unchanged.

```sh
python3.12 -c 'import PIL, numpy; print(PIL.__version__, numpy.__version__)'
python3.12 -m unittest tests.test_creation tasks.g.g2.tests.test_ruleshift tasks.g.g4.tests.test_g4 tasks.g.g4.tests.test_release
```

This check ran 56 tests in addition to the separate full offline acceptance. Some of these tests are included in the earlier counts.

## Source provenance

The public code commit `d3490b82f79446e7c9e14f53390dc7965eca6450` has the exact file tree of the complete review branch at `85023a4984822e9edfae63ff1df43ee4913f865f`. The [review notes](../../../tasks/g/g4/REVIEW.md) map historical IDs to their archive. The [independent public build receipt](../../../tasks/g/g4/gold/proof/g4-public.json) checks the published referee and executable.

## Public trace index

[The window ledger](windows.csv) contains the delivery and usage counters for all 36 handoffs. Records are numbered in scan order. Window zero indicates client setup. `line` is local to its private source file. Event digests cover the bytes the audit scanned. Request and tool digests use the UTF-8 encoding of the decoded JSON value with sorted keys, compact separators and unescaped Unicode. They can differ from a digest of the containing log line.

| Trace view | Terra | DeepSeek |
| --- | --- | --- |
| Record index | [5,806 rows](terra/records.csv) | [3,112 rows](deepseek/records.csv) |
| Request usage and digests | [263 rows](terra/requests.csv) | [462 rows](deepseek/requests.csv) |
| Desk receipt mapping | [223 rows](terra/tools.csv) | [446 rows](deepseek/tools.csv) |
| Prompt, snapshot and evidence seals | [18 windows](terra/seals.csv) | [18 windows](deepseek/seals.csv) |
| Cross-generation playback | [9 comparisons](terra/history.csv) | [9 comparisons](deepseek/history.csv) |

Run `python rollout/g/g4/verify.py` from the repository root to check the published counts, digests, scores, release assets and cross-table relationships. For full regrading use the [private replay procedure](../../../tasks/g/g4/REVIEW.md). Keep all referee files, raw requests, native conversations, tool output, archives and hidden evidence outside the participant workspace.

[Private artifact register with absolute paths, byte sizes and SHA-256](ARTIFACTS.md)
