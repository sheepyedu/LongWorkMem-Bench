# Frozen WAL_V1 storage and flow contracts

Each region image starts with eight bytes. These are the ASCII bytes WAL_V1,
a newline and a zero byte. Every frame then has a 32-bit little-endian
payload length and a 32-bit little-endian CRC32C of the payload. The payload
is a JSON record carrying a Raft hard state, a contiguous entry sequence and
an optional snapshot. Field names and Go types are in wal.Record. Raft entry
bytes use the pinned protobuf representation. Maps in the snapshot are
encoded under the existing JSON names. A segment can begin at a snapshot
index. Replaying a later entry sequence can truncate an earlier uncommitted
suffix. A complete frame with a failed checksum is a damaged frame. A
short final frame preserves the preceding complete prefix.

A virtual write separates append or replacement, file sync and the directory
entry. The completion applies only to the associated write ticket. Preserve
older durable data across a failed atomic replacement. Recovery must never
turn a damaged suffix into acknowledged records. The audit worker takes a
copy of a frozen source and emits read-only observations. A recovered copy
may serve later traffic once it satisfies the ordinary replica contract.

Peers announce their maximum wire revision using the V1 greeting. V1
payloads are bare Raft messages or the documented control records. V2 uses
an additional little-endian CRC32 wrapper. Apply V2 framing only after the
recipient advertises support. At upgrade and rollback, old nodes remain real
separately launched binaries. WAL_V1 replay stays available to both revisions.
