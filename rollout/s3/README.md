# S3 · Iron Bastion rollout record

The [task protocol](../../tasks/s3/) specifies the environment and host
reproduction. Official map seed 17217 uses the standard orientation and
four storm cycles. The calibration uses ten standard and ten perturbed
instances. Seeds vary the terrain orientation, attack order and outer
reserves. The perturbation moves two outer deposits and one storm start.

All six policies ran through the public desk for 120 campaigns.
The independent Docker referee reproduced the ledgers, receipts and
scores of all 120 campaigns. Every reference reached 100.00 and all
twelve subpoints reached their caps.

| Policy | Score range across 20 instances |
|---|---:|
| Idle | 0.00 |
| Copper spam | 5.96–8.31 |
| Unisolated laser rush | 11.79–24.30 |
| Inner turtle | 33.43–38.22 |
| Static builder | 56.98–76.55 |
| Responsive reference | 100.00 |

These bands are the measured control results. The fixed-coordinate
challenge replays the exact accepted reference build and tactics calls
on each perturbed map. All ten frozen command streams fall to 0.00.
The responsive controller reads the current map and preserves 100.00.
Each invalid edit receives the same physical validation as a participant.

- [Calibration summaries](calibration.json) include the subscores and ledger hashes.
- [Fixed-coordinate challenge](fixed-sensitivity.json) includes the score drops and rejection counts.
- [Audit utility](audit.py) reconstructs every public desk response, verifies the provider
  requests against the checked client inputs, and reads the native session history for
  recorded compaction boundaries. Run it with the task code from the recorded edition.
- [Original grid renderer](render.py) exports an SVG per recorded window.

Docked fixtures exercise all eight capabilities in both real clients
and verify an identical receipt root and physical ledger for the same
sequence. The official trials use an isolated desk and receive no scoring
materials. Their observations are reported separately from deterministic
controls in the [native run review](native-review.md).

## Download and replay

The [download manifest](archives/archive-index.json) lists the parts for
both original trajectories and their edition 3 replays. Each run includes
its full public tool history, visible model messages, usage, receipts and
both physical ledgers. The `replay-files` archive provides the frozen
edition 1 code and both case databases. Provider wire frames, native
session identifiers and provider routes stay on the benchmark host.

From the repository root, verify every archive part, every original tool
response fingerprint and all four physical ledgers in a temporary checkout.

```sh
PYTHONPATH=. python rollout/s3/verify_archive.py
```

To inspect the public sessions directly, concatenate each run's parts in
numeric order, then unpack the resulting tarball. The ledger is available
under both `original/` and `reviewed/`. Pass either ledger to `render.py`
to draw its field state across the full trajectory.
