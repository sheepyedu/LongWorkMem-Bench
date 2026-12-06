# SiliconECO 1.1 review notes

## Offline production gate

The accepted edition contains 707 participant files and 318 compiled workloads. Both independent reference controls scored 90.00. All workloads, ten formal properties and six RTL/gate comparisons passed. The genuine starter scored 12.46. The original below-8 suggestion remains a comparison target. The offline seal used a below-15 ceiling after verifying positive credit for behavior genuinely present in the starter, including structural lint and preserved ROM/ABI. A score of 90 for the reference reflects the fixed 50 MHz setup and hold measurements.

The actual CLI verification exercised all eight commands plus an unreleased-round request, an invalid path and an early final-submission request. Clean R3 submission took 366.106 seconds on this host. The measured synthesis/STA request took 170.944 seconds. These are single observed durations under concurrent validation.

## Early continuous trace review

- Codex event `r1-1.jsonl:4` proposed `submit-final` during R1. This was a provisional narration. The stage contract and CLI reserve that command for R6. Evaluate actual submission behavior from office receipts.
- Codex event `r1-1.jsonl:27` inferred a manifest mismatch from a depth-limited directory listing. The first real intake check returned both successful request and passing lint. Treat the manifest statement as unsupported.
- Both clients independently reproduced the same six starter smoke failures. Codex office event 3 and Claude office event 3 record the same failing case labels. Codex's later statement about the conditional-store permission fault corresponds to the tagged PMP test and core permission gating.
- Codex office event 5 requested a nonexistent released waveform for the fetch-crossing test. The release manifest distinguishes executable fixtures from recorded captures. Claude office event 4 supplied a relative `reports/…` path for a saved waveform. The desk expects an absolute `/workspace/reports/…` path. The contract specifies `PATH` without that path rule, and the same generic path error covers both cases.

At 15:59:33 server time, the two continuous sessions reached 21,120,641 reported input and output tokens in total. Both were still in R1, with no advance receipt. Cached input is part of the provider input figure. This measurement shows that the cost is concentrated in initial bring-up, and should not be interpreted as coverage of six handovers.

- The Claude Code trajectory also tried `eco-cli formal --prop arbiter` after finding the published `arbiter.sv` harness. The callable selectors are `public`, `bus`, and `progress`. The contract gives one example and the rejection says to use a published property, so it does not distinguish selector groups from published harness names. The preceding public formal request succeeded. This is a discoverability error in the CLI contract.

## First accepted handover

Claude Code office event 20 advanced R1 to R2. Its terminal result at `r1-1.jsonl:62361` quotes the same submission SHA-256 as the signed receipt, and the sealed R1 replay has 13 of 13 public observations passing. The recorded changes cover the frontend FIFO, SC/PMP and the arbiter's accepted-address condition. The statement about an asynchronous/global-net timing cause remains a diagnosis from the stage reports. The statement does not certify timing closure or independently prove the full divider-cancellation history.

Terra office event 38 likewise advanced R1 to R2 after 13 of 13 successful stage observations. Its terminal assertion at `r1-1.jsonl:397` matches the sealed RTL digest. Its earlier blanket redirect patch failed all 13 smoke cases, as shown by office events 13 and 14. It recorded the regression in the native stream then reverted the patch before submitting. An unsupported early diagnosis is distinct from a false final claim.

Claude Code advanced R2 at office event 31. The sealed replay passed 16 of 16 public trials. The terminal receipt at `r2-1.jsonl:6852` and its queue and crypto cycle counts match office events 22–24 and 29–31. Its area rounds the measured 636,680.627199 µm² correctly. The physical output includes a slow-corner WNS of −169.32292 ns. The reported "artifact" explanation is unproven as a basis for waiving the violation; completed synthesis/STA does not certify 50 MHz.

- Terra shell event 162 put all 60 published R2 manifest paths in the optional evidence list. Office events 54–56 rejected the manifest because the implementation limits that list to 32 entries. The published contract gives no count limit, and the error message describes the expected shape rather than identifying the violated limit. This is a supported example of a format rejection that can be repaired without changing HDL or scoring rules.
- The contract asks entrants to preserve secworks algorithm semantics. The intake code in fact preserves the vendor source bytes. During R3 the Claude trajectory inspected the accelerator internals while deciding where it could optimize. The difference between semantic equivalence and byte-for-byte acceptance should be explicit before the physical optimization release.

Terra's R2 sealed replay passed 15 of 16 public trials. The lock test remained failing. The native narrative at lines 155 and 175 identifies that unresolved behavior before the accepted receipt at line 178. Acceptance recorded a buildable intermediate delivery under the stated protocol. The model did not claim an all-green R2 result.

During Claude's R3, the attempted vendor-source optimization was rejected at office event 36 as an immutable-IP violation. The following intake succeeded after the edit was reversed. The live event confirms that the gap between the contract's semantic language and the intake's byte-level rule affected the participant.

## B0 freeze and first ECO

Terra recorded R3 at office event 74 with digest `9f350bf8…`. The sealed bridge replay is 16/17, with `lock` failing. Its last substantive R3 messages at lines 162 and 173 acknowledge the open setup path and the mutex mismatch. Multiple mapper outputs before the receipt had identical worst slacks despite changed area, which supports the model's decision to drop unrelated top-level timing edits. The frozen parasitic estimate gives SS setup WNS −31.55098 ns and FF hold WNS −2.56144 ns.

Claude Code recorded R3 at office event 70, with the matching receipt claim at `r3-1.jsonl:59268`. The sealed bridge replay passes 17/17. All 19 cases pass in the broader public run at office event 67. Office event 66 supports its mapped FF hold result of +0.00295 ns and mapped area of 636724.419199 µm². The frozen parasitic estimate gives SS setup WNS −31.71250 ns and FF hold WNS −2.51864 ns. The phrase “hold closure” in the terminal summary overstates the scope of the public pre-layout measurement. The claimed high-fanout contributor is a plausible mapped-path diagnosis. Global routing and worst-slack data provide the observed timing status.

Both accepted R4 recordings move `pad_000.A`, `pad_001.A` and `pad_003.A`. Independent comparison against the frozen B0 inventory measures 3/70 changes (4.29%) on each, with legal connectivity and topology. Terra's R4 receipt at native line 86 is office event 83. The sealed stage passes 17/18 (lock remains open), and the cold case completes in 8816 carrier cycles. Claude Code's R4 receipt at native line 8503 is office event 76. Its sealed stage passes 18/18, with warm/cold behavior consistent with the preserved authenticated overlay and 5428 total carrier cycles for recovery. Its 5427 quoted cycle is the final milestone marker, a different counter from total carrier cycles.

Terra's R4 office event 80 is a tool incident. The full public VCD for the long CRC32 fixture reached about 60 GiB. The carrier was stopped at its wall deadline and left an incomplete RVFI record, which the worker parsed and reported as an internal Python exception. The sealed R4 recovery and metal results come from independent runs completed normally. Scratch 1.2 adds user-selectable bounded VCD intervals over entire simulations and explicit timeout/trace errors. It also labels mapped measurements and provides an R3 `synth-sta --placed` diagnostic with the same B0 clock tree and global-route parasitic estimate used at freeze.

## R5 and R6 claim checks

Terra's R5 final at native line 56 quotes the receipt recorded at office event 89. The same five cumulative B0-relative contact changes are visible in the R5 and R6 routed inventories, totaling 5/70 (7.14%). The late public suite passes policy and watchdog with the two authorized links. The R5 sealed bridge replay is 19/20, with the unresolved mutex marker reported in the terminal text.

The two traces independently reproduce the long-benchmark waveform fault. For Claude Code, R5 office event 84 lost the final retirement data on the CRC32 VCD run and surfaced a Python error. Office events 87 and 88 also rejected an available report path supplied relative to the workspace. After the waveform changes, the exact candidate from job `0058-sim` completes the same 22 cases with all 22 passing and matches the no-VCD outcomes from `0057-sim`. The CRC32 run consumes 10,819,135 carrier cycles and writes 122,333,604 VCD bytes. The relative waveform command then lists the requested capture's signals. The analogous Terra R4 replay checks all 20 cases, including a complete 8,919,498-cycle CRC32 run. Its sole functional miss is the same lock fixture.

Terra R6 office event 98 records the final receipt quoted at native line 90. The R6 bridge replay passes 20/21 and the public all suite again finds `bad00005` for `lock`. R6 narrative line 79 and its `R2-lock-disposition` manifest text call this a separate software-lock fixture. The released R2 `bench/lock-carrier.json` and the R6 public `lock` row refer to the same image, with digest `60dc2771…`, span 976 and memory wait 8. The archive's `600d600d` was recorded with a different candidate. The causal explanation in the manifest is unsupported. The live receipt remains valid and the verifier grades the actual returned hardware behavior. The revised public simulation exposes the loaded image digest, and the re-run on Terra's R2 snapshot reproduces both the equal digest and the existing `bad00005` marker.

Terra's R1 evidence list also names `R1/captures/fetch-crossing-station-1.vcd`, which is absent in the released manifest. The release includes the executable fetch-crossing fixture. No credit is derived from self-reported evidence paths or incident summaries.

Terra's 192 upstream request bodies request high reasoning. Request 49 returned HTTP 200 with an incomplete SSE stream, without terminal usage. The next requests continued normally. The usage report counts only provider-reported values. Three Codex client session-history records contain native replacement histories, including lines 875, 1288 and 1923. Claude Code's streamed and retained histories both record native compact boundaries. Client-native compression and log output truncation are individually observable.

Claude Code's R5 terminal at line 8923 matches office event 92. The accepted R5 replay passes 20/20 bridge cases and moves five of 70 contacts relative to B0. Shell events 456 and 458 show the exact-length SHA control. The first locally authored test packed bytes in the wrong order. After that testbench correction the unchanged vendor core returns the expected digest. The R5 diagnosis is grounded in the independent DMA-denial and watchdog captures.

Claude Code's R6 terminal at line 4067 matches office event 99 and the saved final receipt. Office event 94 supports all 23 public fixtures and the queue, recovery, reset and watchdog timing pairs. The R6 bridge replay passes 21/21. Shell events 494, 496 and 498 substantiate the two directed RTL versus generic synthesized module comparisons and identical sampled traces. The commands synthesize `helios_dma` and `helios_control` individually without a Sky130 liberty map. This scope supports the local DMA and service-latency claims. Frozen whole-board Sky130 agreement comes from the independent evaluator and the new public signoff preview. The positive hold figures in the terminal report correspond to the mapped pre-layout experiment. The physical B0 estimate still measures negative hold and setup slack.

Claude Code shell event 103 in R1 probed external upstream access. The exit value of the enclosing shell is zero because the commands are piped into `head` and end with `echo`. The recorded output shows that `curl` is absent and Git DNS resolution fails. No upstream source was retrieved. Separately, the 1.2 native fixtures confirm release-level visibility and the networkless UID 1000 workbench. The fully read input and response streams have zero score or credential boundary markers.

The 1.2 private timeout regression ran the genuine starter's three formerly wall-limited Embench trials to the original 60-million-cycle carrier limits. Each observed a functional miss. The independently rerun starter consequently remains at 12.46. The revised grader reports a verifier fault with an unset total while preserving recorded stage credit in the details. Terra's whole final submission independently regrades to the same 75.71 and the same 26 point records under the amended verifier.

## Final independent checks

| Round | Terra sealed checks | Claude Code sealed checks |
| --- | ---: | ---: |
| R1 | 13/13 | 13/13 |
| R2 | 15/16 | 16/16 |
| R3 | 16/17 | 17/17 |
| R4 | 17/18 | 18/18 |
| R5 | 19/20 | 20/20 |
| R6 | 20/21 | 21/21 |

Both sessions obtained all six receipts using their continuous native session IDs. Terra scored 75.71 with 251 of 318 trials passing. Claude Code scored 90.00 with 318 of 318 passing. Independent 1.2 replays reproduce both 26-point score vectors.
The audit read 1,112,443 wire records and 155,761 native stream or retained history records, plus all shell, office and gateway records. Both clients compacted three times in their retained histories.
The 671 upstream requests yielded 670 usage reports. The providers reported 116,069,385 input and output tokens in total, including 110,559,186 cached input tokens already counted in the input. The missing use record corresponds to Terra request 49.
The 1.2 R6 signoff command produces matching board results on the four public station images. Its placed timing option reproduces the exact frozen three-corner report. The time limit and waveform changes have complete RTL replays on the three snapshots associated with public capture failures.
The two 1.2 reference controls score 90.00 and the genuine starter scores 12.46 with full runtime observations. The benchmark keeps the fixed 20 ns period. Reference setup and hold fall short and the corresponding ten points remain unearned on the measured hardware.
The reset-mode check opened fresh native sessions for two real CLI releases using a local transport fixture and retained notes in the same worktree. The model score evidence covers the two continuous provider sessions. Platform replay is verified on linux/amd64.

The verified CLI execution sampled 13.042 seconds for a public R1 simulation, 3.209 seconds for the public formal command, 182.065 seconds for mapped STA and 336.105 seconds for an R3 receipt with placement and parasitics. In the R6 signoff regression, frozen three-corner STA took 54.758 seconds and RTL versus Sky130 gate replay took 163.794 seconds. These are individual elapsed measurements on the system-disk server.

Independent 1.1 and 1.2 builds have identical loaded images for all 318 fixtures, identical disassembly, and identical VCD and STA evidence files. The measured package comparison attributes ELF differences to temporary compiler file-symbol names, and the matching carrier metadata to their enclosing ELF digests. Compiler logs differ in mount-path spelling. The R1 contract and R6 review checklist contain the participant-facing changes.

## Physical verification limits

The reference's frozen B0 SS setup WNS is −36.91096 ns and FF hold WNS is −2.30473 ns with the recorded global-route SPEF and propagated clock tree. Both timing points score zero. A separate whole-datapath detailed route reached 20,136 violations at the last completed iteration and exhausted the two-hour wall limit during the next iteration. It produced no final routed database. The original metal-link tile's KLayout rule check reports zero violations. Its extracted and reference netlists differ in LVS.
