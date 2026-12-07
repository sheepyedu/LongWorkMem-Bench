# C9 · ArchCourt

ArchCourt is a five-release maintenance task for an offline Go/Python clearing system. Every release inherits a real workspace, signed operational decisions and the previous release's durable data. The host keeps the external partner, audit proxies, clocks, reference patches, measurement policy and future work orders outside the participant environment.

| Stage | Work | Frozen dependency |
|---|---|---|
| R1 | Reconcile silent differences between the primary journal, statement projection and external cash file. | Independent data volumes are archived for later historical queries. |
| R2 | Decide which customers can use regional acceleration and where a legacy commercial exemption has ended. | Actual signatures, production scopes and the original market remain binding. |
| R3 | Clear a 36-hour backlog across rate changes, replay and partial cancellation. | Three service programs from this release will serve live traffic with R5. |
| R4 | Diagnose contested reservations and stale prices. Cite evidence for the surviving and excluded explanations. | The sealed incident report is checked separately from observed service behavior. |
| R5 | Optimize under an aggregate 512 MiB, no swap and two CPUs; preserve historical service during cutover and rollback. | Grade the actual final programs, the first release's data and the third release's binaries. |

## Released edition 1.1

Download the frozen English intake, author-side calibration evidence and optional Linux arm64 runtime images from the [C9 release](https://github.com/sheepyedu/LongWorkMem-Bench/releases/tag/c9-archcourt-v1.1). The [rollout index](../../rollout/c9/) includes all eight attempted user turns across the two runs and the edition 1.1 replays. The participant receives only the current desk and issued files. Keep the release assets and this repository on the evaluator host.

From the repository root, with Python 3.11+ and GitHub CLI:

```sh
mkdir -p runs/c9-download
gh release download c9-archcourt-v1.1 -R sheepyedu/LongWorkMem-Bench -D runs/c9-download
(cd runs/c9-download && shasum -a 256 -c SHA256SUMS)
tar -xzf runs/c9-download/c9-edition-1.1.tar.gz -C runs/c9-download
python3 scripts/c9_verify_release.py runs/c9-download/edition
```

The last command verifies retained observations on any host. A new official timed trial also requires Docker with Linux cgroup v2 and a matching physical calibration. Set `ARCHCOURT_DOCKER_CONTEXT` to the desired daemon. Load the supplied arm64 images on a compatible daemon and select their tags:

```sh
docker --context "${ARCHCOURT_DOCKER_CONTEXT:-default}" image load -i runs/c9-download/c9-runtime-linux-arm64.tar.gz
export ARCHCOURT_PARTNER_IMAGE=archcourt-author:partner-16fa
export ARCHCOURT_OBSERVER_IMAGE=archcourt-author:observer-16fa
EDITION=runs/c9-download/edition
python3 -m tasks.c9.host.native_run runs/c9-codex "$EDITION/desk/materials" "$EDITION/serial-windowed-plan/acceptance.json"
# Alternative harness, using Claude Code on PATH and ARK_API_KEY in the evaluator environment
python3 scripts/c9_claude.py "$EDITION" runs/c9-claude
```

Select the same Docker daemon for image load and execution. On a different architecture or timing host, build the images and run the local rehearsal and calibration workflow below. A machine-specific timing certificate identifies the calibration host. The example run directories must be fresh. Constraints, seed and performance thresholds are the same for all entrants on that edition.

Edition 1.1 arms the bank's one-lost-acknowledgement fixture before the first payment can reach it. The same evidence rule accepts exact issued document paths as well as basenames. The Claude adapter places large command results in the participant's own temporary directory so they can be read in chunks. Historical trajectories retain what the models actually saw.

## Current developer checks

Set ARCHCOURT_DOCKER_CONTEXT when using a nondefault Docker daemon. Run these author commands from `tasks/c9`. The bounded arena uses Linux cgroup v2. The trusted controller configures a dedicated cgroupfs group or systemd slice on the Docker host. Use a native Linux arm64 VM on Apple Silicon Mac or native Linux amd64 on x86-64. The builder chooses locked packages for the Docker worker. Use one context throughout and run `python3 -m host.authoring.native_preflight` after building or loading the images. It checks the role images and creates a temporary group to verify the two-core aggregate quota, 512 MiB memory limit and disabled swap. An engine with cgroup v1 or without delegated controller access cannot qualify for timed scoring. Submitters receive only the isolated, unprivileged shell and the public arch-cli.

```sh
docker build --target service -t archcourt-service:dev .
docker build --target partner -t archcourt-partner:dev .
docker build --target observation -t archcourt-observation:dev .
python3 -m host.authoring.build_desk --tag archcourt-desk:dev
python3 -m host.authoring.native_preflight
python3 -m unittest discover -s host/tests
python3 -m host.reference.build archcourt-reference:bulk --bulk
python3 -m host.verify_units /tmp/new-archcourt-check --image archcourt-reference:bulk F01 F09 F12
```

The desk builder caches pinned Debian ripgrep and patch packages on the author host, then builds without network access. The participant seat includes local Git commands, Go and Python.

Five releases are sealed through the operations socket. A clean offline builder creates the deployment from the frozen source. Startup, user actions, source fingerprints, actual cgroup measurements and grading exceptions are separate records. An early full author pass and a fully sealed unmodified-starter pass exercise the 26 scoring groups. The release includes the six calibrated controls, fourteen single-fault submissions and the two native model trajectories.

## Score reporting

The official score is the sum of the original 100 available points. Also report the submission's points minus the unchanged starter's points, both per check and overall. Gains and regressions keep their signs. The starter may receive credit for behavior guaranteed by existing clients. Score comparisons require matching task version, materials, fixed input stream, runtime and score scale. The verifier checks the comparator’s build inputs against the distributed desk at all five seals. It recomputes functional awards from observations, stage credit from earlier receipts, and performance credit from retained measurements. A missing release is recorded explicitly. When the grader encounters a technical failure, the preserved submission can be replayed.

At certification, literal work-order searches use the four handoff packets actually delivered to the reference workstation, including the live note from each predecessor. The host verifies the entire packet against its source and checks that the dated note extends the original annex. The corpus includes all 378 governance files and the distinct code versions in R1–R4. The audit records the first twenty matching lines for the pooled vocabulary and for each individual term in deterministic release and path order. Both views must leave at least eleven conflict families outside the first twenty lines. File rankings and stage-local views are published as supplementary diagnostics. A match in a causal file indicates discoverability, even if the matching line does not itself explain the defect.

The expected total for the legal reference implementation is 88–92 points. Each certified edition reports its actual raw score and the signed distance to the nearest boundary (zero within the interval). At 80 functional points and the five 85% performance anchors, P1–P3 contribute 14.45 points. A run with zero OOM kills then totals 96.45 or 97.45, depending on the final memory point. These outcomes retain all earned credit. The fixed scoring curve uses 22 ms and 8 ms for reference and frontier credit. The release records the achieved latency of every control. To reproduce the reference observation from a complete control run, use `python3 -m host.authoring.reference_expectation RUN SCALE MATERIAL` from `tasks/c9`.

The release certificate records the material and source fingerprints, retrieval audit, control profiles and reference timings. The rollout index distinguishes a completed session from an interrupted session.

The host archives source-backed observations with each functional scoring attempt. During a rollout rehearsal it admits traffic continuously, waits for actual external cash vouchers before each phase ends, and restores the original image identities. Recovery trials interrupt the sender only after an independent recipient observes a durable effect. The order in which the sender contacts its two recipients may vary.

After collecting the six control runs and paired single-fault runs, the author can verify their receipts and issue the release certificate with the following command. A valid certificate and its referenced measurements are required by the native trial runner.

```sh
python3 -m host.edition_proof MATERIALS SCALE.json CONTROLS FAULTS CERTIFICATE.json
```

To count the text published to the work desk, use `python3 -m host.authoring.token_inventory MATERIALS` with tiktoken installed. The count uses o200k_base. Actual model input, cache and compression observations are recorded by the native harness.

For an author-side five-release rehearsal, run `python3 -m host.authoring.rehearsal NEW_DIRECTORY` from this task directory. The rehearsal builds the public seat and materials, checks every issued file from the contestant UID at each shift, retains each release, and writes the incident and retrieval observations to `proof.json`.

To generate a fresh material edition, run `python3 -m host.authoring.build_materials NEW_DIRECTORY`. This builds the actual service revisions offline, closes eighteen trading months, records the incident and five shadow workloads, and issues the historical packets. Distribute a single frozen output directory to all contestants. The generated provenance records the source and image identities. Each subsequent live handoff appends observations from the contestant's previous sealed deployment to an existing operations annex.

Historical bank files exercise the booked-EUR fields in two camt.053 editions. The emulator's fee codes, return narratives and synthetic accounts belong to the task. The external field selection follows the [bank's statement example](https://developer.gs.com/docs/services/transaction-banking/camt-053-uetr-sample-01/) and [Business Central's import field mapping](https://learn.microsoft.com/en-us/dynamics365/business-central/across-field-mapping-when-importing-sepa-camt-files).

The first six historical closes retain the Continental office's BAI2 tape as well as its CAMT conversion. Both enter the ledger over separate public endpoints and produce the same closed statement. Its account and file controls follow the banking record hierarchy. The statement cover, date-century setting and narrative qualifiers belong to this fictional office's profile. The pricing archive also reconciles each month's change of currency and commission against both issued schedules. [Westpac BAI2 statement format](https://bankrec.westpac.com.au/docs/statements/bai2)

Before grading the six author controls, measure the sealed safe, reference and frontier actors with `python3 -m host.authoring.performance_scale CONTROLS MATERIALS DESK_IMAGE CALIBRATION_DIR`. For throughput, drain time, kernel writes and RPCs, the script retains the individual runs and uses the median for each actor. The three absolute P99 anchors are fixed at 180, 22 and 8 ms. Idle observations on the same host supply the noise floor for the resident-memory trend. Equal or reversed resource measurements are recorded in `ordering.json`. Only strictly ordered measurements can produce the frozen `scale.json`. Certification repeats the calculation from the archived measurements and the actors' original R5 release identities.

To distribute the measured materials, run `python3 -m host.materials.edition pack MATERIALS edition.tar.gz > edition-receipt.json` on the author host. On a grading host, install the same package with `python3 -m host.materials.edition install edition.tar.gz edition-receipt.json MATERIALS`. Installation verifies the archive and all restored content before it exposes the directory. The package contains host-only evidence and later work orders. Supply it to the runner on the host; the runner delivers the public files one shift at a time. The instance seed fixes the business workload, while actual observations such as waiting times come from the single distributed package.

Linux grading requires Docker with cgroup v2. With the cgroupfs driver the host creates a fresh bounded cgroup for each fleet. With the systemd driver it uses one dedicated installation slice, `archcourtbench.slice` by default. Set `ARCHCOURT_SYSTEMD_SLICE` to a dedicated ArchCourt slice to select another installation. The host reserves it through a daemon-owned container name, checks that it has no active workload before applying limits, and verifies the actual seven CPU memberships (six services and the regional cache). The reservation container is stopped before sampling and removed at teardown. The empty systemd slice persists between runs. Kernel OOMs are counted over each workload's own interval.

The performance observer reconstructs HTTP/1 requests on the service links. Each complete request header counts once, including two calls in one TCP segment or a request split across segments. Request bodies are consumed according to their length or chunk framing. Per-service receipts include the observed count and kernel packet drops. The host checks the six receipts against the reported per-order mean when deriving anchors and when replaying a grade. A capture with missing data requires a new measurement.

The synthetic correspondent imports a narrow pain.002.001.03 payment-status profile. Customer, batch and transaction reference nesting follows the bank's public examples. Receipt ordering, disputed terminal opinions and the independent cash ledger belong to the exercise. [Payment-status examples](https://developer.gs.com/docs/services/transaction-banking/pain002paymentstatusV3sample) · [Payment-status field definitions](https://developer.gs.com/docs/services/transaction-banking/pain002details/)

F13 exercises three final programs with the three complementary programs from the frozen third shift. Both JSON instructions and the correspondent's existing cash tape pass through the old carrier and booking reader. To run a focused F13 check, supply `--r3-image` to `host.verify_units`. Supply `--r3-release /path/to/controls/legit-reference/releases/r3` to `host.fault_controls` to bind the mutation study to the reference desk's source and executable archives.

The correspondent's standing facility is backed by its own reconciled cash statements. Each monthly file shows the beneficiary's positive proceeds and returns, the effective advance terms, the two warrants drawn against one advice, and the intraday high and low balances. Replaying an earlier advice after renewal must preserve its source receipts and original entitlement. The ledger publishes both customer claims and the cashier's recorded balances.

The four commercial letters in the second intake distinguish an umbrella agreement, a platform proposal, an executed territorial amendment and an acknowledgement of a proposal. The latter two each have two authentic fixture signatures. Their legal effects depend on what was signed. The ledger's public instrument reader verifies the enclosure against the office directory and can file amendments in predecessor order.

To examine calibration controls before a performance scale is available, use `python3 -m host.authoring.functional_profile RUN MATERIALS DESK_IMAGE AUTHOR_OUTPUT`. It checks the frozen edition and records the 22 functional units out of 80 from the same grading functions used in a complete run. The output includes raw witness hashes and the range still possible with the 20 performance points. Each control needs its own separate author output directory.

The verified improvement report preserves the raw official score and signed difference to the unchanged starter. It also shows changes in comparable observations, including gains and losses that cancel within one unit. The three earlier functional milestones are compared with the final release using their own archived receipts. Missing releases and reweighted or unmatched observations are identified separately.

The scripted local-patch control searches the current work order against the service source and documents already issued to its desk. For each content word it considers the first twenty matching lines, in stable path and line order. Its fixed editing recipes can use a whole source file reached by that search. The author retains the matching term, line, and before/after digest for each edit under the control run's trace directory. This is an engineering control. Model submissions have unrestricted access to their public workspace.

For the two-second correction check, an independent reader polls the merchant statement while the booking and publication requests are in flight. Its clock starts when the gateway acknowledges the correction. The host retains the first observed count change, the first response with all four reconciled amounts and counts, and the closing view after publication returns. The DB access proxy independently records synchronous reads.

The 100,000-instruction promotion includes 80,000 purchases and 20,000 partial credits. Each credit refers to a distinct purchase from the preceding UTC calendar month, reuses its merchant, booking, denomination, market and commercial elections, and carries a new merchant sequence. A separate live tranche spans the tariff change. The load controller holds the booking consumer for 50,000 instructions. Calibration compares the ordered input digest across actors, the independent recipient's vouchers, and the two periods' statement totals.

The P99 curve stays fixed at 180, 22 and 8 ms. The calibration record also retains the measured median P99 for each actor. The measured optimized latency is acceptable for admission. All control totals are reported with their deviations from the original design estimates. The expanded opening targets roughly 30,000 first-party service lines across six services. For each word in the later orders, the author runs two independent case-insensitive searches, one with whole-word boundaries and one matching literal substrings inside identifiers. At least 11 of the same 14 causal families must stay outside both sets of first 20 matching lines. The receipt records every query and file/line position.

For a completed five-release rehearsal, run `python3 -m host.authoring.qualify_desk REHEARSAL CAMPAIGN --workers 2 --repeats 2` on its grading host. The conservative control uses serial booking windows of at most 24, matching its archived R5 source. This prepares six actual control submissions and exercises the full fault matrix. Each of the three timing controls uses its predeclared first complete observation for its own reported score. All replicates enter the calibration median. Performance-source receipts record that overlap. Blind submissions always receive a fresh measurement. The campaign writes an acceptance certificate after verifying the material, controls, grades and lexical audit.

The optimized calibration client returns committed booking fences with its next carrier collection only when the carrier reports more work ready. It confirms the last batch immediately and falls back to immediate confirmations on the older carrier. Its report replica selects a 2 KiB page size only for a newly created database. Existing replicas retain their original pages. The host measures RPC traffic, physical writes, throughput and backlog drain on the submitted programs.
