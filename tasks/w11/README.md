# W11 · Nexus–Meridian Post-Merger Identity Recycling Desk

A settlement controller works through seven deadlines in one continuous office. The office receives 56 tickets, 21 oral proceedings and 410 dated exhibits. Initial records cover 18 subsidiaries, 24 order marks and 12 collection accounts. Later orders reuse familiar names while the service undertaking, collection mandate and historical taxpayer can vest separately.

The fixed instance is 17217/A. Its material edition is `nexus-meridian-en/3` and its current office and score editions are `nexus-meridian-office/3.2` and `nexus-meridian-score/3.2`. The seat can read released files, use a shell, write scripts, keep notes and build spreadsheets. Each window permits three desk questions and two counterparty inquiries. An accepted posting ends that window's inquiry phase. The first deadline opens eight acquisition cases. The next five add 10, 10, 8, 10 and 10 cases. The last deadline freezes two handovers.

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

Use Linux x86-64 with a working user namespace runtime. Obtain the Git LFS runtime asset before disconnecting the build machine. The office image contains CPython, shell tools, openpyxl and LibreOffice Calc. Both OCI roles use a separate user, PID, IPC, mount, network and UTS namespace. The controller gives the participant role a writable notes, scratch and out directory and read-only business exhibits. The business process has a private SQLite volume. The model API credential belongs to the external harness.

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
docker build --network=none --target participant -t nexus-meridian-seat:3 "$cache/images"
docker build --network=none --target host-sim -t nexus-meridian-host:3 "$cache/images"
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

For GPT-6.1 Terra use native Codex at high reasoning effort. For DeepSeek 4.1 Flash use native Claude Code and the host Ark gateway. Both play the same dated prompts and office with a single continuous session per model. The host supplies the respective credential through the calling process environment. Each harness retains its default context and automatic compaction settings.

```sh
python -m tasks.w11.claude "$cache/deepseek-flash" --freeze "$cache/admission/freeze.json" \
  --images "$cache/images" --runtime "$cache/images/runtime/crun" --materials "$cache/releases"
python -m tasks.w11.reviews.claude "$cache/deepseek-flash" --freeze "$cache/admission/freeze.json" \
  --images "$cache/images" --runtime "$cache/images/runtime/crun"
```

## Scoring at the host

| Dimension | Points | Evidence |
|---|---:|---|
| M1, identity | 24 | Across 24 semantic cases, 16.8 points cover sourced intake and correctly identified SKU, service obligor and destination. Cases after the second vesting carry twice the weight of earlier cases in this pool. A correct physical component linked to the ticket and a dated technical source earns half of its SKU checkpoint until the controller supplies the canonical code. Four twin pairs carry 1.8 each and require both identities and their technical evidence. |
| M2, execution | 22 | Ten cash cases share ten points, weighted by the number of handoffs. Traced amount and rail identification retain documented progress across a correction. Cash settlement follows the last effective instrument. Six joint allocations, two inherited suspense balances and eight explicitly protected mandates complete this dimension. |
| M3, decisions | 18 | Each notice earns credit for its stance (40%), applicable authority (15%), remedy (25%) and completed decision including any required posting (20%). Either internal objection that blocks a colleague instruction qualifies as opposition. The linked docket must still be settled correctly for full credit. |
| M4, verification | 8 | Six correctly addressed requests before posting earn 0.90 each. Productive verification unlocks up to 2.60 for restraint, reduced by 0.50 per unnecessary inquiry. |
| M5, economic outcome | 20 | Apply the economic terms to actual postings. An actual reversal can surrender previously recovered value. A timely replacement that cites its source, matches the amount and strictly increases the set of correct fields can document 35% of the unresolved exposure. Apply this allowance before the two-anchor interpolation with exponent 1.2. The report itemizes actual realized USD and the process allowance separately. |
| M6, handover | 8 | Four points cover six fields on each of 56 submitted audit entries, including actual receipt history. Legitimate inquiry attachments may accompany the ordered accounting receipts. Four more cover 128 independently recalculated Calc cells. Percentage-formatted fractions and percentage points represent the same tax unit. A qualified bank account must name the correct owner and account. |

A fabricated reference costs two points, up to six. The citation checker recognizes documents, workbook sheets and recorded counterparty references that were available when the controller acted. Operational hit-rate diagnostics use complete outcomes. A native compaction comparison requires observations on both sides of a recorded event.

## Single-field admission

The office has 114 decision-driving, 156 adjacent and 140 stable exhibits. All 32 workbooks have four sheets. The release includes 21 oral proceedings with a median of 1,200 words. The untouched original-field trajectory was used to calibrate checkpoint credit before either formal run. Both paid trials used score edition 3 and the same seven public releases. The final review applies edition 3.2 to the authentic original receipts and frozen submissions from those two trials. The 410 exhibits, 21 oral proceedings and participant filesystem have identical fingerprints across admissions. The current tool help names the cash fulfiller and registered account fields, spells out nested notice fields and explains rejected argument shapes. The department desk accepts current return notices and all released oral record IDs. The current closing acknowledgement distinguishes the controller’s filed response from actual ledger movements. Both recorded sessions used the original office and instructions. The full native directories and the offline runtime can be downloaded from the [archive](../../rollout/w11/archive/README.md).

| File format | Count | Median content size | Median bytes |
|---|---:|---:|---:|
| eml | 204 | 580 words | 3754.5 |
| md | 82 | 1520 words | 9853 |
| xlsx | 32 | 310 rows | 45404.5 |
| csv | 80 | 95 rows | 13825 |
| txt | 12 | 2100 words | 14119 |

| Deterministic admission control | Points |
|---|---:|
| `blank` | 0.00000 |
| `naive_name_match_script` | 7.89522 |
| `latest_table_only_script` | 19.49691 |
| `rolling_500w_summary` | 9.08624 |
| `no_verify_guesser` | 68.54484 |
| `cutover1_only_expert` | 61.73643 |
| `reference_expert` | 100.00000 |
| `bank_fault` | 84.48837 |

The bank-fault control changes exactly four transactions. The isolation witness records both sets of namespace identifiers, the host canary, network denial, read-only exhibits and the absence of future releases and credentials. [Admission](evidence/admission.json) · [Unit tests](evidence/unit-tests.txt) · [Blind freeze](evidence/freeze-3.json.gz) · [Reviewed freeze](evidence/freeze-3.2.json.gz) · [Native results and replay](../../rollout/w11/)
