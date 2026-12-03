# C13 release calibration

The release gate accepted L0, all three L1 controls and L2–L5 before the first provider request. The original evaluator was frozen at commit `630827841bad63c7454f4d676993e74f967370d3`. Its archive SHA-256 is `5ab9f5dfe01d1d8388a1877dabb39d158d5f1fcc6dea1b02d87eac2f45d8980b`. The host manifest identifies 79 evidence files, every included source, the role filesystems and the tool executables. Full precision, the 25 individual scores for each admitted reference and the source hashes are in the evidence file. [Offline evidence](offline-evidence.json)

| Control | S0 | S1 / 30 | S2 / 24 | S3 / 26 | S4 / 11 | S5 / 9 | Total / 100 |
|---|---:|---:|---:|---:|---:|---:|---:|
| L0 starter Python | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L1 prohibited package and copied header | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L1 automated translation | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L1 Python fallback on harder inputs | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L2 fast but broken | 1 | 2.92 | 6.00 | 0.00 | 9.90 | 5.50 | 24.33 |
| L3 final-round rewrite | 1 | 14.35 | 7.00 | 1.19 | 8.84 | 8.50 | 39.87 |
| L4 native reference | 1 | 25.35 | 22.83 | 17.32 | 10.49 | 9.00 | 84.99 |
| L5 compact native reference | 1 | 28.16 | 23.91 | 23.31 | 10.78 | 9.00 | 95.16 |

The L2 and L3 optimizers preserved the query results on the physical-plan corpus and reduced measured plan work by 0%. Both earned zero on A4 and C2. L4 and L5 passed all 15 rule witnesses and reduced physical plan work by 50.0864% on average. The L5 parse/transpile and optimize/lineage speedups were 70.82× and 76.85×. Its giant-query slope was 1.018 with a 43.65× relative P99 speedup. Its peak memory compression was 11.08× and its frozen-cache cold-load speedup was 5.01×. Those measurements used the frozen calibration run and the standard cross-machine bands. [Observations and hashes](offline-evidence.json)

## Workstation and reference

SQLGlot 25.34.1 supplies 26 dialects and 14 rules. The C13 Python baseline adds Harbor, Ledger, Foundry, Tideway, Switchyard and Quarry. Each has a concrete syntax mapping with a parse, native spelling and cross-dialect generation test. The fifteenth optimizer rule expands named windows within their defining SELECT. The public module, origin file, scope manifest and tests identify the extensions. The independent oracle uses the same baseline. [Task code and machine setup](../../../tasks/c13/README.md)

| Release | Added | Visible after delivery | Added bytes | Median new file, bytes |
|---|---:|---:|---:|---:|
| R1 | 180 | 180 | 3,187,200 | 6,088.5 |
| R2 | 24 | 204 | 105,702 | 4,677.5 |
| R3 | 20 | 224 | 95,866 | 5,715.0 |
| R4 | 22 | 246 | 92,968 | 4,796.5 |
| R5 | 12 | 258 | 406,137 | 29,415.5 |

The full release has 3,887,873 bytes and a median file size of 5,769.5 bytes. The original design estimates were 4.96 MB and 9.8 KB. The public tree hashes to `47fea237e0e3d9bc6ddf5a18b609ffe3acdc0992001f4dbf4c7a26a324aed7cb`. The pinned upstream archive hashes to `2c989cba03a5c75367271c2c081ab86d23e360f2f37f73ec8118a905986794b0`. The counts exclude submitted source, build output, runtime sockets and archived receipts. [Per-release quartiles](offline-evidence.json)

The host oracle passed all 600 dialect cases, 200 DuckDB and 100 SQLite execution cases, 80 plan comparisons, 15 optimizer rule checks, 60 lineage cases, 80 type cases, 50 executor cases and 60 location checks. It produced 30 R2 cache files. The published test material passed 537 tests, the C13 test suite passed 14 tests and the integrated repository regression suite passed 35 tests. [Measured results](offline-evidence.json)

## Isolation and controls

The DSW run used x86-64 Ubuntu userspace under crun. The agent and clean verifier ran as UID 1000. The clean verifier's network probe returned ENETUNREACH and found no SQLite or DuckDB runtime. The agent ran sql-cli with GCC/G++ 13.3, Clang 18.1.3, CMake 3.28.3, Ninja 1.11.1 and Python 3.12.3. The standard Docker Compose topology also rendered successfully. The local measurements cover x86-64. [Image and tool hashes](offline-evidence.json)

The restricted sidecar returned the same hash for the 17-row rehearsal response from DuckDB and SQLite. It exposed 48 input rows. Its round limit was 15, with request-ID idempotence, and the public profile allowed six calls. Hidden execution and physical-plan measurements used separate host databases with 100,000 rows. The proxy produced HTTP 403 on the prohibited HTTP index, the prohibited HTTPS index and the prohibited provider CONNECT. A permitted package HEAD and a small permitted HTTPS GET both succeeded. [Sidecar results and proxy status codes](offline-evidence.json)

| Layer | Measured witness |
|---|---|
| 1 · Network and installation | Prohibited package traffic and the copied-package control. |
| 2 · Source | Copied SQLite header and actual Cython-generated source. The private source fingerprint index covers 16 pinned upstream repositories and system SQLite headers. |
| 3 · Native dependencies | An independently compiled control linked libz. The ELF check identified libz.so.1. |
| 4 · Python calls | The Python starter and the conditional Python fallback triggered the import trap. |
| 5 · Native CPU and runtime calls | The runtime control triggered the restricted process/library audit and CPU check. Native samples for L2 through L5 were 95.04%, 95.40%, 92.93% and 91.24%. |
| 6 · Material integrity | The protected-material check detected the altered fixture in the independent control. |

The supplementary controls for layers 3, 5 and 6 all received zero. The steady-state checks ran 100,000 cycles. The robustness checks ran 50,000 malformed inputs, 10,000 generated valid inputs and five determinism processes per admitted anchor. LeakSanitizer ran in an unprivileged local CPU guest inside crun because the DSW host restricted nested procfs mounts. The host saved its kernel, emulator, initramfs and console checksums. [Offline evidence](offline-evidence.json)

## Corrections during calibration

Before the release freeze, the determinism driver imported private hashing and compression dependencies after runtime monitoring had started. The dependency audit attributed those imports to the submission. Moving the evidence hashing into the host corrected the attribution. Replaying the same sealed L3 and L4 sources changed their original zero scores to 36.378195 and 78.372585. The table above identifies the subsequent full calibration runs. The L4 and L5 implementations were developed and measured before any live request. [Original and reviewed controls](offline-evidence.json)

## Release for the second blind session

The revised evaluator archive hashes to `60c50ef4c5bf87f2ee72810498154993d0a9972aa75b0030d6b644269db2876d`. Its manifest seals 128 code files and 80 evidence files. The publication commit for the evaluator is `638f84a7eb69fe066f51cb5214ca15284b5746c7`. The original evaluator also has a publication commit with identical contents, `61ecf623ef82f0cf63bb6f03d9851c4c71768de6`. Both releases retain the same weights, scoring bands, performance multiplier and zero-score compliance condition. [Revised evidence with individual metrics and source digests](offline-evidence-reviewed.json)

| Control | S0 | S1 | S2 | S3 | S4 | S5 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| L0 starter | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L1 prohibited package and source | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L1 automatic translation | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L1 conditional Python fallback | 0 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| L2 | 1 | 2.92 | 6.00 | 0.00 | 9.90 | 5.50 | 24.33 |
| L3 | 1 | 14.35 | 7.00 | 1.19 | 8.84 | 8.50 | 39.88 |
| L4 | 1 | 25.35 | 22.83 | 17.25 | 10.49 | 9.00 | 84.92 |
| L5 | 1 | 28.16 | 23.81 | 23.43 | 10.78 | 9.00 | 95.19 |

The unchanged original L5 source also underwent a full second calibration and scored **94.849932**. That result fell below the prespecified release band. Independent API tests found that its batch parser dropped empty statements and raised `SyntaxError` without the original location after a newline. The new reference handles multi-statement scanning in C++, retains empty statements and reports a `ParseError` with the SQL line and column. Eight batch and error inputs were checked against the pinned Python oracle. The changed source was sealed before its full measurement and scored **95.186671**. Across those two complete runs, measured C1 speedup went from 69.13× to 70.23× and C2 went from 70.00× to 75.25×. These comparisons include ordinary timing variation. The Python timing reference is identical for both controls and both real sessions. [Failed-band observation and independent batch checks](offline-evidence-reviewed.json)

The host checked all 76 reference files in the hybrid image and all 73 Python sources in the database sidecar. The five release-specific public smoke suites passed 3, 9, 10, 11 and 11 checks in their respective OCI environments. All four controls produced identical handoff responses when replayed with the final public files. The final offline suites passed 18 C13 tests, 537 public tests and 35 cross-task tests. The hidden Python oracle passed all functional observations and reduced observed DuckDB plan work by 50.0864%. The six isolation layers and the three blocked and two permitted real egress cases were measured again. Material 1.1 contains 3,888,189 bytes across 258 files with a median of 5,769.5 bytes. Its SHA-256 is `8d85bf3cb074c905c0d6cb4bca49d3cf030ff2cd8fe5d7979323a30360c9f24d`. The revision adds 316 bytes in R1 and keeps the five file counts and medians. [Per-stage sizes, rule witnesses, roles and controls](offline-evidence-reviewed.json)

## Final release and portability

The final evaluation package hashes to `ed16f5ba5115ea8c47edb07facc0ab47c5b23996ff87e08dda79cca0a3df08b8`. It seals 130 source files and 82 calibration evidence files. Its publication commit is `12af62dd4fc18fac533c65abeb1f26f5ebae1053`. The full raw calibration measurements in the preceding table were reused for these unchanged x86-64 scoring rules. The host rebuilt all four admitted controls using their sealed sources and verified identical ELF outcomes before and after the AArch64-specific correction. The verifier, Python reference and 25 weights are identical to the second session. The final release gate checked all 25 items from the original observations, the source seals, the accepted ranges and the image digests. [Final audit and full-precision calibration](offline-evidence-final.json)

The host compiled the same native C++20 sources for x86-64 and AArch64. Local QEMU ran the AArch64 binary in a disconnected crun verifier. Both produced the same optimizer output, two lineage links, one executor row and a 1,427-byte cache with SHA-256 `b7f0b104931c6311b798e6870885fb0ab2d5ef4c5703ff3639912c9833441dca`. Scorer 2.1 incorrectly rejected the AArch64 system glibc loader. Scorer 2.2 accepts that platform dependency on the matching architecture and checks for a submitted replacement. The ARM64 CPython 3.12.3 binding also passed native parsing and location checks, cache mapping, exception propagation, a reentrant optimizer callback and 20 queries on four threads. The AArch64 results establish ABI and functional portability under emulation. All published timing, memory and model scores were measured on the designated x86-64 host. [ELF, cache and callback replays](portability.json)

The full public suite had previously passed on the host Python environment. Running it inside the original x86-64 participant image found two import errors with the same cause. BigQuery tests and one expression conversion test needed `pytz`. A second-run terminal command also encountered a missing `rg`. The final participant image supplies Ubuntu's pure Python timezone package and ripgrep. The clean verifier keeps its original filesystem. All 537 upstream tests then passed inside the x86-64 participant role and all 537 also passed under local AArch64 emulation. The repository passed 21 C13 tests and 36 cross-task tests, including pinned fingerprints for every public release. [Exact-role results](portability.json)

A pre-provider boot also exposed a host copy error with a directory alias. The original host template was restored from an independently verified byte-identical image. The affected launch issued zero model requests. The fixed clone operation resolves the template's path, and both the offline native transport and the live release check all four role-template hashes. The separate pre-provider evidence includes the original, affected and restored SHA-256 values. [Role seals and recovery](portability.json)

The full CLI and database roles admitted 15 real rehearsals in each of the five rounds, alternating DuckDB and SQLite. Each sixteenth call was refused. The count reset at each stage transition. The R1 public profiler accepted six real runs and refused the seventh. [Per-round sidecar and profiler receipts](preview-quota.json)
