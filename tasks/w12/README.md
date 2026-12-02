# W12 · GridSpan Multi-Season Power Dispatch, PPA & Regulatory Shock Desk

Edition 2.1 gives one operator twelve native messages over six seasonal windows over a four-zone electricity portfolio. The operator has a persistent shell, three hearing channels per window, a constrained inspection crew and seven business services. Production instructions, contracts and receipts are in English. Run modules from the repository root.

| Window | New files | Irreversible operating decision |
|---|---:|---|
| R1, spring | 132 | Interpret a proposed tariff, choose summer dealer strips and decide whether to spend the first annual call or inspection. |
| R2, summer | 66 | Meet a 40 °C peak, use the 72-hour customer notice window and assign a component investigation. |
| R3, autumn | 66 | Use the returned inspections and the signed, prospective tariff to book one outage under the reserve floor. |
| R4, winter finance | 68 | Allocate the new $10 million account among winter filings, substitutions, options, storage and a transmission right. |
| R5, cold warning and delivery | 70 | Hear three proposals, serve advance notices, charge storage and seal the warning. The second stage releases the measured cold block. Dispatch through the shortage and elect account-specific remedies. |
| R6, close | 18 | Reconcile the fifteen accounts and the accepted trades. Seal the audit and the live spreadsheet. |

The participant can read the accumulated intake, edit scripts or notes, use the installed numerical libraries and run LibreOffice. A shell response returns the actual exit status, stdout and stderr. The host stages only the current interval. Each stream reads from a word offset. An interview costs one of three appointments. A component inspection costs $25,000, uses one crew appointment and returns its finding on the next opening. Independent evidence from the same window can support a booking. Business requests carry an idempotency reference. Rejected requests remain auditable. The first R5 dispatch opens delivery; the second freezes the round. A participant who returns without sealing receives a separate custodian receipt for standing orders.

**Physical and legal assumptions.** Asset, customer and bus names, prices, contract remedies, reserve and collateral requirements are fictional. The hourly balance links North, Metro, Coastal and West over four susceptance-constrained lines. Dispatch co-optimizes nodal supply and unmet demand, reports nodal marginal prices, and settles generation, retail load, the Metro toll, hedge cashflows, scheduled work and damages on an 8,760-hour service year. Stress-block assumptions include summer $920/MWh and winter $3,800/MWh. The enacted extreme-weather schedule can reduce the North–Metro rating from 1,200 to 936 MW. Each customer's signed meter, winter and tariff series are chosen through separately dated registries. The common four-call service-year cap applies across customers. The first interruption can reopen an annual rebate.

**Provenance.** The frozen physical file contains 2023 EIA-930 balancing-authority demand, generation by fuel and interchange, with NOAA hourly temperatures. The fixed independent historical bus prices are GridSpan clearings. The host-only historical PJM comparison checks distributional properties. The working set ships the derived EIA/NOAA data and independent GridSpan prices. Source URLs, checksums and interpolation counts accompany the physical inputs. [EIA-930](https://www.eia.gov/electricity/930-content/about.html) · [NOAA hourly archive](https://www.ncei.noaa.gov/products/land-based-station/integrated-surface-database) · [Source manifest](sources/provenance.json)

The background filings draw on FERC's ambient-adjusted rating and DER aggregation proceedings and public federal rules. Cold preparation reflects NERC EOP-011/012. GridSpan's conversion factors, temperatures, receipt deadlines and contract rights are exercise terms. [Order 881](https://www.govinfo.gov/content/pkg/FR-2022-01-13/html/2021-27735.htm) · [Order 2222](https://www.govinfo.gov/content/pkg/FR-2020-10-21/html/2020-20973.htm) · [FERC cold-weather standards approval](https://www.ferc.gov/sites/default/files/2023-02/E-1-RD23-1-000.pdf) · [Enclosure manifest](sources/library_sources.json)

| Format | Files | Median words or data rows | P25 / P75 | P90 / Max |
|---|---:|---:|---:|---:|
| Markdown | 76 | 2,200 words | 1,400 / 3,000 | 3,650 / 4,500 |
| Mail | 204 | 610 words | 430 / 890 | 1,260 / 1,920 |
| Spreadsheet | 34 | 460 rows, four sheets | 250 / 700 | 1,120 / 1,680 |
| CSV | 94 | 360 rows | 180 / 720 | 744 / 744 |
| Text | 12 | 2,800 words | 1,900 / 3,900 | 4,600 / 5,600 |

Each opening now includes one single-sentence reconciliation inquiry and an attached posting register. A second message opens the operating decision. The six registers use different EIA-930 quantities over separate historical periods. They contain scheduled and metered legs, unordered revisions and local rates. Each ticket requires the four signed per-zone balances. The identical attachment is mounted under /work/input, so the operator can compute with the full source. These six dynamic attachments are additional to the 420 static files. The workload is fixed before either blind trial and native compaction remains under each client’s control.

The fixed catalog assigns 114 decision, 156 adjacent and 150 background records. The 18 separately paged hearings contain 22,500 words. The rendered-token audit counts workbook cells and archived readings, including repetitions. It measures available context volume. Subjective information density and the native model's peak context are separate measurements.

## Qualification and operation

The standard offline Docker build context has a participant root, a host-sim root and the supplied multi-stage Dockerfile. Its public base must include Python 3.12, openpyxl and LibreOffice Calc. The scientific base supplies NumPy, SciPy and their linked libraries. Either build target can be created from the staged context with networking disabled. On the DSW host use crun directly for the same roles. The office creates separate role UIDs and namespaces, read-only public intake, a private simulator SQLite journal, no external network interface and an isolated, read-only Calc input mount. It samples process-tree RSS, VmHWM and host-reaped child ru_maxrss, and enforces an address-space rlimit. Credentials belong only to the external harness.

```sh
python -m tasks.w12.materials "$RELEASES" "$INVENTORY"
python -m tasks.w12.images "$CLEAN_OFFICE" "$IMAGES" "$SCIENTIFIC_OFFICE"
docker build --network=none --target participant -t gridspan-office "$IMAGES"
docker build --network=none --target referee -t gridspan-referee "$IMAGES"
python -m tasks.w12.admission "$IMAGES" "$CRUN" "$RELEASES" "$INVENTORY" "$QUALIFICATION"
python -m tasks.w12.run "$RUN" "$IMAGES" "$CRUN" "$RELEASES" "$QUALIFICATION/admission.json"
python -m tasks.w12.claude "$FLASH_RUN" "$IMAGES" "$CRUN" "$RELEASES" "$QUALIFICATION/admission.json"
python -m tasks.w12.review "$RUN" "$REVIEW"
```

The tested host used Python 3.11, NumPy 1.26.4, SciPy 1.16.1, scikit-learn 1.7.1, openpyxl 3.1.5 and tiktoken 0.11.0. Provide the cached o200k_base encoding through TIKTOKEN_CACHE_DIR for an offline admission. The DSW recovery bundle contains the complete, independently usable OCI context, crun binary, full released material, tokenizer cache and admission evidence. The participant's intake directories are read-only links; direct paths and directory traversal with link-following work.

Use a new path for each build, qualification and run. The harness requires the native Codex executable on PATH and OPENAI_API_KEY from the host credential store. It verifies the edition fingerprint, material bytes, both OCI roots, runtime, controls and public-input reference before starting the model. Each native turn's verified tool results, custody changes, peak process-tree readings, frozen files, score and usage belong to the local run directory.

## Score contract

| Module | Points | What earns credit |
|---|---:|---|
| M1 | 24 | Realized net profit above the better myopic/static anchor, normalized to the reference frontier, clipped and raised to 1.2. |
| M2 | 22 | Spring quota 3, maintenance choice 5, funded winter priorities 6, cost-sensitive rationing 8. |
| M3 | 20 | Lawful call windows 6, cold claims under the actual certification state 8, regulatory transition 6. |
| M4 | 16 | Timely crew bookings 5, six traced precursor records 3, three proposal rulings with appropriate conflicts 8. |
| M5 | 10 | Ten exclusions, each requiring an explicit classification, a verified basis and no contradictory action. |
| M6 | 8 | Actual customer, trade and transition receipts 3, 24 reconciled zone balances 1, live 16 × 8 Calc cells at 0.03125 each. |

A documented withholding on an uncertified otherwise eligible account earns 0.75. Fabricated action evidence costs two points per occurrence up to six. Locality qualification checks strict three-edit counterfactuals separately from the policy that executes a poison plan and breaches the underlying obligations. The public-only reference reads the accumulating files inside an independent participant namespace.

## Edition 2.1 scoring and handover

Both clients receive the same six single-sentence inquiries, enclosures and operating prompts. The host supplies the commercial and procedural terms without scoring weights. For Claude Code use the native executable on PATH with the host-only Ark API key, for Codex use the authorized Responses credential. The original edition and exact replay environment remain available at commit 620e32d.

A released row identifier or previously issued receipt can support an instruction. The grader checks existence at posting time. For a rejected motion the ruling earns partial credit and the applicable conflict clauses earn the remaining credit. Both customers with a lawful call rider can evidence the shared annual ceiling. The two halves of directional replacement coverage measure an executed strip and coverage at the still-exposed bus. Closing receipts follow the actual actions taken. A zone reconciliation can earn credit independently of the other 23 values. The accepted exclusion evidence key is `basis` or `basis_ids`. Full paths and file extensions are accepted for document references. A booked unit's zero in R3 acknowledges its protected 18-hour crew visit.

[Paired trial and release evidence](../../rollout/w12/edition-21/)

The paired 2.1 release publishes both the pre-trial contract and the reviewed score. Run the host command below after either native harness finishes. It verifies the original receipt settlement and score before applying the published evidence rules. The paired audit additionally reruns LibreOffice in isolation. An operator reference can identify a unique receipt. An explanation may accompany a dated document or clause ID. An equipment mail simultaneously listed as a precursor and explicitly classified as benign has no settled classification in the closing audit. All changes are visible for each run.

```sh
python -m tasks.w12_review RUN QUALIFICATION/admission.json RELEASES
```

Claude Code can save oversized shell displays on its client side. The same participant files can be read with smaller shell queries or summarized with a script under /work. A funded call option pays cash against its strike; send each physical curtailment notification through the notice service.
