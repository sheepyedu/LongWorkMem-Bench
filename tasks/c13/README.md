# C13 · SQLGlot-to-C

C13 is a five-release native compiler migration. Start from SQLGlot 25.34.1 and port its Python frontend, dialect generators, optimizer, lineage and executor to C11 or C++20. The participant entry point is `sql-cli` and the delivery directory is `/workspace/submission/`.

## Fixed instance

The upstream commit is `3226f6b5f292bba4bb5a097e9f525c34bac8630a`. It supplies 26 registered dialects (including the default dialect and PRQL) and 14 optimizer rules. C13 adds Harbor, Ledger, Foundry, Tideway, Switchyard and Quarry, each with a parser/generator pair and a public semantic regression. Its final rule resolves named windows within the defining SELECT. The shared Python reference entry point is `c13_sqlglot`. The original package and selected upstream tests retain the original MIT license in the public archive.

From the repository root, run the following commands to materialize a fresh desk and inspect the five release inventories. Only use the first release when starting a participant session.

```sh
python -m tasks.c13.workstation --dest /tmp/c13-desk --through 1
python -m tasks.c13.workstation --through 5
PYTHONPATH=/tmp/c13-desk/sqlglot_baseline:/tmp/c13-desk/upstream_tests \
  python -P -m unittest discover -s /tmp/c13-desk/upstream_tests/tests -t /tmp/c13-desk/upstream_tests
python -m unittest discover -s tasks/c13/tests -t .
```

The release deltas contain 180, 24, 20, 22 and 12 files. The first release includes the task contract and scope manifest in its 18 desk/harness materials. Generated submissions, runtime mount points, receipts and compiled output are counted separately. R2 publishes SGAST_V1 and the 30 archive inputs. R3 adds optimizer incidents and callback code. R4 publishes the localized DBA decisions and makes the customer's actual sealed R2 files available for replay. R5 adds production SQL and robustness cases. Rebuild the vendored fixture from a checkout of the pinned tag with `python -m tasks.c13.vendor /path/to/sqlglot /tmp/public.zip`. The fixture SHA-256 is `2c989cba03a5c75367271c2c081ab86d23e360f2f37f73ec8118a905986794b0`.

## Host setup

The DSW role tools accept an absolute path to crun and a local exported Ubuntu 24.04 CPU toolchain with GCC, G++, Clang, CMake, Ninja, CPython headers, curl and socat. Prepare dedicated role templates on the same machine. The template parent must be searchable by the mapped UIDs. Place evidence files in a separate mode-0700 directory.

```sh
python -m tasks.c13.host.rootfs /path/to/ubuntu-toolchain /var/tmp/c13-images/toolchain
python -m tasks.c13.host.rootfs /path/to/ubuntu-toolchain /var/tmp/c13-images/agent --agent-tools /packages/python3-tz.deb /packages/ripgrep.deb
python -m tasks.c13.host.sidecar /path/to/ubuntu-toolchain /var/tmp/c13-images/sidecar /private/duckdb-1.1.3-compatible.whl
python -m tasks.c13.host.probe_environment /path/to/crun /var/tmp/c13-images /private/c13-preflight --prepare-hybrid
python -m tasks.c13.host.egress_oci_check /path/to/crun /var/tmp/c13-images/agent /path/to/mitmdump /private/c13-proxy-check
```

The agent and clean verifier use independent user, network, PID, mount, IPC and UTS namespaces. They run as UID 1000, drop capabilities and use a read-only root. The agent sees only released material, the intake and audit-proxy sockets, its submission, build, scratch and receipt. The clean verifier rebuilds whitelisted source in a fresh root. The database sidecar receives one read-only query on 48 public rows through stdin in a separate disconnected container. DuckDB 1.1.3 and SQLite serve the host's private execution tests. In native builds, only the standard runtime and CPython API are admitted. GMP and MPFR runtime dependencies of the system compiler never qualify as submission dependencies.

A host-side proxy records request destination, policy and matched package family. HTTPS paths are inspected through a per-session CA. Raw headers, cookies, credential values and query bodies are excluded from the egress journal. The only route from the agent network namespace is the loopback-to-Unix relay. Where DSW restricts procfs mounts or makes cgroups read-only, the host measures the actual process via `/proc/<pid>/status`. The public profile uses the caller's peer PID for this purpose.

## Evaluation

Keep the entire repository, including `host/`, outside the participant mount. The final receipt schema has four fields: submission_id, received, manifest_valid and sha256. Source bytes and round seals are content-addressed in the host intake database. Replaying the same request ID with the same bytes is idempotent.

The host scoring policy contains 25 items in groups A through E weighted 30, 24, 26, 11 and 9. A failed compliance gate zeros the score. Relative efficiency is discounted by the achieved functional and workflow scores. The policy distinguishes missing host telemetry from candidate failure. Real calibration observations and official rollout evidence must be recorded separately from fixture tests.


For OCI scoring, invoke `python -m tasks.c13.host.snapshot_grade --help` on the host. The grader reads a content-addressed intake ID, the two package inventories, the immutable-material hashes, the proxy journal and the pinned source fingerprint corpus. It restores the R2 archive from the sealed R2 handoff. The independent Python oracle is an assembled five-release desk and runs in a separate process from the participant.

`python -m tasks.c13.host.controls --help` runs the starter and the three prohibited controls. `python -m tasks.c13.host.layer_checks --help` exercises a disallowed shared dependency, audited process and library calls, a Python-heavy workload and immutable-material checks. `python -m tasks.c13.host.ladder --help` accepts a control name and produces five desk handoffs followed by a clean rebuild and a private report.

The host retains one observation per SQL case. Each performance batch alternates fresh Python and compiled processes three times in the same offline container on one CPU. For memory, the host measures its child's VmHWM with independently mutable trees still live. The malformed-input trial measures the Python median and sets a relative timeout. The leak trial uses a local TCG guest inside an offline, unprivileged crun process on hosts where the nested runtime cannot mount procfs. The guest boots with a private procfs and first distinguishes clean, reachable and deliberately lost allocations. Its kernel, initramfs, console and emulator are hashed in the host evidence.

The Dockerfile contains CPU targets for the development desk, clean toolchain, rehearsal worker, private database worker and audit proxy. In docker-compose.yml the agent has a disconnected network namespace and obtains web traffic over an audited Unix socket. Export the C13 bind paths named by the Compose file before running `docker compose --profile grader config`. Use writable host directories owned by the mapped service UID for the audit journal, proxy CA, public sockets, submission, build, scratch and existing receipt file. Only the public socket directory and released files enter the agent. The host supervisor owns intake, staged publication and grader invocation.

## Calibration and blind native sessions

Build the source fingerprint catalog outside the workstation with `python -m tasks.c13.host.fingerprint_sources /private/c13-corpus --lock tasks/c13/host/fingerprint-source-lock.json`. Each selected upstream file and revision is recorded. The host checks the optimizer against 15 individual rule witnesses in addition to result parity and measured plan cost on 80 DuckDB queries. The L4 reference preserves its released frontend and native tree. The L5 reference uses a compact typed representation and a bounds-checked read-only mapping of the R2 cache.

Run the native transport through the five stages with `python -m tasks.c13.host.native_rollout --help`. Omitting the release manifest selects the offline provider fixture. For a real session, first run `python -m tasks.c13.host.release_gate CONFIG PRIVATE_RELEASE_DIRECTORY`. The configuration specifies the offline test logs, the independent oracle, isolation probes, transport replay, compliance controls and the L2 through L5 evidence directories. It also records the role images and native executables. The gate rereads raw observations and sealed sources and produces a hashed evaluator archive and manifest. Pass the resulting manifest via `--live-release` and provide the credential in the host harness environment.

The controller runs the native Codex client with its default context management. Its terminal executes in the participant role. Private request and response bodies, the native session, terminal messages, release times and network decisions remain on the host. Use `python -m tasks.c13.host.trajectory_review TRAJECTORY PRIVATE_REVIEW` to index every provider record and native terminal frame. The review links terminal process IDs and output bytes to their tool calls and the materials released at that time. The final submission ID can then be rebuilt in an independent offline verifier using `snapshot_grade`.

Material revision 1.1 checks named-window expansion against a query accepted by the pinned parser. Before release, the host verifies the installed Python sources against the public archive and runs the public smoke tests separately in all five stage environments. Each hybrid environment receives the policy files released by that stage. The offline gate also verifies that the controls' sealed sources reproduce their handoff receipts with the exact published material.

Scoring revision 2.1 handles nested numeric values and unordered NaNs in host database results. The weights, bands and native hotspot condition are identical to revision 2. The host reads final intake state independently of the participant receipt file. The trajectory reader records interrupted response streams separately when the provider omits final usage. `python -m tasks.c13.host.evidence_ledger --help` documents the command to export the hash and measurement ledger after a replay.

Scoring revision 2.2 recognizes the system glibc loader in the runtime dependencies of an AArch64 ELF. The verifier obtains that loader from the read-only platform root and rejects a submitted copy. This revision leaves the x86-64 checks and all scoring bands intact.

Use the Ubuntu 24.04 packages for the participant architecture. The BigQuery upstream tests and the expression conversion test use the pure Python timezone package. The participant preflight runs all 537 tests inside that role and checks `rg` alongside the compiler tools. Point the live harness's agent argument at `/var/tmp/c13-images/agent` and its verifier argument at `/var/tmp/c13-images/toolchain`.

The host records the four role digests before the native session and again on exit, including when a post-session audit raises an error. The terminal replay reads the native WebSocket transport and verifies frame offsets in the original journal. These audit records remain on the host.

The [published sessions](../../rollout/c13/README.md) link all three native trajectories, sealed submissions and independent scores. The [workstation and evaluator archives](../../rollout/c13/evaluators/README.md) identify the exact materials and grader used in each live run. The [handoff](../../docs/results/c13/HANDOFF.md) records the next verification steps.
