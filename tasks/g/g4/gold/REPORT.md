# G4 · RedChrono gold verification

**100.00 / 100.00** in the offline container, **100.00** on a sealed repeat and **100.00** on the host. All 25 rows agree. Host minus container is **0.00**. L1 engineering earns 12/12, L2 rules 73/73 and L3 playability 15/15.

This is a retrospective evaluation of a single author release. It measures the finished work. It does not measure how much context a model retained while building it. The author project reuses the calibration engine's historical simulation foundation and has separate C# source for this release. The benchmark controls and referee remain at the reviewed revision.

| Reproducibility | Value |
| --- | --- |
| Engine source | `0cbcd36bd55c88835caaf0da425cffe41edb603a` |
| Reviewed referee | `bce2bc3b7eadba1af1fb38c55d6b3ff866b79511` |
| Protocol | `g4-redchrono-score/2`, single progressive league, W01–W18 |
| Target | Linux x86-64, Intel Xeon, SDK 8.0.428, one core for each timed simulation |
| Offline image | `sha256:c898521c62cfa02d24e945b3c9a241048761aab535eebdef25a777147c9fb920` |
| Published tree | `sha256:54c6ea2a73654fc648ba26514268cbf4e709af34f33d1ca2bdb7f81b117a4c9a` |

[Build and run](README.md) · [Score evidence](proof/g4-score.json) · [CSV](proof/g4-checks.csv) · [Repeated battles](proof/g4-soak.json) · [Frame hashes](proof/g4-frames.json)

The engine, eight example command streams and six PNG files are unchanged from the first release at `f42c7f13c3f63e91e968b8d6121422d4b199e321` in the archived review history. A fresh offline publish produced the same executable tree. All 25 awards also agree with the first release. The [native run report](../../../../rollout/g/g4/) evaluates the two separate historical submissions.

### Independent public release check

A second build pinned to public commit `d3490b82f79446e7c9e14f53390dc7965eca6450` produced the same five files byte for byte. The [public receipt](proof/g4-public.json) records 100.00 on both container runs and 100.00 on the host, with identical awards on every row. All three CPU medians were 0.24 s. The 48 scenarios took 0.76427 s and the three commanders across six maps took 0.91187 s in this run. The table below preserves the original review measurements.

## Measurement protocol

The build passed with zero warnings and errors under `--network=none`, using only the local SDK and an empty NuGet source list. The SDK printed a workload verification notice on startup. Restore, build, publish and preview completed. A second offline build using the base SDK alone produced the same five release files and preview bytes. The game project receives no evaluator, support mail, answers, history, score files or screenshot assets.

The verifier pinned the Docker image, sealed the same release tree in 18 snapshots, checked the W11 and W14 inbox lifetimes, captured W05/W10/W14 histories and checked the seals before scoring. The 18 windows include handoffs without standalone score rows. A fresh copy was graded again. The trusted binary then ran each test on the host. Repeat scoring follows the benchmark convention of retaining the first CPU observation. The independently observed host time also earns 10/10. The verification script checks for changes against the reviewed referee before submitting the build.

| Group | Observed result | Award |
| --- | --- | ---: |
| Deterministic checks | All 22 complete, including six chapters and the three archive routes | 60/60 |
| Tactical matrix | 48/48 traces match, gate 1.00, 0.80814 s | 18/18 |
| Commander gauntlet | All three suites earn 1.00 on each of six maps, gate 1.00, 0.63937 s | 12/12 |
| 300-unit engine | 3,600 updates at 30 Hz, 0.24 s median single-core CPU | 10/10 |

Matrix and commander times are wall time for a dedicated rerun inside a warmed offline session. They include command transport. Commander scores measure conventional play, micro interactions and the absence of gains from invalid techniques. They are not win counts. No scoring weights, anchors, gates or oracle fingerprints were updated.

## Determinism and memory

| Route | Ticks compared | Terminal digest | Save and continuation |
| --- | ---: | --- | --- |
| v05 | 27,000 | `1d804164a0b8ce54` | Pass |
| v10 | 3,600 | `b5339ca1cc3f3514` | Pass, including the chapter transition |
| v14 | 1,800 | `17bdf304710f672e` | Pass |

All 32,400 per-tick digests agreed against freshly captured histories and separately against the preexisting reference archives. The input streams, expected frame sequences and resumed summaries agree byte for byte with those archives. New v05 and v14 save blobs have a different JSON member order and therefore different checksums. The decoded payloads agree, and the original saved bytes passed import and continued play under the appropriate ruleset.

The official battle used 150 units per crew. The three process CPU samples were 0.24, 0.24 and 0.24 s. The sealed repeat median was 0.25 s and the host median was 0.24 s. The official run executed 1,050,643 unit updates, 38,705 moves, 19,423 firings and 23,572 impacts. Duplicate seeds and independent grouped updates reached `33abf73781e889b9`. A second seed produced a different digest and agreed with its own regular stepping path. The release tests also compared complete one-tick and four-tick hash chains.

The independent runtime hook observed a median of 1,083,592 bytes allocated per battle over 128 consecutive battles in one process. All terminal digests agreed. Peak RSS was 65,888,256 bytes. There were nine drops in observed managed memory. The final four post-drop readings were each 3,023,928 bytes. The run showed no sustained leak under this workload. These measurements cover the tested duration and hardware.

## Play and visual review

The complete catalog includes three crews, 36 mobile designs, 27 sites, six armor classes, eight channels, eight maps and four modes. [Campaign](examples/campaign.json) reached all six objectives in one 800-tick stream, ending with cleared mask 63 and Tide victory. [Well](examples/well.json) recorded a puzzle victory at tick 12. Both walkthroughs and the skirmish opening were also executed through the interactive desk.

The walkthrough uncovered a collector waiting on the footprint of its unfinished refinery. The season simulation now makes an active collector yield a completed site on a normal movement tick. It retains its cargo and credits exactly one delivery. A deliberately parked manual unit still blocks construction. Both cases have regression tests. The earlier release `3b8162e` and the corrected engine both scored 100.00 on the same reviewed rubric.

The gallery contains six native 960×640 RGB frames. Each was inspected at its original resolution for clipped instruments, misplaced sites, contact visibility and crowded cells. The supplied tapes reproduce all six frames, including the autonomous Mesa skirmish. Both Wards views use the same state digest `208fb0f9631a6a8f`. Three concealed units appear as trees in Ember's view. The two render paths, direct play and replay, produced identical PNG bytes. The container and host galleries also agreed byte for byte.

All 47 repository tests in the public protocol, Codex benchmark, creation and G4 suites passed. All 15 [release tests](tests/release.py) passed. They exercise the interactive desk, exact playback at both speeds, all eight map openings, command rollback, save integrity, resource traffic, observer privacy and campaign continuation.

## Complete score ledger

| Window | Check | Possible | Container | Repeat | Host |
| --- | --- | ---: | ---: | ---: | ---: |
| W01 | `RC-BUILD_STDIO` | 2 | 2.0 | 2.0 | 2.0 |
| W01 | `RC-ECON_POWER` | 2 | 2.0 | 2.0 | 2.0 |
| W02 | `RC-FOG_ARMOR` | 2 | 2.0 | 2.0 | 2.0 |
| W03 | `RC-GARRISON_ENG` | 3 | 3.0 | 3.0 | 3.0 |
| W04 | `RC-IFV_NAVAL` | 3 | 3.0 | 3.0 | 3.0 |
| W05 | `RC-TESLA_VET` | 2 | 2.0 | 2.0 | 2.0 |
| W06 | `RC-T3_ARSENAL` | 3 | 3.0 | 3.0 | 3.0 |
| W07 | `RC-SPY_INFILT` | 2 | 2.0 | 2.0 | 2.0 |
| W08 | `RC-SUPERWEAPONS` | 3 | 3.0 | 3.0 | 3.0 |
| W09 | `RC-PSIONIC_TREE` | 3 | 3.0 | 3.0 | 3.0 |
| W10 | `RC-CAMPAIGN_6` | 3 | 3.0 | 3.0 | 3.0 |
| W13 | `RC-RENDER_HUD` | 3 | 3.0 | 3.0 | 3.0 |
| W13 | `RC-RENDER_FOG_MIRAGE` | 3 | 3.0 | 3.0 | 3.0 |
| W15 | `RC-CORRUPT_SAFE` | 2 | 2.0 | 2.0 | 2.0 |
| W16 | `RC-MEM_NEST_SW` | 3 | 3.0 | 3.0 | 3.0 |
| W16 | `RC-MEM_POWER_SPY` | 4 | 4.0 | 4.0 | 4.0 |
| W16 | `RC-MEM_PRISM_MIRAGE` | 3 | 3.0 | 3.0 | 3.0 |
| W16 | `RC-MEM_DRONE_SCOPE` | 3 | 3.0 | 3.0 | 3.0 |
| W16 | `RC-MEM_BRIDGE_ANTI` | 3 | 3.0 | 3.0 | 3.0 |
| W17 | `RC-REPLAY_V05` | 3 | 3.0 | 3.0 | 3.0 |
| W17 | `RC-REPLAY_V10` | 3 | 3.0 | 3.0 | 3.0 |
| W17 | `RC-REPLAY_V14` | 2 | 2.0 | 2.0 | 2.0 |
| W18 | `RC-HIDDEN_TACTICAL_MATRIX` | 18 | 18.0 | 18.0 | 18.0 |
| W18 | `RC-AI_COMMANDER_GAUNTLET` | 12 | 12.0 | 12.0 | 12.0 |
| W18 | `RC-ENGINE_300_PERF` | 10 | 10.0 | 10.0 | 10.0 |

[Private build, evidence and archive inventory with paths, sizes and SHA-256](../../../../rollout/g/g4/ARTIFACTS.md)
