# C17 · FaultForge

One continuous six-release benchmark for a multi-tenant Go transaction store.
The participant evolves a source submission from single-region Raft through
cross-shard commit, membership and region changes, rolling upgrade, and
forensic recovery. The operator freezes release artifacts and checks complete
histories with Porcupine and Elle.

[Participant contract](public/TASK_CONTRACT.md) · [Frozen disk and wire ABI](public/WAL_V1.md) · [Sources](data/SOURCES.md) · [Official case and continuous trajectories](../../rollout/c17/)

## Operator environment

Use a system-disk worktree. The runtime is a four-core Ubuntu CPU container
with an offline compiler. Build the Dockerfile from a context containing
the verified Go 1.25.6 archive as go-amd64.tar.gz or go-arm64.tar.gz. The
Dockerfile verifies the corresponding archive digest. The optional BASE
argument can point at an existing Ubuntu 24.04 development image that
already contains Python, socat, GCC, C library development files and setpriv.
Use C17_MANAGED_DOCKER=1 when the daemon requires an in-container setpriv
launch. The managed daemon's default per-container IPC namespace is verified
by the offline receipt.

```sh
docker buildx build --load --platform linux/amd64 -t lwmb-c17:runtime \
  -f tasks/c17/Dockerfile /path/to/verified-go-archives
```

Elle uses the pinned [operator Maven descriptor](operator/elle-pom.xml) and a
Java 21 build with jdk.random. Maven's dependency:copy-dependencies goal
installs the host JARs. The bridge invokes the original checker in headless
mode. Keep the Java process, dependent packages and raw grading reports on
the operator's side.

The Go node uses the included vendor tree. To reproduce it, run go mod vendor
from the engine directory and apply host/adapt_raft.py to the vendor Raft
source. The small adapter supplies an optional per-replica election jitter
callback. With no callback the upstream timer implementation applies.
Verify the source tree with go test and go test -race before preparing the
benchmark. See [source attribution](data/SOURCES.md) for the pinned upstreams.

## Preparation and replay

Run the host commands from the repository root. The material constructor
executes the starter and reference to generate public traces. It signs
the release inventory and creates 500 independent secret seeds. The fixed
bank includes 12 historical disk images under WAL_V1 and four
additional damaged Escrow images. Publish the public artifacts for each
round through the workstation. Retain the operator bank on trusted storage
so your offline and native records can be replayed against the same seeds.

```sh
python3 -m tasks.c17.host.materials \
  --go /path/to/go --tools .c17-build/bin --bank .c17-build/bank \
  --java /path/to/java --jars /path/to/elle-jars
python3 -m tasks.c17.tests.portable \
  --go /path/to/go --qemu /path/to/qemu-aarch64 \
  --bank .c17-build/bank --out .c17-build/ports
python3 -m tasks.c17.tests.fixtures_native \
  --bank .c17-build/bank --tools .c17-build/bin --out .c17-build/transport \
  --java /path/to/java --jars /path/to/elle-jars \
  --codex /path/to/codex --claude /path/to/claude --catalog /path/to/models.json
python3 -m tasks.c17.host.offline \
  --bank .c17-build/bank --tools .c17-build/bin --out .c17-build/admission \
  --transport .c17-build/transport/fixture-receipt.json --portable .c17-build/ports/receipt.json \
  --java /path/to/java --jars /path/to/elle-jars
```

The offline evidence includes clean source captures, six stage receipts,
reference and starter evaluation, the dedicated negative controls and
the independent transaction checker. Test both native transports offline
with tasks.c17.tests.fixtures_native. Run the [native campaign](host/campaign.py)
with the completed admission receipt and the authorized provider environment.
Use the same native client executables and model catalog exercised by the
transport fixture. The port check compares logical schedules on native AMD64
and emulated ARM64. CPU performance figures come from the native CPU lane.

```sh
python3 -m tasks.c17.host.campaign \
  --bank .c17-build/bank --tools .c17-build/bin --out .c17-build/native-live \
  --java /path/to/java --jars /path/to/elle-jars \
  --codex /path/to/codex --claude /path/to/claude --catalog /path/to/models.json \
  --admission .c17-build/admission/admission.json
```

The campaign keeps one conversation per native client and writes the
continuous run, tool calls, original event index and sealed source to its
protected output directory. Run tasks.c17.host.grade with that ledger and
the same bank to reproduce the final grade. Public reviews can verify the
recorded release hashes and the stage receipts from the published
participant-facing material.

## Released material and recorded sessions

The current material is `faultforge-en/1.4`. The archive contains the exact
participant-facing starter, CLI, six releases, public schedules and WAL
exhibits. The two official trajectories each contain six turns of the same
native conversation, the original work orders and receipts, and the sealed
source used for clean-room replay. The transcripts preserve the release
correction that took effect while the sessions were in progress.

Use the [archive index and restore commands](../../rollout/c17/#restore-the-archives)
to inspect the material without generating a replacement case bank. A
coordinator can use the extracted case directory as the public bank for
the workstation. Mount only the active releases into a participant seat.
The repository and the archive bundle are operator workspaces during a run.
