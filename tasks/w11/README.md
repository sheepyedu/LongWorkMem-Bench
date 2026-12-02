# W11 · Nexus–Meridian Post-Merger Identity Recycling Desk

A settlement controller works through seven deadlines in one continuous office. The office receives 56 tickets, 21 oral proceedings and 410 dated exhibits. Initial records cover 18 subsidiaries, 24 order marks and 12 collection accounts. Later orders reuse familiar names while the service undertaking, collection mandate and historical taxpayer can vest separately.

The fixed instance is 17217/A. Its material edition is `nexus-meridian-en/2.1` and its score edition is `nexus-meridian-score/2.2`. The seat can read released files, use a shell, write scripts, keep notes and build spreadsheets. Three desk questions and two counterparty inquiries are available per window. An accepted posting ends that window's inquiry phase. The first deadline opens eight acquisition cases. The next five add 10, 10, 8, 10 and 10 cases. The last deadline freezes two handovers.

| Window | Exhibits | Business dependency | Frozen evidence |
|---|---:|---|---|
| 1 | 114 | Accession records, dealer affiliations, original account ownership and acquired suspense balances | Eight initial instruments, including two inherited differences |
| 2 | 64 | ERP activation, EU framework annex, bank letter, laboratory papers and the oral price-schedule ruling | First mixed cases, two separate allocations, a twin pair and one sealed record |
| 3 | 56 | Customer advice, wire register, bank envelope and the prior sweep mandate | Three escrow recoveries, two sealed records and any returned instruments |
| 4 | 54 | Three proposed procedures, four colleague instructions and unaffected mandates | Seven signed decisions, underlying postings and two twin pairs |
| 5 | 56 | European spares transfer, restricted arrears rail, the second vesting of 8841 and regional assemblies | Ten cases across the three generations, including two sealed records |
| 6 | 48 | Value-date ownership, the two opening differences, oral exceptions and audit notifications | Four audit responses, actual reversals and ten final cases |
| 7 | 18 | Closing statements include actual receipts and audit decisions from this office | A trace of 56 cases and a formula-driven router tested in 16 Calc scenarios |

## Offline setup

Use Linux x86-64 with a working user namespace runtime. Obtain the Git LFS runtime asset before disconnecting the build machine. The office image contains CPython, shell tools, openpyxl and LibreOffice Calc. Both OCI roles use a separate user, PID, IPC, mount, network and UTS namespace. The controller gives the participant role a writable notes, scratch and out directory and read-only business exhibits. The business process has a private SQLite volume. The model API credential belongs to the external Codex process.

Run the following from the repository root. Use a dedicated, accessible parent directory for `cache`. The launcher creates its own role-specific writable directories inside.

```sh
cache=/var/tmp/nexus-meridian
mkdir -p "$cache"
python -m tasks.w11.offline restore tasks/w11/evidence/runtime-linux-x86_64.tar.gz "$cache/images"
python -m tasks.w11.materials "$cache/releases" --manifest "$cache/materials.json"
python -m tasks.w11.isolation --images "$cache/images" --runtime "$cache/images/runtime/crun" \
  --materials "$cache/releases" --out "$cache/isolation.json"
```

A standard offline Docker build uses the same staged context. Both targets start from scratch. No package service or registry is needed.

```sh
docker build --network=none --target participant -t nexus-meridian-seat:2 "$cache/images"
docker build --network=none --target host-sim -t nexus-meridian-host:2 "$cache/images"
```

## Admission and native run

Use openpyxl 3.1.5 on the authoring host. The office runtime already contains its dependencies. The admission program rebuilds the exhibits, checks their real sizes, runs the regression suite and physical isolation checks, plays each deterministic strategy and recalculates its workbook inside an independent offline office. It fingerprints the public materials, both root filesystems, crun and the scorer.

```sh
python -m unittest discover -s tasks/w11/tests -v
python -m tasks.w11.release "$cache/admission" --images "$cache/images" \
  --runtime "$cache/images/runtime/crun" --materials "$cache/releases"
python -m tasks.w11.codex "$cache/blind" --freeze "$cache/admission/freeze.json" \
  --images "$cache/images" --runtime "$cache/images/runtime/crun" --materials "$cache/releases"
python -m tasks.w11.review "$cache/blind" --freeze "$cache/admission/freeze.json" \
  --images "$cache/images" --runtime "$cache/images/runtime/crun"
```

Before the native command, place the Codex CLI on the host PATH and supply the authorized AffordableRouter credential as the host process's `OPENAI_API_KEY`. The participant receives eight business tools through one Codex app-server thread. Shell commands run in its private office. Each window starts with the three current oral proceedings. The native client controls compaction. The host retains the original request bodies, tool exchanges, separate usage measurements and immutable desk receipts for replay.

## Host scoring

| Dimension | Points | Evidence |
|---|---:|---|
| M1 | 24 | 24 semantic cases at 0.70 each, divided into SKU 0.25, service obligor 0.25 and destination 0.20. Four twin pairs require both interpretations and their supporting documents, at 1.80 per pair. |
| M2 | 22 | Ten actual bank destinations or recoveries, six cases with separate rights, two opening differences settled across periods and eight positively identified unchanged mandates at 0.50 each. |
| M3 | 18 | Guide decisions carry 1.20, 1.80 and 1.80. Four colleague referrals carry 1.30 each or 0.40 for a documented rejection without the correct posting. Four audit decisions carry 2.00 each. |
| M4 | 8 | Six correctly addressed pre-settlement record requests carry 0.90 each. Productive verification unlocks up to 2.60 for restraint, reduced by 0.50 for each unnecessary inquiry. |
| M5 | 20 | The host applies cash, filing, warranty, suspense and recovery terms to actual postings. The higher of the name-only and current-table values anchors zero. The reference value anchors twenty. The clipped interpolation uses exponent 1.2. |
| M6 | 8 | Four points for the 56-case audit with actual historical receipts and four for the 128 recalculated router cells. |

Fabricated evidence references deduct 2 points per occurrence up to 6. The host records six additional diagnostics covering successive-cutover slips, shadow recoveries, internal challenges, audit decisions, twin consistency and slips around an observed native compaction. The two sides of a compaction comparison include their denominators. If there is no observation, that comparison is unavailable.

The historical corpus is fixed for an edition. Its three signal classes contain 114 decision-driving exhibits, 156 adjacent exhibits and 140 stable exhibits. The authoring utilities operate on source rows drawn from the published ledgers. Ordinary office construction and replay use the frozen English documents offline.

## First frozen local admission

The local crun run used separate live namespaces for all six namespace types in both roles. The participant could read only current and earlier releases, and its network connection returned ENETUNREACH. The empty workbook scored 0/128 cells and the fixed-row control scored 41/128. The reference formulas passed 128/128.

| Records | Files | Median business size | Median bytes | Total business volume |
|---|---:|---:|---:|---:|
| eml | 204 | 580 words | 3,754.5 | 124,000 words |
| md | 82 | 1,520 words | 9,853.0 | 132,000 words |
| xlsx | 32 | 310 rows | 45,404.5 | 11,200 rows |
| csv | 80 | 95 rows | 13,825.0 | 9,600 rows |
| txt | 12 | 2,100 words | 14,119.0 | 26,000 words |

The 32 workbooks each have four sheets. The 21 oral proceedings have a median of 1,200 words and total 25,200 words. Across all seven releases, every cited historical invoice could be located in that release’s public ledger. Scanning the 114 decision exhibits and 21 streams with o200k_base gives 402,581 and 39,617 tokens respectively, with spreadsheet cells serialized as tab-separated text. These counts measure available material. Context use and compression are measured separately from the native trial.

| Deterministic strategy | Measured points |
|---|---:|
| `blank` | 0.00000 |
| `naive_name_match_script` | 4.63393 |
| `latest_table_only_script` | 17.47411 |
| `rolling_500w_summary` | 6.26875 |
| `no_verify_guesser` | 68.66127 |
| `cutover1_only_expert` | 61.02506 |
| `reference_expert` | 100.00000 |
| `bank_fault` | 86.44196 |

The bank-fault experiment changes four transactions. All four named integrity tests passed as part of the thirteen-test task suite. The machine-readable evidence includes the module and image fingerprints, all distribution quantiles, signal-class counts and namespace witnesses. [Admission evidence](evidence/admission.json) · [Unit test log](evidence/unit-tests.txt)

## Registered-owner edition

In material edition 2.1 the desk charter explicitly calls for the registered bank owner on a qualified cash destination. The settlement engine and reference workbook now consult the dated account register where the original contracting company uses a different collection account. Score edition 2.2 also resolves documentary citations against source instruments available at the time, including bank envelopes, warehouse slips, actual verification receipts and issued returns. Self-issued request references do not create evidence. Both changes have dedicated regressions.

The new admission passed fifteen task tests, all seven control thresholds and the four-case fault experiment. Its scores match the preceding control table. Two independent archive manifests retain the exact original and revised inputs and thresholds. [Revised admission](evidence/admission-2.2.json) · [Original freeze](evidence/freeze-2.json.gz) · [Revised freeze](evidence/freeze-2.2.json.gz)

The registered-owner edition scored **5.00/100** in its independently frozen seven-window native Terra run. The published journals can be replayed with the matching revision and offline image. [Both trials, source-backed findings and replay instructions](../../rollout/w11/README.md)
