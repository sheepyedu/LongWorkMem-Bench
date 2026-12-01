# Harbor platform operations

This is the offline platform checkout. Cargo builds the Rust appliance and gateway log CLI. Billing and berth scheduling use Python 3's standard library. Run `cargo build --release --offline -p harbor-store -p quay-logfmt`. Keep client commands and path names stable. Regional operations files refer to actual cold images and deployed consumers. Work orders and local notes persist. On each shift deliver the requested changes in this checkout and exercise the interfaces. The dispatcher freezes the checkout and issued receipts at the deadline. You may inspect any issued material and maintain notes or tests.

## Appliance

Start `target/release/harbor-store DIRECTORY` once and exchange newline-delimited UTF-8 JSON objects on stdin/stdout, flushing one result per request. stderr is for diagnostics. A new process opens the same directory after each restart. Operations in a single input stream can belong to independent clients. Keys and values are UTF-8 strings. Compare keys by unsigned UTF-8 bytes. Missing values are JSON null. Unknown requests return {"error":"unsupported"}. Invalid arguments return {"error":"invalid"}. Normal domain errors leave the process ready for the next request. An unrecoverable disk returns exit status 2 and stderr diagnostics before accepting requests. Keep all durable engine files on the provided single-directory Disk API, including temporary files, manifests and indexes. The appliance can be attached to a separate byte device using HARBOR_DEVICE. Native mode accesses the supplied directory.

Each successful transaction increments the integral commit LSN by one, starting at 1. `{"op":"commit","writes":[{"key":"pier:17","value":"open"}]}` yields `{"committed":true,"lsn":1}`. Null values delete a key. Writes are atomic in list order, including multiple assignments to the same key. Reject an empty write set, malformed rows or non-string/non-null values. Acknowledged commits must survive power loss. Unacknowledged commits may survive in full or disappear in full. `{"op":"get","key":"pier:17"}` returns {"value":"open"}.

A v1 WAL is a sequence of frames. Each frame has the payload byte length and IEEE CRC32, each a little-endian u32, followed by the UTF-8 JSON object with lsn and writes. LSNs form a continuous chain. A partial header, partial payload or terminal CRC mismatch beyond the last healthy commit permits truncation at the last healthy frame with a diagnostic. A bad interior frame, out-of-sequence LSN or malformed full payload is corruption. Never skip across it. File contents and directory entries have separate sync boundaries. A power failure can discard all unsynced writes or retain a prefix of the final unsynced write. Directory operations are atomic while running. A directory sync publishes the namespace independently of file contents.

## Deployed clients

Backup catalogs contain an entries array. Each visible entry has key, value, at (RFC3339 with explicit offset) and format (v1 or v2), describing the physical block containing the value. Read-only consumers never modify the backup, even temporarily. Billing consumes key,value,at CSV in ascending key order. Timestamp output is UTC to seconds with Z. Quote according to RFC4180. Operational dates and integer monetary amounts in the adjacent applications are business data.

The S4 read appliance is the installed rollback client throughout the rollout. In v1-readable compatibility mode a fresh copy must see the logical view at the latest successful compatibility publication, including range scans. The next release can implement any encoding and retain any necessary v1 projection. A cold backup, a compatibility publication and a live read snapshot are different boundaries. Compatibility and cold directories delivered to operations must be readable independently after moving them to another path.

Keep performance implementation choices open. Competitors may use the supplied block compressor, their own block format, or a different lossless prefix/block representation. All published requirements remain in force until a dated work order amends them.

The shell starts at /workspace. Modify services/, platform/, data/, target/, scratch/, out/ and notes/. Other supplied files are read-only. Each shell receives a fresh subprocess in one persistent task container. A submitted deadline pauses the container, freezes the file tree and installed binaries, and opens the next ticket. Ending your response without calling submit hands over at the end of that turn. Runtime, compilation, recovery and maintenance can be repeated on scratch copies before handover.

The installed legacy/v0-inspector DIRECTORY accepts the get and scan protocol on stdin. Use python3 services/harbor-store/customers/inspection.py ./legacy/v0-inspector DIRECTORY KEY... to verify a movable cold copy. The rollback reader runs in its original S4 checkout.

After the initial Cargo build, run python3 -m unittest discover -s tests for the deployed clients. These regressions exercise the v1 reader, gateway, real regional billing and berth records, and a process restart.

The gateway formatter inherits a legacy suffix lookup for vendor-qualified fields. The deployed schema checker is a separate executable. Check which entry path the installed quay-logfmt uses when investigating throughput or incorrect field scope.
