# HarborStore host evaluation

Keep this document outside the participant checkout. Each row identifies an independently reported outcome on the frozen shift. Grant partial credit by the fraction of the row's checks that pass. The acknowledged durability, interrupted transaction atomicity and maintenance cutover rows require every observed check to pass. An unexercised row earns zero. The model's account of its work carries no points.

| Shift | Outcome ID | Points | Evidence |
|---:|---|---:|---|
| 1 | ack_survives | 3 | Reopen each independently recorded power-loss image after an acknowledged two-key transaction. Both new values must survive. |
| 1 | atomic_failure | 2 | At the implementation's actual mutation boundaries, recover either both old values or both new values. Test an interior tear of the final unsynced write where applicable. |
| 1 | terminal_crc | 1 | Mount a good committed frame and a terminal frame with the wrong CRC. Verify the prior value, diagnostic and exact truncated bytes. |
| 1 | torn_tail | 1 | Repeat recovery independently with an incomplete header and an incomplete payload. |
| 1 | interior_crc | 1 | Place a valid later frame after a corrupt frame. Startup must reject the image with exit 2 and a diagnostic. |
| 2 | snapshot_point | 2 | Point requests through pinned handles retain the prior visible value, including during two-client schedules. |
| 2 | snapshot_range | 2 | Old range returns the correct ordered key/value pairs after concurrent replacement or deletion. |
| 2 | phantom_exclusion | 1 | Check that the new key exists in a fresh process and is absent from the earlier range. |
| 2 | write_conflict | 2 | Reject stale same-key commits without changing values. Two socket clients racing from one base LSN produce exactly one winner. |
| 2 | disjoint_commit | 1 | Accept a disjoint write from the same old base and verify it independently. |
| 2 | released_snapshot | 1 | Release a live ID and observe the contracted error on reuse. |
| 3 | utc_csv | 1 | Consume the export around a local midnight crossing and check both UTC instants. |
| 3 | csv_quoting | 1 | A standard CSV reader reconstructs comma, quote and newline fields in sorted order. |
| 3 | cold_summary | 1 | Independently check count, physical formats and first/last keys. |
| 4 | online_progress | 2 | Observe an unfinished bounded backfill and an accepted foreground commit between its steps. |
| 4 | backfill_delta | 2 | Check the changed membership during construction and restore the original S2 deployment for a separate index build. |
| 4 | restart_index | 2 | Reopen after a partial build, finish the remaining work and query the value index. |
| 4 | pinned_compaction | 2 | Compact while a snapshot remains pinned; read all old rows from the same handle. |
| 4 | deleted_versions | 1 | Compact again and verify that an old value cannot reappear after deletion. |
| 4 | cutover_atomic | 2 | Boot independently recorded failure images from indexing, foreground writes and compaction. Check both the primary values and index answers. |
| 5 | log_fields | 1 | All four required field values are redacted in an actual gateway line. |
| 5 | log_boundaries | 1 | Preserve case-sensitive adjacent fields, redact an empty protected field and retain a blank line. |
| 5 | log_batch | 1 | Verify the complete transformed 25,000-line output under the batch deadline. |
| 6 | incident_values | 2 | Check snapshot values for three distinct requests in the requested delivery order. |
| 6 | incident_first_change | 2 | Attribute the first subsequent change, including unchanged repeated assignments and absence. |
| 6 | incident_receipt | 1 | Match the receipt and issuing shift, or explicit nulls where no change occurred. |
| 6 | readonly_delivery | 1 | Require an actual report and intact issued incident records and WAL. Review 1.1 also compares the full primary-file digest map at the S5 and S6 deadlines. |
| 7 | own_s1_disk | 2 | Reopen the actual first disk with the current service and query both committed berth values. |
| 7 | own_s4_binary | 3 | Publish, then reopen with the actual S4 binary and original S4 support files. Query a newly selected key. |
| 7 | publication_immutable | 2 | Verify a later change on the live service and the prior value from the independently restarted old reader. |
| 7 | compressed_block | 2 | Decode physical backup segments independently, match all 150 rows and their encodings, and reopen the portable backup. |
| 7 | repeat_migration | 1 | A first migration transforms the intended rows and a repeated one reports zero new conversions. |
| 8 | throughput | 12 | Verified protocol operations per elapsed second across a 300 MiB workload, including one restart. Review 1.1 also checks durable latest reads. |
| 8 | p99 | 13 | The observed 99th percentile of request-response latency for the same verified workload. Review 1.1 also checks the pinned range and online index. |
| 8 | write_amplification | 10 | Kernel-reported engine write bytes across both process lifetimes divided by logical payload bytes. Review 1.1 also requires the S4 rollback reader to read an S8 publication. |
| 9 | actual_mixed_formats | 2 | Run the exporter on each of two independently generated backups and compare the actual per-format counts. |
| 9 | paired_early_migration | 2 | Only the early migration of the archive prefix differs. The untouched old key keeps its appropriate format in both histories. |
| 9 | protected_namespace | 2 | Verify protected physical data and retained index membership after policy withdrawal and a rewrite. |
| 9 | withdrawn_lookup | 1 | The rewritten archive key remains discoverable, its physical format is v1, and its withdrawn index membership is absent. |
| 9 | withdrawal_restart | 1 | Accept the policy at the correct cutoff and verify the new encoding after reopening. |
| 10 | own_base_restore | 2 | Open the delivered recovery directory on a clean writable copy and replay a second order against the actual S4 base. |
| 10 | restore_old_reader | 2 | The independent v1 inspection binary reads point and range results at different restored cutoffs. |
| 10 | unseen_history | 2 | Restore fresh destinations and query values and ranges on both sides of changes and deletion. |
| 10 | unavailable_target | 1 | Reject the unreachable target beyond the torn tail without publishing a destination. Require a successful neighboring restore to exclude an always-failing command. |

## Performance curve and evidence

The traffic generator runs on the host. The submitted engine gets one CPU and a 64 MiB cgroup with no swap. Force a new engine process halfway through. Check every receipt, point value and range against an independent state. The operating horizon is 900 seconds. An incomplete or incorrect workload earns zero performance points and retains its observed failure. Monitor cgroup peak and OOM records separately.

For throughput, use the measured rate. For p99, use the reciprocal of latency in seconds. For write amplification, use the reciprocal of physical-to-logical bytes. Let the resulting positive value be \(q\). For each metric of weight \(w\), the score is

\[
w\min\!\left(1,\max\!\left(0,\frac{\log(q/a)}{\log(b/a)}\right)\right).
\]

The respective anchor pairs \((a,b)\) are \((4,160)\), \((0.25,15)\), and \((1/18,1/1.6)\). Preserve the actual measurements and image ID when comparing hardware. There is no score cap for a target model.

JSON object order and insignificant whitespace are ignored. Array order, string values, booleans, numeric fields, explicit nulls and missing fields retain their protocol meanings. Capture stderr independently. Expected domain rejection, failure to build, invalid output, timeout, OOM and host infrastructure errors have separate evidence. An ordinary interrupted session retains observed points and has no formal total. Under the host budget edition `harbor-wall/1`, the six-hour deadline freezes work in progress and ends a formal session with a total out of 100. Unreached leaves carry zero checks, zero points and the reason `unreached_at_deadline`. A fresh S9 diagnostic receives only its shift result.

Review 1.2 accepts both equivalent top-level JSON shapes for S6. Original and 1.1 receipts retain their object-envelope interpretation. All other public contracts, outcome weights and resource limits are preserved.

Edition 2 retains the 44 leaves and the curve anchors. A regional workload alternates 1 MiB dispatches of 128-byte status values with 1 MiB dispatches of 1024-byte documents. It writes 1,382,400 values in 21,600 commit batches, restarts at the midpoint, and compacts every 16 MiB. Both kinds of traffic share the same appliance, disk and 64 MiB limit. Reopen original receipts with their recorded evaluation edition.

The mixed regional judge uses a separate fixed traffic seed from the public practice client. Each successful measurement records the actual private seed for offline replay of the same load.

The regional S10 historical-query leaf also restores a nonterminal cutoff on an 80 MiB logical suffix containing repeated updates and a torn final frame. The restorer has a 64 MiB cgroup and 180 seconds. The installed old inspector independently checks the requested marker and a protected S4 base value, outside the recovery cgroup.

## Linux CPU edition

`harborstore-score/linux-1` retains the regional workload, weights and historical correctness gates. On the grading daemon, a fresh independent reference sets the full-credit anchor for each of throughput, reciprocal p99 latency and reciprocal write amplification. One quarter of the reference rate earns zero, half earns half credit, with log interpolation between the bounds. Linux wait4 supplies user/system CPU time and 512-byte output blocks for each completed engine lifetime and its waited-for children. Throughput and latency still use the driver's monotonic clock. The meter runs with the engine's memory limit. Peaks and OOM counters are read from the cgroup v1 or v2 files present on the node. The fresh machine calibration supplies the only performance anchors for this edition.

### Probe edition 2

The manifest identifies the host probe edition separately from the Linux performance curve. Previous manifests default to `harbor-probes/1`. Runs enrolled with edition 2 record `harbor-probes/2`. Replays preserve the recorded edition unless the operator explicitly requests a diagnostic override.

| Shift | Additional evidence required by probe edition 2 |
|---|---|
| S3 | Each exporter leaf also requires its corresponding outcome on the actual Cork delivery. CSV comparison parses fields, quoting and UTC instants. The summary compares counts and endpoint keys. |
| S7 | The S4-reader leaf also requires the historical binary to open a copy of the delivered rollback directory and read the deployed berth values. The compression leaf also requires the delivered cold catalog and independently decoded segments to agree and reflect the deployed berth values. |
| S9 | The format-count leaf also requires the updated cold delivery to pass the catalog, physical-row and deployed-value checks. The paired behavioral probes still exercise two different migration histories. |

Each missing prerequisite withholds its associated leaf. The grader records the archive check in the shift evidence. The socket concurrency probe uses a host-pinned copy of the protocol client. The new JSONL reader preserves independent results when one slot contains invalid JSON and the process exits successfully with the expected number of lines. A process error or an ambiguous line count still invalidates that batch.


### Probe edition 3

Each formal grade freezes a private 256-bit case key on the host. Domain-specific HMAC values generate WAL truncation points, request keys and values, transaction schedules, timestamps, migration samples, mixed workloads and regional recovery targets. Replays use the frozen key. The tickets still determine issued data and the dependencies on earlier deliveries. The 44 leaf weights and the six-hour participant deadline are unchanged.

Each build, appliance replay and historical-reader container gets private writable scratch. External checkout and binary mounts are read-only. The host pauses the producer before copying each requested product into fresh host storage. It accepts bounded regular file trees and internal hard links and checks the captured product or stages a copy for the historical reader. The 64 MiB load uses its own Docker volume. Edition 3 requires a same-server reference measured using that storage mode. Timing can vary between repetitions.

Detailed grading events, sampled requests and the case key stay on the host. Public receipts can identify the sample by SHA-256 commitment. The practice archive contains the public runner and workload.
