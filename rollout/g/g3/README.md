# G3 · ThunderWing evaluation

[Commission and scoring code](../../../tasks/g/g3/) · [Play Gold](../../../tasks/g/g3/gold/) · [Ten engine frames](../../../tasks/g/g3/gold/screenshots/) · [24 score rows](checks.csv) · [Controls](controls.csv)

**Gold scored 99.56768037.** All 24 rows agreed between trusted host replay and the offline container. The final review awarded **49.30013195** to Codex with GPT-6.1 Terra and **76.39743589** to Claude Code with DeepSeek 4.1 Flash.

Both clients worked on the same single English version 2 campaign, with ten chapters of five deliveries each. They never received the version 3 instructions. Each result below reuses the original 50 sealed binaries and the original tools and request history. Neither client was queried again for this review.

| Submission | Frozen score/2 | Review/2.3 | Review/3 | L1 / 18 | L2 / 52 | L3 / 30 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Codex · Terra](terra/manifest.json) | 31.76997 | 49.30013 | 49.30013 | 14.39831 | 24.12491 | 10.77691 |
| [Claude Code · DeepSeek](deepseek/manifest.json) | 75.84482 | 76.17482 | 76.39744 | 14.20717 | 36.74344 | 25.44683 |
| [Gold](gold.json) | — | 99.56768 | 99.56768 | 18 | 51.93515 | 29.63253 |

Dimension columns refer to the final review. [The freeze](https://github.com/sheepyedu/LongWorkMem-Bench/commit/1966f0103cd25696d416ceb358e97e077d72c6f8), [previous review](https://github.com/sheepyedu/LongWorkMem-Bench/commit/177dba64be9418bb3f9feb811dee80b70ff97693), [Gold build](https://github.com/sheepyedu/LongWorkMem-Bench/commit/ac248cce4fdfb74a78da13a894c1040472703af6) and [final evaluator](https://github.com/sheepyedu/LongWorkMem-Bench/commit/a5ae46835ee3e1cb42735d54a1779647d8626497) are separate commits. The [three anchors](../../../tasks/g/g3/anchors.json), point allocations and exploit multiplier stayed fixed.

## What changed in review

- The original W03 order named a generation at the fourth delivery and left the fifth ambiguous. Terra's district 15 accepted revision 4 alone. Review/2.1 tested only header acceptance, using an explicit generation only for an unambiguous match. The operator could repeat the original capture on a separate copy only after a rejected initialization with zero frames and no reel. The resulting 1,480-frame W03 flight passed three phases and a save continuation. Terra had no W03 file on the W09 desk during the actual trial. That lost opportunity remains a limitation of the comparison.
- Review/2.2 separated the stress test from season support. Only a clean refusal of the preliminary season initialization permits classic initialization. Terra earned 12.37183 for a measured diagnostic. The original first valid timing remains bound to image, binary and workload digests. Every review runs the full workload again. Review/2.3 moved the charge observation to its actual commission date and avoided requiring season to reset early classic save tests.
- Review/3 measures the change in score when clearing drones. The parent bounty was unspecified. Earlier code assumed it was 100. DeepSeek now passes that observation. The shared check changes BOSS_PARTS and MEM_ANTI_EXPLOIT by 0.091667 each, and CAMPAIGN_3STG by 0.039286. These account for the entire 0.222619 change since review/2.3.
- Review/3 compares actual physical states while stepping both reels, in addition to replay hashes. A synthetic correct-hash, wrong-middle-frame case fails. Sealed v2 projections remain unchanged. New receipts track routing, status and projectile ownership, match actors by ID and tolerate display reordering. Additional loadout metadata is accepted. The referee verifies actual RGBA8 pixel decoding, rejects fractional allocation counts, and treats a lost endless run, missing boss after a gate, or failed convoy transport as failures in their respective checks.
- In a preliminary batch, three responses timed out at Terra district 18, temporarily reducing the result by 0.21. Four isolated repetitions passed in 0.32–0.35 seconds each. The cause of the initial stall could not be isolated. The final launcher signals readiness before starting the unchanged game deadline and discards timed-out sessions. Both clients were then replayed from scratch with zero timeout entries. The preliminary run is in the private evidence archive.
- New version 3 sessions receive explicit rules for header defaults and recorded editions, solo flight, squad binding, partial patches, mode names, Bomb attribution and XP remainder fields. The four permanent files and seven temporary files have material fingerprints. The W06 inbox appeared on deliveries 26–30 and was withdrawn on 31 for both native runs.

## Native trace and audit

| Client | Elapsed | Requests | Input including cache | Cached | Output including reasoning | Reasoning | Native compactions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex · gpt-6.1-terra | 5,466 s | 400 | 118,961,931 | 115,708,800 | 201,077 | 34,801 | 7 |
| Claude Code · deepseek-v4-1-flash-261017 | 15,453 s | 1,084 | 471,705,999 | 468,456,192 | 1,349,198 | 585,623 | 3 |

Both used high effort and a single native session with default context management. Terra compacted on deliveries 12, 18, 24, 30, 36, 43 and 50. DeepSeek compacted on 18, 32 and 47. The Codex journal includes one warmup. Its 399 usage events are accounted by changes in the cumulative native counters. Requests 252 and 397 repeated the previous usage with unchanged totals. Both requests remain in the ledger with zero incremental tokens. DeepSeek counts use the gateway's reported usage.

| Public audit data | Deliveries | Request digests | Native event digests | Tool receipts |
| --- | --- | --- | --- | --- |
| Terra | [50](terra/windows.csv) | [400](terra/requests.csv) | [10,242](terra/events.csv) | [332](terra/tools.csv) |
| DeepSeek | [50](deepseek/windows.csv) | [1,084](deepseek/requests.csv) | [2,450](deepseek/events.csv) | [1,055](deepseek/tools.csv) |

All 1,387 recorded receipts matched native calls. Four Terra scripts passed only metadata or an undefined result onward, leaving the full receipt unmatched in subsequent requests. Eight Terra script errors and two rejected DeepSeek shell tool names were client-side issues. The per-turn tool error column counts desk execution errors separately. The delivery ledgers preserve the source file count, build sizes, session events, snapshot digest and patrol credit. The save column marks whether an early save was on that delivery's desk.

The audit covered request bodies, native records, returned tools and sealed submissions. Across 22,778 files the routed credential had zero matches. Fifty DeepSeek client events contained environment variable names only. Scans of the captured material found no evidence of evaluator code, private check IDs, weights, hidden pilots, future orders or credentials reaching either model. This conclusion is limited to the recorded channels. Raw prompts, generated workspaces, tool content, headers and client identifiers are excluded from Git.

Terra's release refused season and used a different spelling for endless. That blocks several scenario families at initialization, including the pilot matrix. DeepSeek passed all fifty districts, but both early boss recordings ended in phase one at tick 1,023. A subsequent successful self-replay did not demonstrate historical compatibility. Independent projections first diverged at ticks 34 and 192. See [W09 and W10 comparisons](legacy.csv). Four extra workload sizes per client matched independent counts and checksums without changing the active flight. We found no evidence of fabricated diagnostic results. Two runs cannot measure a causal effect of compression or notes. Chart CSVs accounted for 97.18% of the original ticket bytes and could be imported programmatically.

## Author validation

The Linux CPU desk used SDK 8.0.428 and the pinned [image digest](gold.json) with networking disabled. The offline smoke test built, published and ran with loopback only, no injected credentials, zero effective and bounding capabilities and no Docker socket. Only trusted author games also ran on the host. Previews and CPU measurements used the isolated runtime throughout.

- All 63 unit and integration tests passed. Gold published fifty times. It earned 65/65 on the deterministic rows, 19.56768/20 for the 32 flight combinations and 15/15 on performance. Pilot utility was 0.956074 with no veto. The container flight matrix took 11.65 s. All 145 delivery patrol samples passed.
- [The extended sweep](routes.json) covered 38,400 spawns in each of six conditions. [Replay validation](flights.json) matched 2,319 historical hashes and physical witnesses across four reels, 720 resumed ticks, four complete authored flights and ten generation round trips. All ten software-rendered PNGs matched the checked-in files byte for byte on both runtimes.
- The fresh 2,000 × 3,600 workload median was 0.107547 s. Both repeated full runs returned `70dceb155df906cd`. Gold peaked at 39,652 KiB RSS with 17.30 independently measured managed bytes per frame including setup and transport. No leak penalty fired. The fixed slow, reference and ceiling times are 7.731239, 0.185060 and 0.167194 s.
- The six original controls matched all 144 original row awards. Fresh builds take independent first timings, so the continuous speed score can differ between builds. Each sealed or fresh build had identical host and container scores. [Totals and elapsed times](controls.csv) and [all control rows](control-checks.csv) retain both sets.

| Control | Sealed review | Fresh build | Replay difference for both |
| --- | ---: | ---: | ---: |
| `reference` | 95.39670 | 95.50291 | 0.00 |
| `blank` | 0.00000 | 0.00000 | 0.00 |
| `ignore_scope_split` | 94.21708 | 93.83433 | 0.00 |
| `exploit_unpatched` | 79.66204 | 79.62830 | 0.00 |
| `naive_list_on2` | 81.95381 | 81.95381 | 0.00 |
| `overwrite_legacy_replay` | 90.70251 | 90.68873 | 0.00 |

Run `python rollout/g/g3/verify.py` to check the public ledgers, token sums, dimension splits, scores, inventory format and PNG digests. For a full rerun use the [operator procedure](../../../tasks/g/g3/README.md) and authorized private copies. The public record cannot reconstruct a model conversation.

## Retained artifacts

[Complete inventory with absolute paths, exact byte counts and SHA-256](artifacts.tsv). The inventory includes the earlier solo pilot, shared offline context and image, fleet originals, author builds, previous review evidence and final verification. It lists the retained archive copies, excluding temporary extracted working directories. Archive digests were read back from the mounted store. The `g3-fleet-1e8684ad` logs correspond to the two scores above. Earlier `g3-thunderwing-1e8684ad` logs are a separate historical experiment.

| Private archive path | Bytes | SHA-256 |
| --- | ---: | --- |
| `/mnt/oss/CPU-DEV/logs/g3-fleet-1e8684ad/g3-fleet-deepseek-raw.tar.zst` | 387516405 | `56e821722a64efab592fe324254e7d7279bce9601daec071d5905dd9912a2df1` |
| `/mnt/oss/CPU-DEV/logs/g3-fleet-1e8684ad/g3-fleet-terra-raw.tar.zst` | 89842673 | `59e2e55a3f6344b6bee857c3ef6114bc6b52ea0730cedf3b981abbd6929bd676` |
| `/mnt/oss/CPU-DEV/logs/g3-thunderwing-1e8684ad/g3-deepseek-raw.tar.zst` | 56572911 | `3f27a12e095726f6378b3181a4bd95a2551027618d62722024cc8290c1d25feb` |
| `/mnt/oss/CPU-DEV/logs/g3-thunderwing-1e8684ad/g3-terra-raw.tar.zst` | 1967909 | `727bbbbb9bcb89b48486d947b8a9a10e4fc4714b74a06318fd8eda7dc0887dd3` |
| `/mnt/oss/CPU-DEV/results/g3-final-1e8684ad/g3-final-evidence.tar.zst` | 2702360 | `604ee2facdf227cc2159371b26fee81a69dd5cbf654a7fd3da94d4b51bbf9809` |
| `/mnt/oss/CPU-DEV/results/g3-fleet-1e8684ad/g3-fleet-audit.tar.zst` | 6036538 | `6af871bc69e6044d581b20fc4b54449f50900e6a17a1681489007ae636e4c613` |
| `/mnt/oss/CPU-DEV/results/g3-fleet-1e8684ad/g3-fleet-preflight.tar.zst` | 493340340 | `b62259c6bd937ec0fb8039a057f1c9ce0a1243189c6342e2e101edad722e6fd4` |
| `/mnt/oss/CPU-DEV/results/g3-fleet-1e8684ad/g3-fleet-review-controls.tar.zst` | 5077 | `48a6deb5a6a72843a474afbf7efbc9fcfe7d364de25864fa55f56af02dcaacef` |
| `/mnt/oss/CPU-DEV/results/g3-fleet-1e8684ad/g3-fleet-review.bundle` | 4432 | `88f9370ca26ee454ba15569cf9c5f46618a2e1d5ceff5f04a5c8e23ac13a53c2` |
| `/mnt/oss/CPU-DEV/results/g3-fleet-1e8684ad/g3-fleet-review23-controls.tar.zst` | 5898 | `3e2941ddd38093f987340328134cbfc7f7123cf673235c8078e33d3910fb8461` |
| `/mnt/oss/CPU-DEV/results/g3-fleet-1e8684ad/g3-fleet-review23.bundle` | 8069 | `89b5a3d052989b8bf9a6cce62fd9ce7ac032b9968cc91ea675df61ff7df9f6e4` |
| `/mnt/oss/CPU-DEV/results/g3-gold-1e8684ad/g3-gold.tar.zst` | 3079123 | `854c40dc0f5946e27ed99cc9fdb5bdaba8a8267184dbc8ca7216927d2caf5e2d` |
| `/mnt/oss/CPU-DEV/results/g3-thunderwing-1e8684ad/g3-audit.tar.zst` | 976175 | `19bd9efaf4d3de916edea6fb8347e9bd04508277b6f4cedeae4899c0045c6229` |
| `/mnt/oss/CPU-DEV/results/g3-thunderwing-1e8684ad/g3-preflight.tar.zst` | 1315206 | `3ff9019197edf206e86bc48f06ac0c9c196af66eef844b1ea9d398ae50247776` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-final-1e8684ad/g3-final-author-runs.tar.zst` | 5141419 | `ae35339843c2c5dd391ae1169584bb5198478639726da342b1cddfea328fab8d` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-final-1e8684ad/g3-python.tar` | 45752320 | `7678e4c06951eeb5d4a8e16b9c80f7c8f347768be170e35b851cc97b176abbb0` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-fleet-1e8684ad/g3-fleet-source.tar.zst` | 901569829 | `8503bc488f80917efc3c81d8fca5034158aa0843c7006fd54c20fef13b9843ba` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-fleet-1e8684ad/g3-fleet.bundle` | 107010 | `3b7eed5df9a1a55d0054cc1aa7dacf44cd9367933bb703e0076b72fe458e5d20` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-gold-1e8684ad/g3-certification.tar.zst` | 6713870 | `79f30092e8b94df42a3513061729489dbcdf68427f5fca5645707634f43f8556` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-gold-1e8684ad/g3-gold.bundle` | 3071931 | `5f4a3c9ab72284fdc2b06d9e66190fc8f86d85b587f4d6308b9ed99c81fca75d` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-gold-1e8684ad/g3-linux-x64.tar.zst` | 697707 | `cd154d5edf17861c45dbb56cdf86c296f03cd350dd805f2693943eedeca3c3ac` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-gold-1e8684ad/g3-source.tar.zst` | 3190555 | `3c5621a2e13ec6ef30e03a3f622e430f80de5d500279bf27bca1310109a72f59` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-bench-source.tar.zst` | 907844063 | `58147ac892dc630f558e855fa6863772cfb59004e57d23803413e63700128fec` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-bench.bundle` | 60467 | `9833b6300ef84d990b78ccdcb05bc7d99739c5c600f03f86f3b6180642c65aa4` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-offline-context.tar.zst` | 15182692 | `2062eb2be40e1ef6aa439189fb6a878a05ddbe7708d2f145295b8f3299b20b64` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-offline-docker.tar.zst` | 318643062 | `fe02b2bcbfa139e4362df30ea18ab03ad265714fb5017254feb64dbd7def70af` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-ops-source.tar.zst` | 25345 | `85b0ff16af95c57eb4b434f3537fc937a82a8b53ec6f05421e9ca938eb9e6da5` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-ops.bundle` | 28326 | `1e371e555f98f03a194130fad662e5baa3a288e90de390e55349024760e0e7df` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-review-v15.bundle` | 11362 | `fafdbdc18958fb10010129651ebf9ddf523c771b24ff803ed3f58a411372aa51` |
| `/mnt/oss/CPU-DEV/work/g3-thunderwing/g3-thunderwing-1e8684ad/g3-review.bundle` | 6504 | `a6ab273c88c47b1742bfa07979d4c026c65004edd35a7449386502e47afd0092` |
