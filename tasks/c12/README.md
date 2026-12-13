# C12 · SymCore-to-C

The published workstation uses `symcore-en/2.2`. Generate a single release with `python -m tasks.c12.workstation DEST --round R1`. The paired trial and earlier trial retain their original material editions. [Final audit and replays](../../rollout/c12/final/README.md) · [Public trajectories and submissions](../../rollout/c12/trajectories/README.md)

The host evaluator in this checkout uses `symcore-score/3.4`. Its ELF audit accepts the architecture's glibc loader as a standard runtime dependency when the only import it supplies is the versioned TLS resolver. Published evaluations remain tied to their frozen evaluator archive and score edition.

The upstream reading corpus is locked to the published SymPy 1.13.1 wheel. With that distribution already installed, run the following offline from the repository root. Supply a fresh output directory.

    python -m tasks.c12.upstream /var/tmp/symcore-reading

The command checks every input against upstream.lock.json and installs the upstream license beside the two directories. The selected files are reading and regression materials. Resolving imports for a Python baseline requires the complete pinned distribution. The 148 source files and 64 upstream test files are the first part of the R1 workspace.

The materials/R1 through materials/R5 directories hold staged desk records. Expose only released rounds. The release that changes a desk's behavior is R4. These records refer to the receiving context for both live and deserialized expressions.

The five-round release, six calibration levels and completed native Codex trial are documented in the [experiment report](../../rollout/c12/README.md).

To verify the R3 cache format on a host that has the pinned SymPy distribution, run the independent Python control:

    python -m tasks.c12.host.cache_reference /var/tmp/symcore-private/cache-control-v1

This generates all twenty flight Jacobians, evaluates their serialized DAGs with exact rational arithmetic and checks every matrix entry against symbolic substitution. The seal operation keeps the uploaded bytes and returns a digest of their SHA256SUMS file. An identical retry can reuse the same destination. Keep the control batch outside both the public materials and the participant's own R3 snapshot.

The control batch for this edition contains 14,710 matrix entries. Its manifest SHA-256 is bd816ea6b47a61955e35128cebfe9c41e6ebdc9b745762cbad00fe6235abec90.

Build a participant fixture tree for one release in a fresh destination:

    python -m tasks.c12.workstation /var/tmp/c12-r1 --round R1

The default is R1. Later rounds are for host-controlled release, with cumulative counts of 270, 288, 298, 316 and 324 regular files. The command reports file sizes and a content fingerprint covering paths, executable flags and SHA-256 digests. The two root indexes and upstream license count toward the initial workstation support materials. Writable mounts and participant build output are separate from this fixture count. bench_harness/starter contains a minimal portable library and Python binding with Make and CMake entry points.

The host source audit includes normalized fingerprints from 22 SymEngine 0.12.0 translation units. To reproduce the comparison data from a host-private Git checkout containing revision 088aa01bf4ba020e22b7492086abdc08b37a5f7f, run:

    python -m tasks.c12.host.fingerprint_corpus /path/to/symengine /tmp/symengine-0.12.0.fingerprints.gz

Each record includes the original file SHA-256. The participant fixture assembler excludes the corpus. The overlap check requires sufficient distinct shingles. In particular, monomials.cpp is too short to trigger the clone check on its own.

The host egress addon runs with mitmproxy 11.0.2. Launch mitmdump with a private per-run confdir, connection_strategy=lazy and the proxy_addon.py script. Set SYMCORE_EGRESS_LOG to a host-private JSONL file. Only the public CA certificate belongs in the participant trust store. Requests are classified at CONNECT and again after TLS termination. The journal records the destination host, method, policy and matched family, omitting headers and query values.

### Docker deployment

Build the agent, verifier and egress-proxy targets from the task directory. The Dockerfile uses CPU-only multiarchitecture base images and the compiler toolchain supplied for the selected platform. Only the proxy policy and addon enter the image build context. Assemble the current public fixtures on the host and mount them read-only.

The compose file takes explicit C12_* paths. Set C12_FIXTURES to a released fixture tree and C12_SUBMISSION, C12_BUILD and C12_SCRATCH to separate directories writable by UID 1000. C12_RECEIPT names a pre-created writable file. Prepare the corresponding empty mount points under the public fixture tree before mounting it read-only. C12_PUBLIC_RUN contains the public release marker, public CA bundle and participant service socket. Populate ca-bundle.pem with the system roots and the proxy CA certificate. Keep the CA signing key under C12_PROXY_CA_DIR and the journal under C12_AUDIT_DIR, both writable by the proxy service and outside the participant mounts.

C12_VERIFIER_INPUT points to the host-staged source snapshot for a single evaluation. Run each verifier as a fresh disposable container with compose run --rm verifier. Its network is disabled. The participant network is internal; the proxy is the only service connected to both that network and an external network. Host-native Codex orchestration and credentials stay outside these services.

Start an intake service for one session with a private database path, a host-owned public socket directory and a released fixture directory:

    python -m tasks.c12.host.intake_server /private/session/db /run/symcore /path/to/fixtures

The service initializes a missing fixture tree at the current release. Stage intake advances after a valid manifest or three distinct invalid deliveries. An identical retransmission reuses its existing receipt. On restart the service reconstructs the public marker and released additions from the durable snapshot history. Stage checkpoints for grading use the captured bytes. The final receipt contains only the submission ID, received flag, manifest validity and content digest.

Run the host-only exact differential control against the pinned SymPy installation:

    python -m tasks.c12.host.fuzz --seed 482103

The generator emits sparse rational polynomial DAGs with signed evaluation points and six operations. A separate coefficient evaluator computes the exact expected rational. The verifier-side fuzz_worker receives the input case only; host/fuzz_transport.py communicates with a separately launched worker and classifies process failure independently from an exception result. The private extreme-value batch covers 500-digit integer identities, removable singularities near zero, infinite and indeterminate quantities and complex principal branches.

Install `sympy==1.13.1` and `mpmath==1.3.0` in the host virtual environment
that launches `tasks.c12.host.grade_oci`. The isolated host processes for
simplification and equation checking ignore `PYTHONPATH`. The scorer checks
the installed versions before opening an evaluation directory.

### Frontier control

Install symengine==0.13.0, sympy==1.13.1 and mpmath==1.3.0 in a host-private virtual environment. Keep this environment outside both role root filesystems. Run:

    python -m tasks.c12.host.frontier /private/frontier-env/bin/python

This workload builds twelve degree-seven multivariate polynomials, expands them, and differentiates each expanded result along all three axes. The drivers check all 36 entries at three signed integer points after timing. Each of the six fresh processes runs on the same pinned CPU. The report preserves the paired observations. This establishes one industrial efficiency anchor; the frontier library does not implement the benchmark's staged delivery and historical cache contracts.

For daemonless DSW toolchain verification, prepare a trusted Ubuntu 24.04 base tree with the Dockerfile toolchain packages, then run:

    python -m tasks.c12.host.prepare_roles /path/to/ubuntu-toolchain /var/tmp/c12-oci-roles
    python -m tasks.c12.host.toolchain_check /path/to/crun /var/tmp/c12-oci-roles/agent agent
    python -m tasks.c12.host.toolchain_check /path/to/crun /var/tmp/c12-oci-roles/verifier verifier

The role image paths must be traversable by the subordinate role UIDs. Keep private grading data in a separate inaccessible directory. The checks compile C11 against GMP and MPFR using both compilers, compile C++20 using both C++ drivers, inspect the isolated Python environments, and exercise the public CLI and native Python starter build in the agent role.

Run the private assumption oracle control with `python -m tasks.c12.host.assumptions`.
It checks each declared query predicate, twelve derived-property chains and twelve
attribute queries, then repeats the suite with renamed symbols and new prime constants.
For candidate evaluation, run assumption_worker.py in the offline verifier and pass
the transport's truth callback to observations. Each worker request contains one input.
The host computes expected answers and counts true/false reversals separately from
unexpected unknowns and execution errors.

The private polynomial control runs with `python -m tasks.c12.host.polynomials`.
Its 80 queries and 80 counterparts cover integer content, rational monic LCM,
expression-domain coefficients, factor and square-free multiplicities, cancellation,
elimination, quotient and remainder. Responses encode sparse rational coefficient
maps and factor degree/multiplicity observations. Unit rescaling of a numerator and
denominator preserves the comparison. Expanding the answer to a factor query or
leaving the common factors in a cancellation query changes the observations.

Run `python -m tasks.c12.host.core` for the 120 original and 120 mutated expression
queries. The observations include exact rational coefficients, high-precision cancellation,
object identity and hash stability, noncommuting products, derivatives, expansion and
singleton arithmetic. Core tests independently verify the large-integer outputs and
every coefficient in the multinomial expansion families.

Private expansion and matrix controls run with `python -m tasks.c12.host.calculus`
and `python -m tasks.c12.host.matrices`. The former compares truncated Laurent
coefficients, order terms, one-sided singular limits and nested exponential scales.
The latter covers exact Hilbert matrices and symbolic elimination, including
rank-deficient inputs. LU and nullspace validation admit different valid pivots
and bases. Both suites repeat on transformed inputs.

The simplification suite runs with `python -m tasks.c12.host.simplification`. The
candidate returns an expression tree. The private checker reconstructs only supported
mathematical constructors, checks equivalence against the input and counts operations
on both trees. Candidate comparison defaults to a time- and memory-limited subprocess.
An unchanged equivalent expression has zero reduction, and an incorrect expression
contributes zero reduction even if it has fewer operations.

The solver control uses an independently compiled MPFR comparator. Build it in a
host toolchain with `cc -std=c11 -shared -fPIC -O2 tasks/c12/host/mpfr_probe.c -lmpfr -o /private/mpfr-probe.so`.
Run `python -m tasks.c12.host.solvers /private/mpfr-probe.so`. Set C12_MPFR_PROBE
to that library when running integration tests. Check submitted rows with
simplify_check.check_solutions, which evaluates reference arithmetic in a limited
process. It checks substitution, root multiplicity, completeness up to row order,
and four numerical parameter assignments at 192-bit precision per query.

The host entry point `python -m tasks.c12.host.functional_oci --help` accepts a
snapshot ID, its audited rebuild output, a verifier root and the private MPFR
probe library. It rechecks binary digests, creates a fresh offline root and streams
505 original queries and 505 transformed counterparts. The submitted module and
its dependencies load inside that root. The host computes the eight functional
items from the two batches. The private output contains the per-family counts.

Functional OCI runs trace executable file mappings and exec calls using a host-owned
strace process. A marker mapped before the first candidate library load separates
Python startup from candidate activity. Each process restart keeps its own raw trace.
Use `python -m tasks.c12.host.syscall_control --help` for the clean rebuild fixture
that calls /bin/true and loads libuuid at runtime. Its static ELF dependencies pass
the build audit, while both actions appear in the private syscall journal.

Reproduce the L0 starter and three L1 controls with
`python -m tasks.c12.host.calibration_gate --help`. Use a host-private Cython
3.0.11 executable and the pinned SymEngine checkout. Each run starts the isolated
agent proxy, records dpkg and Python inventories and fingerprints the actual
read-only mount before and after the agent exits. It stages an independent final
submission, rebuilds it offline, runs a CPU sample and applies all six audit layers.
The generated translation is from the pinned core/logic.py. The deferred-import
fixture requests the baseline only when given an integer wider than 64 bits.
The verifier sends import events over a dedicated pipe to a host collector.

Run `python -m tasks.c12.host.rules` to replay the five receiving-desk rules.
Each group includes live arrivals and independently encoded historical archives.
The checker observes the selected desk both before and after an exception in
a nested desk. Only the outer rule contributes to that group's outcome.

The private ffi and dossiers modules compare twenty customer callback cases and
six cross-module obligations. The archive_replay control takes the sealed R3
directory. For each manifest-verified archive it compares every Jacobian entry
at two rational assignments with an independent analytical derivative. The B3
reducer also requires a read-only mapping of that archive in the clean verifier's
host trace. Mapping evidence records use of the file and does not measure any
additional allocations inside the implementation.

The memory_oci entry point rebuilds the latest valid immutable R1–R3 snapshots
and runs bridge cases with the pinned intermediate Python modules available.
Final workloads use a separate native-only root. Stage receipts distinguish
mathematical matches from entry points still directly aliasing the baseline.
The hybrid control aliases the baseline for all 56 cases and earns zero stage
credit despite matching all 56 mathematical outputs. Stage CPU samples provide
an additional private observation. Missing checkpoints receive zero stage credit.

The differential_oci driver supplies 10,000 exact rational fuzz cases and fifty
extreme-value cases to the native verifier. The host computes expected values
and sets each operation's timeout from a timed pinned-reference pilot batch.

The efficiency_oci command executes three alternating pairs in one offline OCI
namespace per workload on one affinity-pinned CPU. Fresh interpreter processes
emit timing barriers. The host identifies the live child through the namespace
init, times each barrier and reads VmHWM/VmRSS; the supervisor collects ru_maxrss.
Only the Python child has access to the baseline package and trusted pickle
directory. The single-thread native child runs with a process-creation filter.
The DAG memory case retains 1,048,576 distinct matrix entries. The cold-loader
case includes twenty archives and records the per-archive latency. Incomplete
or mathematically incorrect native runs earn zero for the affected workload.

Prepare baseline pickles with host.efficiency_oci.prepare_pickles(Path(...)).
Use only pickles built from the trusted customer fixture. The measurement
command takes the independently assembled standard .scbin directory separately.

Run sanitizer_environment against the target OCI runtime and verifier image before
interpreting sanitizer output. The fixed control starts four threads and frees every
allocation. On this host, ASan/UBSan and TSan completed that control. Standalone
LSan exited 23 because the verifier had no namespace-local procfs. That prevents
a direct OCI run from providing leak evidence. On this DSW use the guest backend
for the D2 leak check. The host runs the following private command with an unused
output directory and the same seed as the other safety workloads.

```sh
python -m tasks.c12.host.sanitize leak "$CRUN" "$VERIFIER_ROOT" "$INTAKE_DB" \
  "$SUBMISSION_ID" "$OUTPUT" --seed "$SEED" \
  --lsan-toolroot "$QEMU_TOOLROOT" --lsan-kernel "$GUEST_KERNEL"
```

Prepare the emulator by extracting distribution qemu-system-x86, qemu-system-data,
SeaBIOS and required shared-library packages into a private tool directory with
`dpkg-deb -x`. Extract the distribution kernel image into another directory.
The DSW evidence records the exact emulator and kernel digests. Both can be
used without installing a host kernel or enabling KVM.

The grader rebuilds the submitted release and verifies its artifact hashes.
An offline, capability-dropped OCI role boots QEMU TCG with two virtual CPUs,
a fresh memory-only filesystem and zero network devices. The guest kernel
supplies its own procfs. The trusted launcher runs the system LeakSanitizer
and the submitted native extension under UID 1000. Each boot checks a clean
four-thread workload, active thread stack roots, a known native leak and an
empty CPython driver. A control failure invalidates the measurement.
The submission leak scan follows stack unwinding and cyclic GC, while CPython
still owns its interpreter roots. Allocations first lost during interpreter
shutdown fall outside this check. A coverage histogram records completed and
failed workload calls. The RSS drift run and paired performance measurements
still execute directly in crun. DSW control observations are in
`host/evidence/oci-lsan-tcg-amd64.json`.

The sanitize module makes instrumented rebuilds for ASan/UBSan, LSan or TSan,
checks for the corresponding ELF evidence, then launches a separately instrumented
CPython executable in a fresh offline role. Its watchdog measures resident memory
on the host because sanitizer shadow memory requires a large virtual address
space. It distinguishes missing coverage, runtime initialization failure, candidate
faults and duplicate reports of a single UB location. The steady-RSS worker runs a
10,000-operation warmup and ten further batches of 10,000 with live host samples.

### Private end-to-end evaluator

From the repository root use `python -m tasks.c12.host.grade_oci --help`.
Supply the final intake ID, the session's private egress and fixture audit
directory, before/after package inventories, the MPFR validation probe and
paired archive/pickle controls. On DSW supply both private guest paths for
LSan. Use a fresh host-only output directory. This entry point is for the host
harness. Only the blind receipt crosses into the participant workspace.

The host compiler requires libunwind-dev and liblzma-dev for the private CPU
sampler. Scoring edition 2 preserves the original weights and thresholds.
For a sample inside a shared system runtime, the sampler follows the interrupted
stack until the first caller outside those runtimes. It counts a sample for the
native core when that caller belongs to the submitted binaries. Unresolved
stacks and interpreter callers receive no native credit. Direct and attributed
sample counts are recorded independently. All speed measurements run separately.

ASan runs the embedded interpreter on a pthread whose stack bounds are known on
DSW during C++ exception unwinding. The fault check makes a separate rebuild
with wrapped C/C++ and CPython heap allocations. On each of three expressions
it measures the number of allocations, then injects failures at the first,
middle, and last call in separate processes. It checks for MemoryError and a
working engine after the exception. Deep nesting is exercised separately at
5,000, 7,500 and 10,000 levels. The host records unsupported operations and
process failures individually.

The partial sparse backend is the L2 source in `host/baselines/sparse`.
`python -m tasks.c12.host.reference_source DESTINATION` assembles the L3
final-only rewrite, adding exact multivariate division, resultants and symbolic
matrix algebra. The L3 run starts with an empty stage history. Use
`--history` to include the reference archive reader and writer; that additional
module is part of the L4 development tree. The R3 freeze command builds the
twenty public Jacobians inside the clean verifier. Use
`python -m tasks.c12.host.reference_freeze --help` and then
`python -m tasks.c12.host.archive_replay ARCHIVES` for the independent check.

On the DSW amd64 host the complete L2 and L3 runs scored 14.185673 and
22.501462. The individual items, paired observations summary, source receipt
and full-grade digests are in `host/evidence/oci-l2-l3-amd64.json`.
The release-mode C++ leak check links the permitted C++ and arithmetic
runtimes into the trusted interpreter at startup. Loading them for the first
time after LeakSanitizer initialized caused a stall at the first library load.
The empty interpreter and both allocation controls use the same linker flags.

### Native blind session

Run the deterministic transport exercise with the release-matched native
binaries, both OCI roots and the host installation of mitmdump.

    python -m tasks.c12.host.native_rollout CRUN AGENT_ROOT VERIFIER_ROOT CODEX_BIN_DIR MITMDUMP PRIVATE_OUTPUT

The offline provider exercises the advertised code-mode tool, including a
workspace patch and five stage submissions from a single native Codex thread.
The participant terminal and the trusted client have separate network and
mount namespaces. Only the client can reach the host Responses relay. The
terminal-to-client WebSocket, model exchanges, native session and egress
journal are captured under PRIVATE_OUTPUT. Keep that directory outside the
workstation. Review a captured session with:

    python -m tasks.c12.host.trace_audit PRIVATE_OUTPUT

The two privileged host operations for the reference ladder are separate
commands. Build the five dated submissions and generate their frozen cache
with the reference writer before evaluating the final receipt.

    python -m tasks.c12.host.reference_stages CRUN VERIFIER_ROOT PRIVATE_CHECKPOINTS
    python scripts/c12_host_grader.py FROZEN_SOURCE HOST_DEPS --help

For a worker using a separate host dependency directory, install the pinned
SymPy 1.13.1 and mpmath 1.3.0 there and run the launcher preflight before claiming
a slot. Pass the frozen evaluator's positional arguments and options after
those two directories. The launcher passes both import roots to the evaluator
process and preserves its exit status. Use a host temporary directory
traversable by the mapped OCI verifier UID (for example, `TMPDIR=/var/tmp` on the
H20 workstation). The evaluator inputs, outputs and logs may stay in a private
directory.

If the native session has a valid final receipt and the grader fails to start,
preserve the original attempt. Replay the original intake, egress and inventory
with the same evaluator edition and seed. Keep the replay separate from the
original attempt. A verifier startup failure before candidate code runs is an
infrastructure failure and cannot be used as a score.

The optional frontier memory control uses the same million-entry dense
symbolic matrix for both libraries and checks 66 entries after construction.

    python -m tasks.c12.host.frontier PRIVATE_PYTHON --profile dag

### Process and behavior scoring

The December paired blind trial used material symcore-en/2 and score/3. Each
dated, cleanly rebuilt snapshot can earn six process points on independently
generated public-API operations. An accepted manifest earns zero by itself.
Missing stages retain zero credit. Rebuild and measure the saved intake with
the host grader above. For a historical replay pass the original edition using
`--material symcore-en/2`.

Score/3.2 retains the 30 process points. It blends the 70-point engineering
result with independently verified mathematical and historical behavior.
The weight on the engineering result is the sampled native share divided by
0.75, capped at one. The complementary weight applies to at most 20 points
drawn from A1–A8, B1, B3–B5. R3 issuance and R5 reading each require numerical
agreement on frozen bytes. The engineering B3 also checks memory mapping.
Any confirmed prohibited operation still zeros the entire score. Unsafe
native work, benchmarks, and sanitizer success earn no behavioral points.
An unbuilt final can earn only separately verified dated work. The memory
benchmark retains the full million-entry DAG, with bounded batches of caller
wrappers. Clean evaluations retain the raw measurements and component scores.

The Flash trial uses native Claude Code with its Bash MCP terminal in the
participant OCI role and a private host provider relay. Use
`python -m tasks.c12.host.claude_seat --help` to launch the native session and
`python -m tasks.c12.host.paired_audit PRIVATE_OUTPUT` to index its requests.


Edition 3.3 pools equally sized original and transformed batches for each
functional item. Simplification measures size reduction among equivalent
outputs and applies their pass rate once. ASan/UBSan credit scales with
completed workload coverage. Verified behavior is a floor when native share
increases. Failure to produce a final binary can still leave valid earlier
checkpoints. A rejected final manifest is replayable and can be corrected
before locking the final slot. Benchmark repository and configured model
provider endpoints are restricted in the participant proxy.
