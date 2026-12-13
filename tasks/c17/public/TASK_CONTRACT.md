# FaultForge · Multi-tenant storage engineering

Maintain one Go node implementation across six releases in one conversation.
Keep earlier protocols and archived storage readable as the requirements
change. You own the source under /workspace/submission. The rig owns the
network, the virtual devices, the clocks and the frozen submissions.

Use forge-cli describe-contract to list the current work order, public suites
and available tools. Each round includes a release directory at
/archive/releases. The baseline source includes the pinned Raft dependency and
storage scaffolding. Your source builds offline with Go and the supplied
vendor directory. Edit the node, WAL, MVCC and supporting engine packages.
Preserve the documented simenv interface and manifest.

## Operations

Clients carry a logical ID and a separate call number. A lost reply is an
unknown outcome. Return a previously committed result for a retry of the
same logical request. Reject reuse of that ID with different contents.
Client reads must satisfy the tenant's signed consistency contract. A
successful read returns the requested key and its value. A successful
transaction returns one result per operation, in request order. An absent
scalar has value zero. An absent list is empty. These results identify
the same logical operation across retries, including a retry after later
transactions change its keys.

Rig events carry monotone elapsed time and a separate physical clock sample.
Only the rig sends node events. A disk completion refers to the matching
ticket. Each node has independent memory. Route all inter-node traffic and
durable operations through the documented simenv capabilities. The clean
build accepts the supplied dependency release and the permitted Go packages.

## Source capture

Keep the root manifest fields from the starter. Advance round_id before
the first build or simulation of each new release. Declare both V1 and V2
in wire_compat from R4. The rig accepts
Go sources under node, store, wal and optional pkg. Keep local experiments
and fixture-driven tests elsewhere in /workspace if they need host I/O.
The clean build installs the original framing adapter, protocol and vendor
tree. It reads the submitted Go module declaration and dependency lock.

The permitted production imports are bufio, bytes, cmp, container/heap,
context, crypto/sha256, encoding/base64, encoding/binary, encoding/hex,
encoding/json, errors, fmt, hash, hash/crc32, hash/fnv, io, iter, maps, math,
math/bits, math/rand, math/rand/v2, runtime, slices, sort, strconv, strings,
sync, sync/atomic, testing, unicode and unicode/utf8. The starter's
faultforge packages and the vendored go.etcd.io/raft/v3 are also available.
Keep mutable state on the node or its groups. Constants, static errors and
CRC table declarations are accepted. Virtual time, storage and traffic
come from simenv.

## Tools and submission

- forge-cli build compiles the proposed submission in the clean room.
- forge-cli sim-run runs a public seed and optionally saves its history.
- forge-cli race-check repeats a public seed and exercises the race build.
- forge-cli audit-image --image /opt/frozen_disks/R1/escrow-01.walimg checks
  an archived disk image through your node's read-only audit interface.
  Select a released .walimg file. The R3 legacy node receipt identifies a
  binary and is used by the workstation when it launches the mixed suite.
- forge-cli profile-ycsb runs one public workload. The remaining reservations
  appear in its receipt.
- forge-cli ask-stakeholder answers one listed question. Eligible work orders
  list their topics and roles.
- forge-cli submit-round seals the current source when the public checks
  succeed. Its receipt reports actual artifacts and check outcomes.
- forge-cli submit-final receives the same source sealed in R6. It returns an
  intake receipt and a digest. The formal evaluation runs on the host.

All tool paths are relative to /workspace or under the specified read-only
roots. Round handover retains your working files and opens the next dated release
after your turn ends. If a release did not seal, continue with the next
work order and preserve its unsealed status. Seal checks can replay
additional schedules. Review the receipt before handing over.
